"""Skanowanie na drukarce HP przez eSCL (AirScan): możliwości skanera, stan, zadanie skanowania i magazyn skanów.

eSCL idzie tym samym adresem i portem co EWS (`host`, `ews_port`) z nagłówkiem `Host` drukarki (`host_header`); ścieżki `/eSCL/…`.
Zadanie: `POST /eSCL/ScanJobs` z XML `ScanSettings` → nagłówek `Location` zadania → `GET …/NextDocument` w pętli (kolejne strony albo
dokumenty), aż drukarka odpowie 404. Z nagłówka `Location` bierzemy tylko ścieżkę (drukarka podaje w nim własny adres z sieci biurowej,
niedostępny z serwera, a obcy host nie może przekierować żądań). Zadanie w tle uruchamia akcja `printer.scan.start` (`printer_actions`).

Magazyn: katalog `data/printer/scans/` (0700), pliki `scan-RRRRMMDD-GGMMSS-NNN.<pdf|jpg|tiff>` (0600, czas UTC, NNN to numer dokumentu
w zadaniu) i indeks `data/printer/scans.json` (zapis atomowy, 0600). Retencja: wpisy starsze niż `scan_retention_days` i najstarsze wpisy
ponad `scan_quota_bytes` są usuwane trwale (jak kopie w `printer_backup`: konto usługi nie ma dostępu do kosza serwera), więc usunięcie skanu
jest nieodwracalne. Jedno zadanie ma wspólne limity: czas `scan_job_timeout_s` od `POST` do ostatniego dokumentu, łączny rozmiar do
`scan_quota_bytes` i wolne miejsce na dysku powyżej `DISK_MARGIN_BYTES`; po przekroczeniu zadanie jest anulowane (`DELETE`).
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import http.client
import json
import os
import re
import shutil
import stat
import threading
import time
import xml.etree.ElementTree as ElementTree
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from . import printer_backup, printer_settings
from .pliki import zapisz_atomowo
from .printer_ews import PrinterError, PrinterFormError, PrinterUnavailable
from .printer_settings import PrinterSettings, printer_data_path

CAPABILITIES_PATH = "/eSCL/ScannerCapabilities"
STATUS_PATH = "/eSCL/ScannerStatus"
JOBS_PATH = "/eSCL/ScanJobs"
JOB_URI = re.compile(r"^/eSCL/ScanJobs/[A-Za-z0-9._-]{1,128}/?\Z")
PWG_NAMESPACE = "http://www.pwg.org/schemas/2010/12/sm"
SCAN_NAMESPACE = "http://schemas.hp.com/imaging/escl/2011/05/03"
ESCL_VERSION = "2.0"
REGION_UNITS = "escl:ThreeHundredthsOfInches"
UNITS_DPI = 300
USER_AGENT = "danaco-diagnostic-printer"
MAX_XML_BYTES = 1024 * 1024
MAX_DOCUMENT_BYTES = 512 * 1024 * 1024
MAX_DOCUMENTS = 500
CHUNK_BYTES = 1024 * 1024
DISK_MARGIN_BYTES = 256 * 1024 * 1024
DISK_CHECK_BYTES = 8 * 1024 * 1024
JOB_AGE_MARGIN_S = 5
RECOVERABLE_JOB_STATES = ("Pending", "Processing", "Completed")
DOCUMENT_TIMEOUT_S = 120.0
RETRY_MIN_S = 1
RETRY_MAX_S = 10
INDEX_FILE = "scans.json"
LOCK_FILE = "scans.lock"
INDEX_VERSION = 1
DEFAULT_AREA = {"x": 0, "y": 0, "width": 2480, "height": 3508}

COLOR_MODES = ("RGB24", "Grayscale8", "BlackAndWhite1")
SOURCES = ("platen", "adf")
INPUT_SOURCE = {"platen": "Platen", "adf": "Feeder"}
FORMAT_ALIASES = {"pdf": "application/pdf", "jpeg": "image/jpeg", "jpg": "image/jpeg", "tiff": "image/tiff", "tif": "image/tiff"}
FORMATS = ("application/pdf", "image/jpeg", "image/tiff")
EXTENSION = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/tiff": "tiff"}
CONTENT_TYPE = {"pdf": "application/pdf", "jpg": "image/jpeg", "tiff": "image/tiff"}
SIGNATURES = ((b"%PDF-", "application/pdf"), (b"\xff\xd8\xff", "image/jpeg"), (b"II*\x00", "image/tiff"), (b"MM\x00*", "image/tiff"))
INTENTS = ("Document", "TextAndGraphic", "Photo", "Preview", "BusinessCard")
DEFAULT_OPTIONS: dict[str, Any] = {"color_mode": "RGB24", "resolution_dpi": 300, "document_format": "application/pdf", "source": "platen", "duplex": False}
MIN_DPI, MAX_DPI = 75, 1200
SCAN_NAME = re.compile(r"^scan-(\d{8})-(\d{6})-(\d{2,3})\.(pdf|jpg|tiff)\Z")
PUBLIC_FIELDS = ("name", "created_at", "size", "sha256", "format", "color_mode", "resolution_dpi", "source", "duplex", "documents", "job", "number", "actor")
STATE_LABELS = {"Idle": "Gotowy", "Processing": "Skanuje", "Testing": "Test", "Stopped": "Zatrzymany", "Down": "Niedostępny"}
ADF_LABELS = {"ScannerAdfLoaded": "Dokumenty w podajniku", "ScannerAdfEmpty": "Podajnik pusty", "ScannerAdfProcessing": "Podajnik pracuje",
              "ScannerAdfJam": "Zacięcie papieru w podajniku", "ScannerAdfDoorOpen": "Pokrywa podajnika otwarta",
              "ScannerAdfMultipickDetected": "Pobrano kilka kartek naraz", "ScannerAdfInputTrayFailed": "Błąd tacy wejściowej",
              "ScannerAdfInputTrayOverloaded": "Taca wejściowa przeładowana", "ScannerAdfHatchOpen": "Pokrywa podajnika otwarta"}
JOB_STATE_LABELS = {"Pending": "Oczekuje", "Processing": "W toku", "Completed": "Zakończone", "Canceled": "Anulowane", "Aborted": "Przerwane"}

_lock = threading.Lock()
_scan_lock = threading.Lock()


class ScanError(PrinterError):
    code = "printer_scan"


class ScanBusy(ScanError):
    """Skaner zajęty (HTTP 409) albo inne skanowanie trwa w tym procesie."""

    code = "printer_scan_busy"


class ScanNotFound(PrinterError):
    code = "printer_scan_not_found"


class ScanUnavailable(PrinterUnavailable):
    """Skaner odpowiedział HTTP 503 albo 5xx."""


class ScanTimeout(ScanUnavailable):
    """Zadanie przekroczyło budżet czasu `scan_job_timeout_s`."""


class ScanLimitExceeded(ScanError):
    """Zadanie przekroczyło limit rozmiaru (`scan_quota_bytes`, dokument) albo wolnego miejsca na dysku."""


class ScanFormError(PrinterFormError):
    """Niepoprawne albo nieobsługiwane przez skaner ustawienia skanowania."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _monotonic() -> float:
    return time.monotonic()


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _settings() -> PrinterSettings:
    return printer_settings.load()


