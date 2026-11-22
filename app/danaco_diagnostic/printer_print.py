# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Drukowanie z presetami przez IPP: lista presetów z oceną wsparcia, Validate-Job bez druku, Print-Job z audytem, stan zlecenia.

O wsparciu presetu rozstrzyga Validate-Job drukarki (decyzja Danaco Official z 2026-10-21): preset jest wspierany tylko przy
statusie 0x0000 bez zastrzeżeń. Baza `finishings-col-database` jest niepełna i daje tylko uwagę. Wyniki są w
pamięci podręcznej 10 minut, a bez łączności obowiązuje migawka z `printer_presets.py`. Plik do druku musi być PDF, JPEG albo TIFF
(po sygnaturze) i nie większy niż `max_print_bytes`. Każda próba druku trafia do `print-audit.jsonl` w katalogu danych drukarki.
"""

from __future__ import annotations

import copy
import json
import os
import re
import stat
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import printer_ipp, printer_settings
from .printer_ews import PrinterError, PrinterFormError, PrinterUnavailable
from .printer_presets import MEDIA_SIZES_MM, PRESETS, PRINTER_SNAPSHOT, VALIDATE_JOB_SNAPSHOT
from .printer_settings import printer_data_path

MAX_COPIES = 999
SUPPORT_TTL_S = 600
SUPPORT_RETRY_S = 60
AUDIT_FILE = "print-audit.jsonl"
CAPABILITY_ATTRIBUTES = ["finishings-col-database", "media-col-ready"]
FINISHING_ATTRIBUTES = frozenset({"finishings", "finishings-col"})
DATABASE_NOTE = "zatwierdzone Validate-Job; brak w finishings-col-database"
SIGNATURES = ((b"%PDF-", "application/pdf"), (b"\xff\xd8\xff", "image/jpeg"), (b"II*\x00", "image/tiff"), (b"MM\x00*", "image/tiff"))
JOB_STATES = {3: "pending", 4: "pending", 5: "processing", 6: "processing", 7: "canceled", 8: "aborted", 9: "completed"}
JOB_STATE_KEYWORDS = {"pending": "pending", "pending-held": "pending", "processing": "processing", "processing-stopped": "processing",
                      "canceled": "canceled", "aborted": "aborted", "completed": "completed"}
MEDIA_BOX = re.compile(rb"/MediaBox\s*\[\s*(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s*\]")
PDF_SCAN_BYTES = 4 * 1024 * 1024
SIZE_TOLERANCE_MM = 3.0

_cache_lock = threading.Lock()
_cache: dict[str, Any] = {"expires": 0.0, "support": None}
_audit_lock = threading.Lock()


class PrintRequestError(PrinterFormError):
    """Niepoprawne żądanie druku (preset, kopie, plik, preset niewspierany); trasy zwracają je jako 400."""


def _settings_and_client(settings: Any, client: Any) -> tuple[Any, Any]:
    settings = settings if settings is not None else printer_settings.load()
    return settings, client if client is not None else printer_ipp.IppClient(settings)


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _one(value: Any) -> Any:
    """Pojedyncza wartość atrybutu; `IppClient` podaje każdą wartość (także członka kolekcji) jako listę."""
    return value[0] if isinstance(value, list) and len(value) == 1 else value


def _size_pair(size: Any) -> tuple[int, int] | None:
    size = _one(size)
    if isinstance(size, dict) and isinstance(_one(size.get("x-dimension")), int) and isinstance(_one(size.get("y-dimension")), int):
        return _one(size["x-dimension"]), _one(size["y-dimension"])
    return None


def capabilities_from_attributes(attrs: dict[str, Any]) -> dict[str, Any]:
    """Baza wykończeń i nośniki w podajnikach z odpowiedzi Get-Printer-Attributes, w kształcie `PRINTER_SNAPSHOT`."""
    database: dict[str, set[str]] = {}
    for entry in _as_list(attrs.get("finishings-col-database")):
        template, media = (_one(entry.get(k)) for k in ("finishing-template", "media-size-name")) if isinstance(entry, dict) else (None, None)
        if isinstance(template, str) and isinstance(media, str):
            database.setdefault(template, set()).add(media)
    ready = []
    for entry in _as_list(attrs.get("media-col-ready")):
        if isinstance(entry, dict):
            ready.append({"source": _one(entry.get("media-source")), "size": _size_pair(entry.get("media-size")), "type": _one(entry.get("media-type"))})
    return {"finishings_database": {k: tuple(sorted(v)) for k, v in database.items()}, "media_ready": tuple(ready)}


def classify_validation(result: Any) -> dict[str, Any]:
    """Wynik Validate-Job: `accepted` (0x0000 bez zastrzeżeń), `warning` (zastrzeżenie bez wykończenia), `ignored` (zignorowane
    wykończenie) albo `rejected`; lista atrybutów zignorowanych."""
    result = result if isinstance(result, dict) else {}
    unsupported = result.get("unsupported") or {}
    ignored = sorted(unsupported) if isinstance(unsupported, dict) else sorted(str(n) for n in _as_list(unsupported))
    status = result.get("status_code")
    if result.get("ok") is False or (isinstance(status, int) and status >= 0x0400):
        return {"result": "rejected", "ignored": ignored, "detail": str(result.get("message") or result.get("status") or "bez opisu")}
    if FINISHING_ATTRIBUTES.intersection(ignored):
        return {"result": "ignored", "ignored": ignored, "detail": None}
    if ignored or (isinstance(status, int) and status != 0):
        return {"result": "warning", "ignored": ignored, "detail": str(result.get("status") or f"0x{status:04x}")}
    return {"result": "accepted", "ignored": ignored, "detail": None}


def _validate(client: Any, attrs: dict[str, Any]) -> dict[str, Any]:
    try:
        return classify_validation(client.validate_job(None, attrs))
    except PrinterUnavailable:
        raise
    except PrinterFormError as error:
        return {"result": "rejected", "ignored": sorted(getattr(error, "unsupported", {}) or {}), "detail": str(error)}


def _probe_attributes(preset: dict[str, Any]) -> dict[str, Any]:
    return build_job_attributes(preset, 1, "application/pdf", f"kontrola-presetu-{preset['id']}", None)


def printer_support(client: Any, now: float | None = None) -> dict[str, Any]:
    """Możliwości drukarki i Validate-Job każdego presetu (pamięć podręczna), bez łączności migawka; pole `source`: printer albo snapshot."""
    now = time.monotonic() if now is None else now
    with _cache_lock:
        if _cache["support"] is not None and now < _cache["expires"]:
            return _cache["support"]
    try:
        support = {"capabilities": capabilities_from_attributes(client.get_attributes(list(CAPABILITY_ATTRIBUTES))),
                   "validations": {p["id"]: _validate(client, _probe_attributes(p)) for p in PRESETS}, "source": "printer"}
        ttl = SUPPORT_TTL_S
    except PrinterError:
        support = {"capabilities": PRINTER_SNAPSHOT, "validations": VALIDATE_JOB_SNAPSHOT, "source": "snapshot"}
        ttl = SUPPORT_RETRY_S
    with _cache_lock:
        _cache.update(expires=now + ttl, support=support)
    return support


def reset_support_cache() -> None:
    with _cache_lock:
        _cache.update(expires=0.0, support=None)


def preset_support(preset: dict[str, Any], capabilities: dict[str, Any], validation: dict[str, Any] | None) -> dict[str, Any]:
    """Wsparcie presetu według Validate-Job: `supported`, powód odmowy, uwaga i zgodność z bazą wykończeń."""
    template, media_name = preset.get("template"), preset.get("media_name")
    in_database = media_name in capabilities.get("finishings_database", {}).get(template, ()) if template else None
    validation = validation or {"result": "rejected", "ignored": [], "detail": "brak wyniku kontroli"}
    verdict = {"supported": validation["result"] == "accepted", "validate_job": validation["result"], "database_match": in_database,
               "reason": None, "note": None}
    ignored = ", ".join(validation.get("ignored") or [])
    if validation["result"] == "rejected":
        verdict["reason"] = f"Drukarka odrzuciła preset w Validate-Job ({validation.get('detail')})."
    elif validation["result"] == "ignored":
        verdict["reason"] = f"Drukarka w Validate-Job ignoruje atrybut wykończenia ({ignored})."
    elif validation["result"] == "warning":
        verdict["reason"] = f"Drukarka przyjęła preset w Validate-Job z zastrzeżeniem ({validation.get('detail')}{'; ignoruje ' + ignored if ignored else ''})."
    elif in_database is False:
        verdict["note"] = DATABASE_NOTE
    return verdict


def _find_preset(preset_id: Any) -> dict[str, Any]:
    for preset in PRESETS:
        if preset["id"] == preset_id:
            return preset
    raise PrintRequestError(f"Nieznany preset druku: {str(preset_id)[:60]}.")


def preset_attributes(preset: dict[str, Any]) -> dict[str, Any]:
    """Atrybuty IPP presetu z kolorem (użytkownik drukuje wyłącznie w kolorze)."""
    return {**copy.deepcopy(preset["attributes"]), "print-color-mode": "color"}


def list_presets(*, settings: Any = None, client: Any = None) -> list[dict[str, Any]]:
    settings, client = _settings_and_client(settings, client)
    support = printer_support(client)
    return [{"id": p["id"], "label": p["label"], "group": p["group"], "attributes": preset_attributes(p),
             **preset_support(p, support["capabilities"], support["validations"].get(p["id"])), "support_source": support["source"]}
            for p in PRESETS]


def _check_copies(copies: Any) -> int:
    if isinstance(copies, bool) or not isinstance(copies, int) or not 1 <= copies <= MAX_COPIES:
        raise PrintRequestError(f"Liczba kopii musi być liczbą całkowitą od 1 do {MAX_COPIES}.")
    return copies


def _read_document(file_path: Any, max_bytes: int) -> tuple[Path, bytes, str]:
    """Treść pliku po kontroli rodzaju, rozmiaru i sygnatury; drugi element: format dokumentu IPP."""
    if not isinstance(file_path, (str, Path)) or not str(file_path):
        raise PrintRequestError("Brak pliku do druku.")
    path = Path(file_path)
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        raise PrintRequestError(f"Nie można otworzyć pliku {path.name} ({error.strerror or type(error).__name__}).") from None
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode):
        os.close(descriptor)
        raise PrintRequestError(f"{path.name} nie jest zwykłym plikiem.")
    with os.fdopen(descriptor, "rb") as handle:
        if info.st_size > max_bytes:
            raise PrintRequestError(f"Plik {path.name} jest za duży ({info.st_size} B, limit {max_bytes} B).")
        data = handle.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise PrintRequestError(f"Plik {path.name} jest za duży (limit {max_bytes} B).")
    if not data:
        raise PrintRequestError(f"Plik {path.name} jest pusty.")
    for signature, document_format in SIGNATURES:
        if data.startswith(signature):
            return path, data, document_format
    raise PrintRequestError(f"Plik {path.name} nie jest dokumentem PDF, JPEG ani TIFF.")


def _job_name(path: Path) -> str:
    name = "".join(c for c in path.name if c.isprintable()).strip() or "dokument"
    return name.encode("utf-8")[:255].decode("utf-8", "ignore")


def build_job_attributes(preset: dict[str, Any], copies: int, document_format: str, job_name: str, user: str | None) -> dict[str, Any]:
    attrs = {**preset_attributes(preset), "copies": copies, "document-format": document_format, "job-name": job_name}
    if user:
        attrs["requesting-user-name"] = user
    return attrs


def pdf_page_size(data: bytes) -> str | None:
    """Format pierwszej strony PDF z jawnego `/MediaBox` (nazwa PWG) albo None, gdy pole jest skompresowane lub nietypowe."""
    match = MEDIA_BOX.search(data[:PDF_SCAN_BYTES])
    if not match:
        return None
    x0, y0, x1, y1 = (float(v) for v in match.groups())
    width, height = sorted((abs(x1 - x0) * 25.4 / 72, abs(y1 - y0) * 25.4 / 72))
    for name, (w, h) in MEDIA_SIZES_MM.items():
        if abs(width - w) <= SIZE_TOLERANCE_MM and abs(height - h) <= SIZE_TOLERANCE_MM:
            return name
    return f"custom_{round(width)}x{round(height)}mm"


def _preset_size(preset: dict[str, Any]) -> tuple[int, int] | None:
    if preset.get("custom_size"):
        return tuple(preset["custom_size"])
    size_mm = MEDIA_SIZES_MM.get(preset.get("media_name") or "")
    return (round(size_mm[0] * 100), round(size_mm[1] * 100)) if size_mm else None


def _media_warnings(preset: dict[str, Any], capabilities: dict[str, Any]) -> list[str]:
    size = _preset_size(preset)
    media_col = preset["attributes"].get("media-col") or {}
    source = media_col.get("media-source")
    ready = [t for t in capabilities.get("media_ready", ()) if t.get("size") and sorted(t["size"]) == sorted(size or ())]
    label = preset.get("media_name") or "niestandardowego"
    if size and not ready:
        return [f"Papier formatu {label} nie jest załadowany w żadnym podajniku."]
    if source and not any(t.get("source") == source for t in ready):
        return [f"W podajniku {source} nie ma papieru formatu {label}."]
    wanted_type = media_col.get("media-type")
    if source and wanted_type and not any(t.get("source") == source and t.get("type") == wanted_type for t in ready):
        return [f"Podajnik {source} ma inny rodzaj nośnika niż {wanted_type}."]
    return []


def _document_warnings(preset: dict[str, Any], data: bytes, document_format: str) -> list[str]:
    if document_format != "application/pdf":
        return []
    page = pdf_page_size(data)
    expected = preset.get("page_size") or preset.get("media_name")
    if page is None or expected is None or page == expected:
        return []
    return [f"Dokument ma format {page}, a preset drukuje na {expected}; strony zostaną przeskalowane."]


def validate_print(file_path: str, preset: str, copies: int, *, settings: Any = None, client: Any = None) -> dict[str, Any]:
    """Validate-Job dla pliku, presetu i liczby kopii (bez druku): `ok`, błędy i ostrzeżenia (w tym atrybuty zignorowane)."""
    chosen, copies = _find_preset(preset), _check_copies(copies)
    settings, client = _settings_and_client(settings, client)
    path, data, document_format = _read_document(file_path, settings.max_print_bytes)
    capabilities = printer_support(client)["capabilities"]
    warnings = _media_warnings(chosen, capabilities) + _document_warnings(chosen, data, document_format)
    validation = _validate(client, build_job_attributes(chosen, copies, document_format, _job_name(path), None))
    if validation["ignored"]:
        warnings.append(f"Drukarka zignoruje atrybuty zlecenia: {', '.join(validation['ignored'])}.")
    elif validation["result"] == "warning":
        warnings.append(f"Drukarka zgłosiła zastrzeżenie w Validate-Job ({validation['detail']}).")
    errors = []
    if validation["result"] == "rejected":
        errors.append(f"Drukarka odrzuciła zlecenie w Validate-Job ({validation['detail']}).")
    elif validation["result"] == "ignored":
        errors.append("Drukarka zignorowałaby wykończenie presetu; wydruk nie miałby zszycia, dziurkowania ani złożenia.")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "preset": chosen["id"], "copies": copies,
            "document_format": document_format, "validate_job": validation["result"]}


def _audit(settings: Any, entry: dict[str, Any]) -> None:
    path = printer_data_path(settings, AUDIT_FILE)
    line = (json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    with _audit_lock:
        descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            os.write(descriptor, line)
        finally:
            os.close(descriptor)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def submit_print(file_path: str, preset: str, copies: int, actor: str, *, settings: Any = None, client: Any = None) -> dict[str, Any]:
    """Print-Job pliku z presetem; wynik `job_id` i stan zlecenia, wpis audytu także przy odmowie i błędzie."""
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 64:
        raise PrintRequestError("Druk wymaga zalogowanego użytkownika.")
    settings, client = _settings_and_client(settings, client)
    entry: dict[str, Any] = {"ts": _now_iso(), "actor": actor, "file_name": Path(str(file_path)).name, "preset": preset, "copies": copies,
                             "job_id": None}
    try:
        chosen, copies = _find_preset(preset), _check_copies(copies)
        path, data, document_format = _read_document(file_path, settings.max_print_bytes)
        support = printer_support(client)
        verdict = preset_support(chosen, support["capabilities"], support["validations"].get(chosen["id"]))
        if not verdict["supported"]:
            raise PrintRequestError(verdict["reason"])
        job_id = client.print_job(data, build_job_attributes(chosen, copies, document_format, _job_name(path), actor))
    except PrinterError as error:
        _audit(settings, {**entry, "result": "rejected" if isinstance(error, PrinterFormError) else "error", "detail": str(error)[:300]})
        raise
    try:
        state = map_job_state(client.get_job(job_id).get("job-state"))
    except PrinterError:
        state = "pending"
    _audit(settings, {**entry, "job_id": job_id, "result": "submitted", "state": state})
    return {"job_id": job_id, "state": state, "preset": chosen["id"], "copies": copies, "file_name": entry["file_name"]}


def map_job_state(value: Any) -> str:
    """`job-state` IPP (enum 3–9 albo słowo kluczowe) na stan interfejsu: pending, processing, completed, aborted, canceled."""
    if isinstance(value, int) and not isinstance(value, bool):
        return JOB_STATES.get(value, "pending")
    return JOB_STATE_KEYWORDS.get(str(value), "pending")


def job_status(job_id: int, *, settings: Any = None, client: Any = None) -> dict[str, Any]:
    if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id <= 0:
        raise PrintRequestError("Identyfikator zlecenia musi być dodatnią liczbą całkowitą.")
    settings, client = _settings_and_client(settings, client)
    job = client.get_job(job_id)
    impressions = job.get("job-impressions-completed")
    return {"job_id": job_id, "state": map_job_state(job.get("job-state")), "ipp_state": job.get("job-state-code", job.get("job-state")),
            "state_reasons": [str(r) for r in _as_list(job.get("job-state-reasons"))],
            "impressions_completed": impressions if isinstance(impressions, int) else None}