# --- HTTP (eSCL) -------------------------------------------------------------------------------------------------------------------


@contextlib.contextmanager
def _exchange(settings: PrinterSettings, method: str, path: str, body: bytes | None = None, accept: str = "*/*",
              timeout: float | None = None) -> Iterator[http.client.HTTPResponse]:
    """Jedno żądanie do skanera z nagłówkiem `Host` drukarki; odpowiedź jest czytana wewnątrz bloku `with`."""
    headers = {"Host": settings.host_header, "User-Agent": USER_AGENT, "Accept": accept, "Connection": "close"}
    if body is not None:
        headers["Content-Type"] = "text/xml"
    connection = http.client.HTTPConnection(settings.host, settings.ews_port, timeout=timeout or settings.timeout_s)
    try:
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
        except (OSError, http.client.HTTPException) as error:
            raise PrinterUnavailable(f"Komputer biurowy albo drukarka nie odpowiada ({type(error).__name__}).") from None
        yield response
    finally:
        connection.close()


def _read(response: http.client.HTTPResponse, limit: int) -> bytes:
    try:
        return response.read(limit + 1)
    except (OSError, http.client.HTTPException) as error:
        raise PrinterUnavailable(f"Połączenie ze skanerem przerwane w trakcie odpowiedzi ({type(error).__name__}).") from None


def _request(settings: PrinterSettings, method: str, path: str, body: bytes | None = None,
             timeout: float | None = None) -> tuple[int, http.client.HTTPMessage, bytes]:
    with _exchange(settings, method, path, body, "text/xml, application/xml", timeout) as response:
        raw = _read(response, MAX_XML_BYTES)
        status, headers = response.status, response.headers
    if len(raw) > MAX_XML_BYTES:
        raise ScanError("Odpowiedź skanera jest zbyt duża.")
    return status, headers, raw


def _check(status: int, what: str) -> None:
    """Czytelny błąd po polsku dla kodów HTTP eSCL (409 zajęty, 503 niedostępny, 4xx odrzucone, 5xx awaria)."""
    if 200 <= status < 300:
        return
    if status == 409:
        raise ScanBusy(f"Skaner jest zajęty (HTTP 409): trwa inne skanowanie albo ktoś używa panelu drukarki. Spróbuj za chwilę ({what}).", status=status)
    if status == 503:
        raise ScanUnavailable(f"Skaner jest chwilowo niedostępny (HTTP 503): rozgrzewa się, ma awarię albo trwa inne zadanie. Spróbuj za chwilę ({what}).",
                              status=status)
    if status >= 500:
        raise ScanUnavailable(f"Skaner zgłosił błąd wewnętrzny (HTTP {status}) przy: {what}.", status=status)
    if status == 404:
        raise ScanError(f"Skaner nie udostępnia zasobu eSCL potrzebnego do: {what} (HTTP 404).", status=status)
    if status in (401, 403):
        raise ScanError(f"Skaner odmówił dostępu do eSCL (HTTP {status}) przy: {what}. Sprawdź ustawienia skanowania sieciowego w drukarce.", status=status)
    if status == 400:
        raise ScanError(f"Skaner odrzucił żądanie (HTTP 400) przy: {what}. Sprawdź tryb koloru, rozdzielczość, format i obszar.", status=status)
    raise ScanError(f"Skaner odpowiedział nieoczekiwanym kodem HTTP {status} przy: {what}.", status=status)


# --- XML ---------------------------------------------------------------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_xml(raw: bytes, expected_root: str, what: str) -> ElementTree.Element:
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError:
        raise ScanError(f"Skaner zwrócił niepoprawny XML ({what}).") from None
    if _local(root.tag) != expected_root:
        raise ScanError(f"Skaner zwrócił nieoczekiwany dokument XML ({what}): {_local(root.tag)[:60]}.")
    return root


def _child(element: ElementTree.Element | None, name: str) -> ElementTree.Element | None:
    if element is None:
        return None
    return next((c for c in element if _local(c.tag) == name), None)


def _children(element: ElementTree.Element | None, name: str) -> list[ElementTree.Element]:
    return [] if element is None else [c for c in element if _local(c.tag) == name]


def _descendants(element: ElementTree.Element | None, name: str) -> list[ElementTree.Element]:
    return [] if element is None else [e for e in element.iter() if _local(e.tag) == name]


def _text(element: ElementTree.Element | None, name: str) -> str | None:
    found = _child(element, name)
    value = (found.text or "").strip() if found is not None else ""
    return value or None


def _integer(element: ElementTree.Element | None, name: str) -> int | None:
    value = _text(element, name)
    return int(value) if value is not None and value.isascii() and value.isdigit() else None


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _input_caps(element: ElementTree.Element) -> dict[str, Any]:
    """Możliwości jednego wejścia (szyba, podajnik jednostronny albo dwustronny); rozmiary w 1/300 cala."""
    resolutions: list[int] = []
    for discrete in _descendants(element, "DiscreteResolution"):
        x, y = _integer(discrete, "XResolution"), _integer(discrete, "YResolution")
        if x is not None and x == y:
            resolutions.append(x)
    range_caps = next(iter(_descendants(element, "XResolutionRange")), None)
    resolution_range = ({"min": _integer(range_caps, "Min"), "max": _integer(range_caps, "Max"), "step": _integer(range_caps, "Step")}
                        if range_caps is not None else None)
    caps: dict[str, Any] = {
        "color_modes": _unique([(e.text or "").strip() for e in _descendants(element, "ColorMode") if (e.text or "").strip()]),
        "document_formats": _unique([(e.text or "").strip() for e in _descendants(element, "DocumentFormat") if (e.text or "").strip()]),
        "document_formats_ext": _unique([(e.text or "").strip() for e in _descendants(element, "DocumentFormatExt") if (e.text or "").strip()]),
        "resolutions_dpi": sorted(set(resolutions)),
        "resolution_range": resolution_range,
        "intents": _unique([(e.text or "").strip() for e in _descendants(_child(element, "SupportedIntents"), "Intent") if (e.text or "").strip()]),
        "content_types": _unique([(e.text or "").strip() for e in _descendants(element, "ContentType") if (e.text or "").strip()]),
        "min_width": _integer(element, "MinWidth"), "max_width": _integer(element, "MaxWidth"),
        "min_height": _integer(element, "MinHeight"), "max_height": _integer(element, "MaxHeight"),
        "max_optical_dpi": _integer(element, "MaxOpticalXResolution"),
    }
    return caps


def parse_capabilities(raw: bytes) -> dict[str, Any]:
    """Możliwości skanera z XML `ScannerCapabilities`: wersja, model, źródła, duplex, tryby koloru, formaty, rozdzielczości i największy obszar.

    Numer seryjny i identyfikator UUID z odpowiedzi nie trafiają do wyniku."""
    root = _parse_xml(raw, "ScannerCapabilities", "możliwości skanera")
    inputs: dict[str, dict[str, Any]] = {}
    platen = _child(_child(root, "Platen"), "PlatenInputCaps")
    adf = _child(root, "Adf")
    simplex, duplex_caps = _child(adf, "AdfSimplexInputCaps"), _child(adf, "AdfDuplexInputCaps")
    if platen is not None:
        inputs["platen"] = _input_caps(platen)
    if simplex is not None:
        inputs["adf"] = _input_caps(simplex)
    if duplex_caps is not None:
        inputs["adf_duplex"] = _input_caps(duplex_caps)
        inputs.setdefault("adf", inputs["adf_duplex"])
    adf_options = [(e.text or "").strip() for e in _descendants(_child(adf, "AdfOptions"), "AdfOption")]
    sources = [name for name in SOURCES if name in inputs]
    everything = list(inputs.values())
    # Największy obszar: szyby, a gdy skaner jej nie ma — największy obszar podajnika (obszary każdego wejścia są w `inputs`).
    sized = [c for c in (inputs.get("platen"), *(c for name, c in inputs.items() if name != "platen")) if c and c["max_width"] and c["max_height"]]
    largest = sized[0] if sized else None
    return {
        "version": _text(root, "Version"),
        "model": _text(root, "MakeAndModel") or _text(root, "Manufacturer"),
        "sources": sources,
        "duplex": "adf_duplex" in inputs or "Duplex" in adf_options,
        "feeder_capacity": _integer(adf, "FeederCapacity"),
        "color_modes": _unique([m for c in everything for m in c["color_modes"]]),
        "document_formats": _unique([f for c in everything for f in c["document_formats"]]),
        "resolutions_dpi": sorted({r for c in everything for r in c["resolutions_dpi"]}),
        "intents": _unique([i for c in everything for i in c["intents"]]),
        "max_area": ({"width": largest["max_width"], "height": largest["max_height"], "dpi": UNITS_DPI} if largest else None),
        "inputs": inputs,
    }


def parse_status(raw: bytes) -> dict[str, Any]:
    """Stan skanera i zadania z XML `ScannerStatus`."""
    root = _parse_xml(raw, "ScannerStatus", "stan skanera")
    state, adf_state = _text(root, "State"), _text(root, "AdfState")
    jobs = []
    for info in _descendants(root, "JobInfo"):
        uri = _text(info, "JobUri") or ""
        job_state = _text(info, "JobState")
        jobs.append({
            "uri": uri, "id": uri.rstrip("/").rsplit("/", 1)[-1] or None, "uuid": _text(info, "JobUuid"), "state": job_state,
            "state_label": JOB_STATE_LABELS.get(job_state or "", job_state), "age_s": _integer(info, "Age"),
            "images_completed": _integer(info, "ImagesCompleted"), "images_to_transfer": _integer(info, "ImagesToTransfer"),
            "reasons": [(e.text or "").strip() for e in _descendants(info, "JobStateReason") if (e.text or "").strip()],
        })
    return {"version": _text(root, "Version"), "state": state, "state_label": STATE_LABELS.get(state or "", state), "adf_state": adf_state,
            "adf_label": ADF_LABELS.get(adf_state or "", adf_state), "jobs": jobs}


def capabilities() -> dict[str, Any]:
    settings = _settings()
    status, _, raw = _request(settings, "GET", CAPABILITIES_PATH)
    _check(status, "odczyt możliwości skanera")
    return parse_capabilities(raw)


def status() -> dict[str, Any]:
    settings = _settings()
    code, _, raw = _request(settings, "GET", STATUS_PATH)
    _check(code, "odczyt stanu skanera")
    return parse_status(raw)


# --- ustawienia skanowania ---------------------------------------------------------------------------------------------------------


def _form(message: str) -> ScanFormError:
    return ScanFormError(message)


def normalize_options(raw: Any) -> dict[str, Any]:
    """Ustawienia skanowania z wartościami domyślnymi (kształt i dozwolone wartości; zgodność z możliwościami skanera sprawdza `resolve_options`).

    Pola: `color_mode`, `resolution_dpi`, `document_format` (typ MIME albo pdf/jpeg/tiff), `source` (platen/adf), `duplex`; opcjonalnie `intent`
    i `area` (`x`, `y`, `width`, `height` w 1/300 cala)."""
    if raw is None:
        raw = {}
    allowed = {*DEFAULT_OPTIONS, "intent", "area"}
    if not isinstance(raw, dict) or set(raw) - allowed:
        raise _form(f"Ustawienia skanowania mogą zawierać tylko pola: {', '.join(sorted(allowed))}.")
    options: dict[str, Any] = {**DEFAULT_OPTIONS, **{k: v for k, v in raw.items() if k in DEFAULT_OPTIONS}}
    if options["color_mode"] not in COLOR_MODES:
        raise _form(f"Tryb koloru musi być jednym z: {', '.join(COLOR_MODES)}.")
    dpi = options["resolution_dpi"]
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not MIN_DPI <= dpi <= MAX_DPI:
        raise _form(f"Rozdzielczość musi być liczbą całkowitą dpi od {MIN_DPI} do {MAX_DPI}.")
    document_format = options["document_format"]
    document_format = FORMAT_ALIASES.get(document_format.lower(), document_format) if isinstance(document_format, str) else None
    if document_format not in FORMATS:
        raise _form(f"Format dokumentu musi być jednym z: {', '.join(FORMATS)} (lub pdf, jpeg, tiff).")
    options["document_format"] = document_format
    if options["source"] not in SOURCES:
        raise _form(f"Źródło musi być jednym z: {', '.join(SOURCES)}.")
    if not isinstance(options["duplex"], bool):
        raise _form("Pole duplex musi mieć wartość true albo false.")
    if options["duplex"] and options["source"] != "adf":
        raise _form("Skanowanie dwustronne jest możliwe tylko z podajnika dokumentów (źródło adf).")
    intent = raw.get("intent")
    if intent is not None and intent not in INTENTS:
        raise _form(f"Cel skanu (intent) musi być jednym z: {', '.join(INTENTS)}.")
    options["intent"] = intent
    area = raw.get("area")
    if area is not None:
        if not isinstance(area, dict) or set(area) - set(DEFAULT_AREA) or not {"width", "height"} <= set(area):
            raise _form("Obszar skanu to obiekt z polami width i height oraz opcjonalnie x i y (w 1/300 cala).")
        area = {**{"x": 0, "y": 0}, **area}
        if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > 100000 for v in area.values()) or not area["width"] or not area["height"]:
            raise _form("Wymiary i przesunięcia obszaru skanu muszą być liczbami całkowitymi (width i height większe od zera).")
    options["area"] = area
    return options


def resolve_options(options: dict[str, Any], caps: dict[str, Any]) -> dict[str, Any]:
    """Sprawdza ustawienia z możliwościami skanera i uzupełnia obszar (domyślnie A4 przycięte do skanera) oraz cel skanu."""
    source = options["source"]
    if source not in caps["sources"]:
        available = ", ".join(caps["sources"]) or "brak"
        raise _form(f"Skaner nie ma źródła „{source}” (dostępne: {available}).")
    key = "adf_duplex" if options["duplex"] else source
    if key not in caps["inputs"] or (options["duplex"] and not caps["duplex"]):
        raise _form("Skaner nie obsługuje skanowania dwustronnego z podajnika.")
    input_caps = caps["inputs"][key]
    for label, value, supported in (("Tryb koloru", options["color_mode"], input_caps["color_modes"]),
                                    ("Format", options["document_format"], input_caps["document_formats"])):
        if supported and value not in supported:
            raise _form(f"{label} „{value}” nie jest obsługiwany przez skaner (dostępne: {', '.join(supported)}).")
    if options["color_mode"] == "BlackAndWhite1" and options["document_format"] == "image/jpeg":
        raise _form("Format JPEG nie obsługuje trybu czarno-białego (1 bit na piksel); wybierz PDF albo TIFF albo tryb odcieni szarości.")
    dpi = options["resolution_dpi"]
    discrete, dpi_range = input_caps["resolutions_dpi"], input_caps["resolution_range"]
    if discrete and dpi not in discrete:
        raise _form(f"Rozdzielczość {dpi} dpi nie jest obsługiwana przez skaner (dostępne: {', '.join(str(r) for r in discrete)}).")
    if not discrete and dpi_range and dpi_range["min"] and dpi_range["max"] and not dpi_range["min"] <= dpi <= dpi_range["max"]:
        raise _form(f"Rozdzielczość {dpi} dpi jest poza zakresem skanera ({dpi_range['min']}–{dpi_range['max']}).")
    intent = options.get("intent")
    if intent is not None and input_caps["intents"] and intent not in input_caps["intents"]:
        raise _form(f"Cel skanu „{intent}” nie jest obsługiwany przez skaner (dostępne: {', '.join(input_caps['intents'])}).")
    if intent is None and "Document" in input_caps["intents"]:
        intent = "Document"
    max_width, max_height = input_caps["max_width"], input_caps["max_height"]
    area = dict(options["area"] or DEFAULT_AREA)
    if options["area"] is None:
        area["width"] = min(area["width"], max_width) if max_width else area["width"]
        area["height"] = min(area["height"], max_height) if max_height else area["height"]
    for name, maximum, minimum in (("width", max_width, input_caps["min_width"]), ("height", max_height, input_caps["min_height"])):
        if (maximum and area[name] > maximum) or (minimum and area[name] < minimum):
            raise _form(f"Obszar skanu ({name}) musi mieścić się w zakresie skanera {minimum or 0}–{maximum} (1/300 cala).")
    return {**options, "intent": intent, "area": area, "use_ext_format": options["document_format"] in input_caps["document_formats_ext"]}


def build_scan_settings(resolved: dict[str, Any]) -> bytes:
    """XML `ScanSettings` dla `POST /eSCL/ScanJobs` (wartości pochodzą ze stałych zbiorów i liczb, mimo to są poddane `escape`)."""
    area, dpi = resolved["area"], resolved["resolution_dpi"]
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             f'<scan:ScanSettings xmlns:pwg="{PWG_NAMESPACE}" xmlns:scan="{SCAN_NAMESPACE}">',
             f"<pwg:Version>{ESCL_VERSION}</pwg:Version>"]
    if resolved.get("intent"):
        parts.append(f"<scan:Intent>{escape(resolved['intent'])}</scan:Intent>")
    parts.append("<pwg:ScanRegions><pwg:ScanRegion>"
                 f"<pwg:ContentRegionUnits>{REGION_UNITS}</pwg:ContentRegionUnits>"
                 f"<pwg:XOffset>{int(area['x'])}</pwg:XOffset><pwg:YOffset>{int(area['y'])}</pwg:YOffset>"
                 f"<pwg:Width>{int(area['width'])}</pwg:Width><pwg:Height>{int(area['height'])}</pwg:Height>"
                 "</pwg:ScanRegion></pwg:ScanRegions>")
    parts.append(f"<pwg:InputSource>{INPUT_SOURCE[resolved['source']]}</pwg:InputSource>")
    parts.append(f"<scan:ColorMode>{escape(resolved['color_mode'])}</scan:ColorMode>")
    parts.append(f"<scan:XResolution>{int(dpi)}</scan:XResolution><scan:YResolution>{int(dpi)}</scan:YResolution>")
    parts.append(f"<pwg:DocumentFormat>{escape(resolved['document_format'])}</pwg:DocumentFormat>")
    if resolved.get("use_ext_format"):
        parts.append(f"<scan:DocumentFormatExt>{escape(resolved['document_format'])}</scan:DocumentFormatExt>")
    if resolved["duplex"]:
        parts.append("<scan:Duplex>true</scan:Duplex>")
    parts.append("</scan:ScanSettings>")
    return "".join(parts).encode("utf-8")


# --- magazyn skanów ----------------------------------------------------------------------------------------------------------------


def _scans_dir(settings: PrinterSettings) -> Path:
    """Katalog skanów (0700 od razu przy tworzeniu); katalog nadrzędny `printer/` zakłada `printer_data_path`."""
    printer_data_path(settings, printer_settings.SCANS_DIR_NAME)
    directory = settings.scans_dir
    try:
        directory.mkdir(mode=0o700, exist_ok=True)
        os.chmod(directory, 0o700)
    except OSError as error:
        raise ScanError(f"Nie można utworzyć katalogu skanów {directory}: {error.strerror or error}.") from error
    if not os.access(directory, os.W_OK | os.X_OK):
        raise ScanError(f"Brak prawa zapisu do katalogu skanów {directory}.")
    return directory


def _index_path(settings: PrinterSettings) -> Path:
    return printer_data_path(settings, INDEX_FILE)


@contextlib.contextmanager
def _index_lock(settings: PrinterSettings) -> Iterator[None]:
    """Zmiany indeksu i plików skanów po kolei (wątki procesu i procesy usługi)."""
    with _lock:
        descriptor = os.open(printer_data_path(settings, LOCK_FILE), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            os.close(descriptor)


def _read_index(settings: PrinterSettings) -> list[dict[str, Any]]:
    """Wpisy indeksu; brak pliku to pusty indeks, plik uszkodzony to błąd (bez nadpisania)."""
    path = _index_path(settings)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        raise ScanError(f"Indeks skanów {path} jest nieczytelny albo uszkodzony; popraw go ręcznie.") from error
    entries = data.get("scans") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not all(isinstance(e, dict) and SCAN_NAME.match(str(e.get("name"))) for e in entries):
        raise ScanError(f"Indeks skanów {path} ma nieprawidłową budowę; popraw go ręcznie.")
    return entries


def _write_index(settings: PrinterSettings, entries: list[dict[str, Any]]) -> None:
    entries = sorted(entries, key=lambda e: e["name"], reverse=True)
    zapisz_atomowo(_index_path(settings), json.dumps({"version": INDEX_VERSION, "scans": entries}, ensure_ascii=False, indent=2) + "\n", 0o600)


def _public(entry: dict[str, Any]) -> dict[str, Any]:
    return {key: entry[key] for key in PUBLIC_FIELDS if key in entry}


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def check_name(name: Any) -> str:
    """Nazwa pliku skanu w postaci `scan-RRRRMMDD-GGMMSS-NNN.<pdf|jpg|tiff>`; inne nazwy (ścieżki, `..`, ukryte pliki) są odrzucane."""
    if not isinstance(name, str) or not SCAN_NAME.match(name):
        raise ScanNotFound("Nieprawidłowa nazwa skanu (oczekiwana postać scan-RRRRMMDD-GGMMSS-NNN.pdf, .jpg albo .tiff).")
    return name


def _job_time(name: str) -> datetime:
    match = SCAN_NAME.match(name)
    assert match is not None
    return datetime.strptime(match.group(1) + match.group(2), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)


def _discard(path: Path) -> None:
    """Usuwa plik skanu trwale (jak `printer_backup.delete_backup`: konto usługi nie ma dostępu do kosza serwera). Brak pliku nie jest błędem;
    odmowa systemu plików kończy się `ScanError`, a plik i wpis zostają."""
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError as error:
        raise ScanError(f"Nie można usunąć pliku skanu {path.name} ({error.strerror or type(error).__name__}); plik i wpis na liście zostają.") from None


def usage(settings: PrinterSettings, entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {"count": len(entries), "bytes": sum(int(e.get("size", 0)) for e in entries), "quota_bytes": settings.scan_quota_bytes,
            "retention_days": settings.scan_retention_days, "dir": str(settings.scans_dir)}


def _retention(settings: PrinterSettings, entries: list[dict[str, Any]], directory: Path, protected: set[str]) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Usuwa wpisy starsze niż `scan_retention_days`, potem najstarsze ponad `scan_quota_bytes`; wpisy z `protected` (właśnie zapisane) zostają.
    Zwraca wpisy pozostałe, nazwy usuniętych i ostrzeżenia."""
    kept = sorted(entries, key=lambda e: e["name"])
    removed: list[str] = []
    warnings: list[str] = []
    deadline = _now() - timedelta(days=settings.scan_retention_days)

    def drop(entry: dict[str, Any]) -> bool:
        try:
            _discard(directory / entry["name"])
        except ScanError as error:
            warnings.append(error.message)
            return False
        removed.append(entry["name"])
        return True

    survivors = []
    for entry in kept:
        expired = entry["name"] not in protected and _job_time(entry["name"]) < deadline
        if not expired or not drop(entry):
            survivors.append(entry)
    total = sum(int(e.get("size", 0)) for e in survivors)
    for entry in list(survivors):
        if total <= settings.scan_quota_bytes:
            break
        if entry["name"] in protected:
            continue
        if drop(entry):
            survivors.remove(entry)
            total -= int(entry.get("size", 0))
    if total > settings.scan_quota_bytes:
        warnings.append(f"Skany zajmują {total} B i przekraczają limit {settings.scan_quota_bytes} B; zostały tylko właśnie zapisane.")
    return survivors, removed, warnings


def cleanup() -> dict[str, Any]:
    """Zastosowanie retencji i limitu miejsca bez nowego skanu (wywołuje je monitor drukarki raz na dobę); bez indeksu nic nie tworzy."""
    settings = _settings()
    if not _index_path(settings).exists():
        return {"removed": [], "warnings": [], "usage": usage(settings, [])}
    directory = _scans_dir(settings)
    with _index_lock(settings):
        entries = _read_index(settings)
        survivors, removed, warnings = _retention(settings, entries, directory, set())
        if removed:
            _write_index(settings, survivors)
    return {"removed": removed, "warnings": warnings, "usage": usage(settings, survivors)}


def list_scans() -> dict[str, Any]:
    """Skany z indeksu od najnowszego (wpisy bez pliku na dysku są pomijane) i zajętość magazynu."""
    settings = _settings()
    directory = settings.scans_dir
    entries = [e for e in _read_index(settings) if (directory / e["name"]).is_file()]
    entries.sort(key=lambda e: e["name"], reverse=True)
    return {"scans": [_public(e) for e in entries], "usage": usage(settings, entries)}


def get_scan(name: Any) -> dict[str, Any]:
    name = check_name(name)
    entry = next((e for e in _read_index(_settings()) if e["name"] == name), None)
    if entry is None:
        raise ScanNotFound(f"Nie ma skanu {name} na liście skanów.")
    return _public(entry)


def open_scan(name: Any) -> tuple[BinaryIO, dict[str, Any]]:
    """Plik skanu do pobrania: otwarty bez dowiązań, zwykły plik o rozmiarze z indeksu. Zamyka go wywołujący."""
    entry = get_scan(name)
    settings = _settings()
    try:
        descriptor = os.open(settings.scans_dir / entry["name"], os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise ScanNotFound(f"Brak pliku skanu {entry['name']} na serwerze.") from None
    handle = os.fdopen(descriptor, "rb")
    info = os.fstat(handle.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_size != entry.get("size"):
        handle.close()
        raise ScanNotFound(f"Plik skanu {entry['name']} nie zgadza się z indeksem.")
    return handle, entry


def delete_scan(name: Any, actor: str) -> dict[str, Any]:
    """Usunięcie skanu z dysku i z indeksu; usunięcie jest nieodwracalne (bez kosza). `actor` jest tylko śladem w wyniku."""
    name = check_name(name)
    settings = _settings()
    directory = _scans_dir(settings)
    with _index_lock(settings):
        entries = _read_index(settings)
        if not any(e["name"] == name for e in entries):
            raise ScanNotFound(f"Nie ma skanu {name} na liście skanów.")
        _discard(directory / name)
        _write_index(settings, [e for e in entries if e["name"] != name])
    return {"name": name, "actor": actor}


# --- zadanie skanowania ------------------------------------------------------------------------------------------------------------


def _job_path(location: str | None) -> str:
    """Ścieżka zadania z nagłówka `Location`; host z nagłówka jest pomijany."""
    path = urlsplit(location or "").path
    if not JOB_URI.match(path) or path.rstrip("/").rsplit("/", 1)[-1] in (".", ".."):
        raise ScanError("Skaner przyjął zadanie, ale nie podał poprawnego adresu zadania (nagłówek Location).")
    return path.rstrip("/")


def _job_info(settings: PrinterSettings, job_path: str) -> dict[str, Any] | None:
    """Wpis zadania ze `ScannerStatus` (stan, powody, liczba obrazów); błąd odczytu nie przerywa skanowania."""
    job_id = job_path.rsplit("/", 1)[-1]
    try:
        code, _, raw = _request(settings, "GET", STATUS_PATH)
        if not 200 <= code < 300:
            return None
        return next((j for j in parse_status(raw)["jobs"] if j["id"] == job_id), None)
    except PrinterError:
        return None


def _job_description(info: dict[str, Any] | None) -> str:
    if not info:
        return "brak informacji o zadaniu"
    reasons = f"; powody: {', '.join(info['reasons'])}" if info["reasons"] else ""
    return f"stan zadania: {info['state_label'] or info['state'] or 'nieznany'}{reasons}"


def _cancel(settings: PrinterSettings, job_path: str) -> None:
    """Anulowanie zadania w skanerze po błędzie (najlepsze starania); błędy są pomijane."""
    with contextlib.suppress(PrinterError):
        _request(settings, "DELETE", job_path)


def _retry_after(headers: http.client.HTTPMessage) -> int:
    value = (headers.get("Retry-After") or "").strip()
    seconds = int(value) if value.isascii() and value.isdigit() else RETRY_MIN_S
    return max(RETRY_MIN_S, min(RETRY_MAX_S, seconds))


class _NotReady(Exception):
    def __init__(self, delay: int) -> None:
        super().__init__(delay)
        self.delay = delay


@dataclass
class _Limits:
    """Wspólne limity jednego zadania: termin (`_monotonic`), rozmiar łączny (`scan_quota_bytes`) i dotychczas pobrane bajty."""

    deadline: float
    timeout_s: int
    quota_bytes: int
    used: int = 0

    def remaining_s(self) -> float:
        return self.deadline - _monotonic()

    def check_time(self) -> None:
        if self.remaining_s() <= 0:
            raise ScanTimeout(f"Skanowanie przekroczyło limit czasu {self.timeout_s} s od utworzenia zadania; zadanie zostało anulowane.")


def _timeout(settings: PrinterSettings, job_path: str, limits: _Limits) -> ScanTimeout:
    description = _job_description(_job_info(settings, job_path))
    return ScanTimeout(f"Skanowanie przekroczyło limit czasu {limits.timeout_s} s od utworzenia zadania ({description}); zadanie zostało anulowane.")


def _free_bytes(directory: Path) -> int:
    return shutil.disk_usage(directory).free


def _check_disk(directory: Path) -> None:
    free = _free_bytes(directory)
    if free < DISK_MARGIN_BYTES:
        raise ScanLimitExceeded(f"Na dysku danych zostało {free // (1024 * 1024)} MiB wolnego miejsca (wymagane co najmniej "
                                f"{DISK_MARGIN_BYTES // (1024 * 1024)} MiB); skanowanie przerwane.")


def _next_document(settings: PrinterSettings, job_path: str, directory: Path, job_id: str, number: int, limits: _Limits) -> dict[str, Any] | None:
    """Pobranie kolejnego dokumentu do pliku tymczasowego i podmiana na nazwę docelową. None = 404 (koniec), `_NotReady` = 503 (jeszcze nie gotowy).
    Przerywa błędem, gdy dokument przekroczy limit rozmiaru, łączny rozmiar zadania `scan_quota_bytes`, wolne miejsce albo termin zadania."""
    request_timeout = max(1.0, min(max(settings.timeout_s, DOCUMENT_TIMEOUT_S), limits.remaining_s()))
    with _exchange(settings, "GET", f"{job_path}/NextDocument", accept="*/*", timeout=request_timeout) as response:
        if response.status in (404, 410):
            _read(response, 1024)
            return None
        if response.status == 503:
            delay = _retry_after(response.headers)
            _read(response, 1024)
            raise _NotReady(delay)
        if response.status != 200:
            _read(response, 1024)
            _check(response.status, "pobranie zeskanowanego dokumentu")
            raise ScanError(f"Skaner odpowiedział nieoczekiwanym kodem HTTP {response.status} przy pobieraniu dokumentu.", status=response.status)
        if number > MAX_DOCUMENTS:
            _read(response, 1024)
            raise ScanLimitExceeded(f"Skaner zwrócił więcej niż {MAX_DOCUMENTS} dokumentów; skanowanie przerwane.")
        partial = directory / f".scan-{job_id}-{number:03d}.part"
        digest, size, head, last_disk_check = hashlib.sha256(), 0, b"", 0
        _check_disk(directory)
        descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as writer:
                while chunk := _read_chunk(response):
                    size += len(chunk)
                    limits.used += len(chunk)
                    if size > MAX_DOCUMENT_BYTES:
                        raise ScanLimitExceeded(f"Zeskanowany dokument przekracza limit {MAX_DOCUMENT_BYTES // (1024 * 1024)} MiB; skanowanie przerwane.")
                    if limits.used > limits.quota_bytes:
                        raise ScanLimitExceeded(f"Skany z tego zadania przekraczają limit miejsca {limits.quota_bytes} B (scan_quota_bytes); skanowanie przerwane.")
                    if size - last_disk_check >= DISK_CHECK_BYTES:
                        last_disk_check = size
                        _check_disk(directory)
                    limits.check_time()
                    head = (head + chunk)[:8]
                    digest.update(chunk)
                    writer.write(chunk)
                writer.flush()
                os.fsync(writer.fileno())
            document_format = next((mime for signature, mime in SIGNATURES if head.startswith(signature)), None)
            if size == 0 or document_format is None:
                raise ScanError("Skaner zwrócił dokument w nieznanym formacie albo pusty plik; skan nie został zapisany.")
            name = f"scan-{job_id}-{number:03d}.{EXTENSION[document_format]}"
            if (directory / name).exists():
                raise ScanError(f"Plik skanu {name} już istnieje; spróbuj za sekundę.")
            os.replace(partial, directory / name)
        finally:
            with contextlib.suppress(FileNotFoundError):
                partial.unlink()
    return {"name": name, "size": size, "sha256": digest.hexdigest(), "format": document_format}


def _read_chunk(response: http.client.HTTPResponse) -> bytes:
    try:
        return response.read(CHUNK_BYTES)
    except (OSError, http.client.HTTPException) as error:
        raise PrinterUnavailable(f"Połączenie ze skanerem przerwane w trakcie przesyłania dokumentu ({type(error).__name__}).") from None


def _free_job_id(directory: Path, moment: datetime) -> str:
    for _ in range(60):
        job_id = moment.strftime("%Y%m%d-%H%M%S")
        if not any(directory.glob(f"scan-{job_id}-*")) and not any(directory.glob(f".scan-{job_id}-*")):
            return job_id
        moment += timedelta(seconds=1)
    raise ScanError("Nie można wybrać wolnej nazwy skanu; spróbuj za chwilę.")


def _register(settings: PrinterSettings, directory: Path, documents: list[dict[str, Any]], base: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Wpisy nowych dokumentów do indeksu i retencja pod blokadą; zwraca wpisy, usunięte przez retencję nazwy i ostrzeżenia."""
    entries = []
    for number, document in enumerate(documents, 1):
        entries.append({**document, **base, "documents": len(documents), "number": number})
    with _index_lock(settings):
        stored = _read_index(settings)
        survivors, removed, warnings = _retention(settings, [*entries, *stored], directory, {e["name"] for e in entries})
        _write_index(settings, survivors)
    return [_public(e) for e in entries], removed, warnings


def scan(options: Any = None, actor: str = "") -> dict[str, Any]:
    """Skanowanie: sprawdzenie ustawień z możliwościami skanera, `POST /eSCL/ScanJobs`, pobranie kolejnych dokumentów, zapis do katalogu skanów,
    wpis w indeksie i retencja. Zwraca wpisy dokumentów, stan zadania ze skanera i ostrzeżenia."""
    settings = _settings()
    if not _scan_lock.acquire(blocking=False):
        raise ScanBusy("Trwa inne skanowanie z tego panelu. Poczekaj na jego koniec.")
    try:
        # Ta sama blokada co kopie konfiguracji (`printer_backup`): skanowanie nie idzie w trakcie kopii ani przywracania (restart drukarki),
        # a kopia nie rusza w trakcie skanowania.
        try:
            with printer_backup.exclusive(settings):
                return _run_scan(settings, options, actor)
        except printer_backup.BackupBusy:
            raise ScanBusy("Trwa kopia albo przywracanie konfiguracji drukarki (drukarka może się restartować). "
                           "Skanowanie jest możliwe po jego zakończeniu.") from None
    finally:
        _scan_lock.release()


def _recover_job(settings: PrinterSettings, started: float) -> str | None:
    """Zadanie utworzone mimo braku odpowiedzi na `POST`: z `ScannerStatus` bierze najmłodsze zadanie (Pending, Processing, Completed) nie starsze
    niż czas od wysłania `POST` (z zapasem `JOB_AGE_MARGIN_S`). Brak odczytu albo brak takiego zadania daje None."""
    try:
        code, _, raw = _request(settings, "GET", STATUS_PATH)
        if not 200 <= code < 300:
            return None
        jobs = parse_status(raw)["jobs"]
        elapsed = _monotonic() - started
        fresh = [j for j in jobs if j["state"] in RECOVERABLE_JOB_STATES and j["age_s"] is not None and j["age_s"] <= elapsed + JOB_AGE_MARGIN_S]
        return _job_path(min(fresh, key=lambda j: j["age_s"])["uri"]) if fresh else None
    except PrinterError:
        return None


def _create_job(settings: PrinterSettings, settings_xml: bytes, started: float) -> str:
    """`POST /eSCL/ScanJobs` i ścieżka zadania z `Location`. Skaner HP odpowiada 201 dopiero po zeskanowaniu strony z szyby, więc `POST` ma osobny limit
    `scan_job_accept_timeout_s`. Gdy mimo to nie ma odpowiedzi (przerwanie połączenia, limit), a w `ScannerStatus` jest świeże zadanie, kontynuujemy
    z jego adresem; brak zadania to błąd."""
    try:
        status_code, headers, _ = _request(settings, "POST", JOBS_PATH, settings_xml, settings.scan_job_accept_timeout_s)
    except ScanUnavailable:
        raise
    except PrinterUnavailable as error:
        recovered = _recover_job(settings, started)
        if recovered is None:
            error.message += " Skaner nie pokazuje też nowego zadania."
            error.args = (error.message,)
            raise
        return recovered
    if status_code not in (200, 201):
        _check(status_code, "utworzenie zadania skanowania")
        raise ScanError(f"Skaner odpowiedział nieoczekiwanym kodem HTTP {status_code} przy tworzeniu zadania skanowania.", status=status_code)
    return _job_path(headers.get("Location"))


def _run_scan(settings: PrinterSettings, options: Any, actor: str) -> dict[str, Any]:
    normalized = normalize_options(options)
    directory = _scans_dir(settings)
    with _index_lock(settings):
        _read_index(settings)
    resolved = resolve_options(normalized, capabilities())
    job_id = _free_job_id(directory, _now())
    _check_disk(directory)
    started = _monotonic()
    limits = _Limits(started + settings.scan_job_timeout_s, settings.scan_job_timeout_s, settings.scan_quota_bytes)
    job_path = _create_job(settings, build_scan_settings(resolved), started)
    documents: list[dict[str, Any]] = []
    failure: PrinterError | None = None
    try:
        while True:
            if limits.remaining_s() <= 0:
                raise _timeout(settings, job_path, limits)
            try:
                document = _next_document(settings, job_path, directory, job_id, len(documents) + 1, limits)
            except _NotReady as waiting:
                if limits.remaining_s() <= waiting.delay:
                    raise _timeout(settings, job_path, limits) from None
                _sleep(waiting.delay)
                continue
            if document is None:
                break
            documents.append({**document, "created_at": _iso(_now())})
        if not documents:
            raise ScanError("Skaner nie zwrócił żadnej strony (" + _job_description(_job_info(settings, job_path)) +
                            "). Sprawdź, czy dokument leży na szybie albo w podajniku.")
    except PrinterError as error:
        failure = error
        _cancel(settings, job_path)
    except OSError as error:
        failure = ScanError(f"Nie można zapisać skanu na dysku ({error.strerror or type(error).__name__}).")
        _cancel(settings, job_path)
    info = _job_info(settings, job_path)
    saved: list[dict[str, Any]] = []
    removed: list[str] = []
    warnings: list[str] = []
    if documents:
        base = {"color_mode": resolved["color_mode"], "resolution_dpi": resolved["resolution_dpi"], "source": resolved["source"],
                "duplex": resolved["duplex"], "job": job_id, "actor": actor}
        saved, removed, warnings = _register(settings, directory, documents, base)
    if failure is not None:
        if saved:
            failure.message += f" Przed błędem zapisano dokumenty: {len(saved)}."
            failure.args = (failure.message,)
        raise failure
    return {"job": job_id, "count": len(saved), "documents": saved, "job_state": info["state"] if info else None,
            "removed_by_retention": removed, "warnings": warnings,
            "options": {k: resolved[k] for k in ("color_mode", "resolution_dpi", "document_format", "source", "duplex", "intent", "area")}}
