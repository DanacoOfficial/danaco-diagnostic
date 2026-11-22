# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Stan drukarki i alarmy: wątek odpytuje drukarkę przez IPP (Get-Printer-Attributes) co `poll_interval_s` sekund.

Wynik trafia do `data/checks/printer.json` (format kontroli zewnętrznych, wersja 1), więc alarmy Diagnostic (e-mail i push)
działają bez zmian w `alerts.py`. Progi alarmów: toner i bęben poniżej `marker_alert_percent`, papier poniżej
`paper_alert_percent`, `printer-state-reasons` inne niż `none`, brak łączności dłużej niż `offline_alert_s`. Wszystkie alarmy
drukarki mają stan `uwaga` (ostrzeżenie), bez alarmu krytycznego. Historia próbek: `data/printer/status-history.jsonl` (7 dni).
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable
from typing import Any

from . import external_checks as kontrole_zewnetrzne, printer_scan, printer_settings
from .log import dziennik
from .context import iso, unix_z_iso
from .files import zapisz_atomowo
from .printer_ews import PrinterError
from .printer_ipp import PRINTER_STATES, IppClient
from .printer_settings import PrinterSettings

STATUS_ATTRIBUTES = [
    "printer-state", "printer-state-reasons", "printer-state-message", "marker-names", "marker-levels", "marker-low-levels",
    "marker-high-levels", "marker-types", "marker-colors", "media-ready", "media-col-ready", "printer-input-tray", "printer-alert",
    "printer-alert-description", "printer-up-time", "printer-impressions-completed", "printer-name", "printer-make-and-model",
    "printer-firmware-string-version",
]
CONTROL_SOURCE = "printer"
CONTROL_NAME = "Drukarka HP"
CONTROL_FILE = "printer.json"
HISTORY_FILE = "status-history.jsonl"
HISTORY_RETENTION_S = 7 * 86400
HISTORY_MAX_HOURS = 168
HISTORY_PRUNE_EVERY = 60
SCAN_CLEANUP_INTERVAL_S = 86400
CONTROL_KEY = re.compile(r"[^a-z0-9._-]+")
ALERT_KINDS = ("toner", "drum")
KIND_LABELS = {"toner": "Toner", "drum": "Bęben", "developer": "Zespół wywołujący", "belt": "Pas transferu", "cleaning": "Zespół czyszczący",
               "fuser": "Utrwalacz", "rollers": "Rolki transferu"}
MARKER_TYPE_KINDS = {"toner-cartridge": "toner", "toner": "toner", "opc": "drum", "developer": "developer", "fuser": "fuser",
                     "cleaner-unit": "cleaning", "waste-toner": "cleaning", "transfer-unit": "belt"}
REASON_LABELS = {
    "media-empty": "brak papieru", "media-low": "mało papieru", "media-jam": "zacięcie papieru", "media-needed": "potrzebny papier",
    "toner-low": "mało tonera", "toner-empty": "brak tonera", "marker-supply-low": "kończy się materiał eksploatacyjny",
    "marker-supply-empty": "brak materiału eksploatacyjnego", "marker-waste-almost-full": "pojemnik na zużyty toner prawie pełny",
    "marker-waste-full": "pojemnik na zużyty toner pełny", "door-open": "otwarte drzwiczki", "cover-open": "otwarta pokrywa",
    "input-tray-missing": "brak podajnika", "output-area-full": "odbiornik pełny", "paused": "drukarka wstrzymana",
    "offline": "drukarka w trybie offline", "spool-area-full": "brak miejsca na zlecenia", "other": "inny problem",
    "connecting-to-device": "łączenie z urządzeniem", "shutdown": "drukarka się wyłącza",
}
MEDIA_SIZES = {(21000, 29700): "iso_a4_210x297mm", (29700, 42000): "iso_a3_297x420mm", (14800, 21000): "iso_a5_148x210mm",
               (16200, 22900): "iso_c5_162x229mm", (22900, 32400): "iso_c4_229x324mm", (11000, 22000): "iso_dl_110x220mm",
               (11400, 16200): "iso_c6_114x162mm", (21590, 27940): "na_letter_8.5x11in"}
MARKER_ADVICE = "Wymień materiał eksploatacyjny albo zamów nowy (EWS drukarki: Mat. ekspl.)."
PAPER_ADVICE = "Uzupełnij papier w podajniku."
STATE_ADVICE = "Sprawdź komunikat na panelu drukarki."
OFFLINE_ADVICE = "Sprawdź, czy komputer biurowy jest włączony i tunel WireGuard działa; drukarka jest dostępna tylko przez ten komputer."


def _first(attrs: dict[str, list[Any]], name: str) -> Any:
    values = attrs.get(name) or []
    return values[0] if values else None


def _level(value: Any) -> int | None:
    """Poziom w procentach; wartości ujemne IPP (-1 brak, -2 nieznany, -3 „jest trochę”) dają None."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def marker_kind(name: str, marker_type: str | None) -> str:
    lowered = name.lower()
    if "roller" in lowered:
        return "rollers"
    if "clean" in lowered:
        return "cleaning"
    if "belt" in lowered:
        return "belt"
    if "drum" in lowered:
        return "drum"
    return MARKER_TYPE_KINDS.get(marker_type or "", "toner" if "cartridge" in lowered else "belt")


def _markers(attrs: dict[str, list[Any]]) -> list[dict[str, Any]]:
    names = attrs.get("marker-names") or []
    columns = {key: attrs.get(key) or [] for key in ("marker-levels", "marker-low-levels", "marker-high-levels", "marker-types", "marker-colors")}

    def column(key: str, index: int) -> Any:
        values = columns[key]
        return values[index] if index < len(values) else None

    markers = []
    for index, name in enumerate(names):
        marker_type = column("marker-types", index)
        markers.append({"name": str(name), "kind": marker_kind(str(name), marker_type), "type": marker_type, "color": column("marker-colors", index),
                        "level": _level(column("marker-levels", index)), "low_level": _level(column("marker-low-levels", index)),
                        "high_level": _level(column("marker-high-levels", index))})
    return markers


def parse_tray_entry(entry: str) -> dict[str, str]:
    """Wpis `printer-input-tray` (PWG 5100.13): `klucz=wartość;` rozdzielone średnikami."""
    result = {}
    for part in entry.split(";"):
        key, separator, value = part.partition("=")
        if separator and key.strip():
            result[key.strip()] = value.strip()
    return result


def _tray_id(name: str) -> str | None:
    match = re.fullmatch(r"(?i)tray[ -]?(\d+)", name.strip())
    return f"tray-{match.group(1)}" if match else None


def _media_name(collection: dict[str, list[Any]]) -> str | None:
    size = _first(collection, "media-size")
    if not isinstance(size, dict):
        return None
    x, y = _first(size, "x-dimension"), _first(size, "y-dimension")
    if not isinstance(x, int) or not isinstance(y, int):
        return None
    return MEDIA_SIZES.get((x, y)) or MEDIA_SIZES.get((y, x)) or f"custom_{x / 100:g}x{y / 100:g}mm"


def _trays(attrs: dict[str, list[Any]]) -> list[dict[str, Any]]:
    """Podajniki z `printer-input-tray`; papier z `media-col-ready` (kolejność jak `media-ready`). HP podaje `level` w procentach."""
    ready = [c for c in attrs.get("media-col-ready") or [] if isinstance(c, dict)]
    ready_names = attrs.get("media-ready") or []
    loaded: dict[str, dict[str, Any]] = {}
    for index, collection in enumerate(ready):
        source = _first(collection, "media-source")
        if isinstance(source, str):
            media = ready_names[index] if len(ready_names) == len(ready) and isinstance(ready_names[index], str) else _media_name(collection)
            loaded[source] = {"media": media, "type": _first(collection, "media-type")}
    trays = []
    for entry in attrs.get("printer-input-tray") or []:
        fields = parse_tray_entry(str(entry))
        tray_id = _tray_id(fields.get("name", ""))
        if tray_id is None:
            continue
        level = int(fields["level"]) if re.fullmatch(r"-?\d+", fields.get("level", "")) else None
        capacity = int(fields["maxcapacity"]) if re.fullmatch(r"\d+", fields.get("maxcapacity", "")) else None
        percent = level if level is not None and 0 <= level <= 100 else None
        media = loaded.get(tray_id, {})
        trays.append({"id": tray_id, "name": f"Podajnik {tray_id.split('-')[1]}", "media": media.get("media"), "type": media.get("type"),
                      "level_percent": percent, "capacity": capacity})
    return sorted(trays, key=lambda t: int(t["id"].split("-")[1]))


def build_status(attrs: dict[str, list[Any]], checked_at: float) -> dict[str, Any]:
    """Stan w kształcie kontraktu API (bez alarmów, które dolicza `compute_alerts`)."""
    reasons = [str(r) for r in attrs.get("printer-state-reasons") or [] if r] or ["none"]
    impressions = _first(attrs, "printer-impressions-completed")
    uptime = _first(attrs, "printer-up-time")
    return {
        "online": True, "checked_at": iso(checked_at), "state": PRINTER_STATES.get(_first(attrs, "printer-state"), "unknown"),
        "state_reasons": reasons, "state_message": _first(attrs, "printer-state-message") or "", "markers": _markers(attrs), "trays": _trays(attrs),
        "alerts": [], "counters": {"pages_total": impressions if isinstance(impressions, int) else None},
        "printer": {"name": _first(attrs, "printer-name"), "model": _first(attrs, "printer-make-and-model"),
                    "firmware": _first(attrs, "printer-firmware-string-version"), "uptime_s": uptime if isinstance(uptime, int) else None},
    }


def _key(text: str) -> str:
    return CONTROL_KEY.sub("-", text.lower()).strip("-")[:63] or "printer"


def _reason_label(reason: str) -> str:
    base = re.sub(r"-(report|warning|error)$", "", reason)
    return REASON_LABELS.get(base, reason)


def compute_alerts(status: dict[str, Any], settings: PrinterSettings, offline_for_s: float | None) -> list[dict[str, Any]]:
    """Alarmy według progów z ustawień drukarki (bez pola `since`, które nadaje monitor); przy braku łączności tylko alarm łączności."""
    if offline_for_s is not None:
        if offline_for_s < settings.offline_alert_s:
            return []
        minutes = int(offline_for_s // 60)
        return [{"id": "offline", "severity": "warning", "advice": OFFLINE_ADVICE,
                 "message": f"Komputer biurowy albo drukarka nie odpowiada od {minutes} min."}]
    alerts = []
    for marker in status.get("markers") or []:
        level = marker.get("level")
        if marker.get("kind") in ALERT_KINDS and level is not None and level < settings.marker_alert_percent:
            label = KIND_LABELS.get(marker["kind"], "Materiał")
            alerts.append({"id": _key(f"marker-low-{marker['name']}"), "severity": "warning", "advice": MARKER_ADVICE,
                           "message": f"{label} {marker['name']}: {level}% (próg {settings.marker_alert_percent}%)."})
    for tray in status.get("trays") or []:
        level = tray.get("level_percent")
        if level is not None and level < settings.paper_alert_percent:
            alerts.append({"id": _key(f"paper-low-{tray['id']}"), "severity": "warning", "advice": PAPER_ADVICE,
                           "message": f"{tray['name']}: papier {level}% (próg {settings.paper_alert_percent}%)."})
    if status.get("state") == "stopped":
        alerts.append({"id": "state-stopped", "severity": "warning", "advice": STATE_ADVICE, "message": "Drukarka zatrzymała drukowanie."})
    for reason in status.get("state_reasons") or []:
        if reason != "none":
            alerts.append({"id": _key(f"state-{reason}"), "severity": "warning", "advice": STATE_ADVICE,
                           "message": f"Drukarka zgłasza stan „{reason}” ({_reason_label(reason)})."})
    return alerts


def control_document(alerts: list[dict[str, Any]], measured_at: float, settings: PrinterSettings, online: bool) -> dict[str, Any]:
    """Plik `checks/printer.json` w formacie wersji 2 (`kontrole_zewnetrzne`)."""
    checks = [{"klucz": a["id"], "nazwa": "Drukarka", "stan": "uwaga", "tekst": a["message"], "rada": a.get("advice", ""), "od": a.get("since")}
              for a in alerts]
    if not checks:
        text = "Drukarka odpowiada, materiały i papier powyżej progów." if online else "Brak odpowiedzi drukarki krócej niż próg alarmu."
        checks.append({"klucz": "printer", "nazwa": "Drukarka", "stan": "ok", "tekst": text, "rada": "", "od": iso(measured_at)})
    return kontrole_zewnetrzne.jako_plik(CONTROL_SOURCE, CONTROL_NAME, iso(measured_at), max(600, 5 * settings.poll_interval_s), checks[:50])


def _min_marker_level(status: dict[str, Any]) -> int | None:
    levels = [m["level"] for m in status.get("markers") or [] if m.get("level") is not None]
    return min(levels) if levels else None


class PrinterMonitor:
    """Odpytywanie drukarki w wątku usługi; `current()` i `history()` obsługują trasy API."""

    def __init__(self, settings_source: Callable[[], PrinterSettings | None], stop: threading.Event,
                 clock: Callable[[], float] = time.time, client_factory: Callable[[PrinterSettings], Any] = IppClient) -> None:
        self._settings_source = settings_source
        self._stop = stop
        self._clock = clock
        self._client_factory = client_factory
        self._lock = threading.Lock()
        self._poll_lock = threading.Lock()
        self._current: dict[str, Any] | None = None
        self._last_online: dict[str, Any] | None = None
        self._offline_since: float | None = None
        self._since: dict[str, str] = {}
        self._polls = 0
        self._seeded = False
        self._next_scan_cleanup = 0.0
        printer_settings.configure(settings_source())

    def settings(self) -> PrinterSettings | None:
        current = self._settings_source()
        return current if current is not None and current.enabled else None

    def enabled(self) -> bool:
        return self.settings() is not None

    def now(self) -> float:
        return self._clock()

    def loop(self) -> None:
        while not self._stop.is_set():
            settings = self.settings()
            try:
                self.poll_once()
            except Exception as error:  # noqa: BLE001 - błąd jednego przebiegu nie zatrzymuje monitora
                dziennik.blad_zrodla("printer-status", error)
            self._stop.wait(settings.poll_interval_s if settings else 60)

    def current(self) -> dict[str, Any] | None:
        with self._lock:
            return self._current

    def poll_once(self) -> dict[str, Any] | None:
        """Jeden odczyt drukarki: stan, alarmy, plik kontroli i próbka historii; równoległe wywołania czekają na trwający odczyt."""
        settings = self.settings()
        printer_settings.configure(settings)
        if settings is None:
            return None
        with self._poll_lock:
            self._seed_since(settings)
            now = self._clock()
            try:
                attrs = self._client_factory(settings).get_attributes(STATUS_ATTRIBUTES)
            except PrinterError as error:
                status = self._offline_status(now, error.message)
            else:
                status = build_status(attrs, now)
                self._offline_since = None
            offline_for = None if status["online"] else now - (self._offline_since or now)
            status["alerts"] = self._with_since(compute_alerts(status, settings, offline_for), now)
            with self._lock:
                self._current = status
                if status["online"]:
                    self._last_online = status
            self._write_control(settings, status, now)
            self._append_history(settings, status, now)
            self._clean_scans(now)
            return status

    def _clean_scans(self, now: float) -> None:
        """Retencja skanów (wiek i limit miejsca) raz na dobę, także bez nowego skanu; błąd nie zatrzymuje monitora."""
        if now < self._next_scan_cleanup:
            return
        self._next_scan_cleanup = now + SCAN_CLEANUP_INTERVAL_S
        try:
            result = printer_scan.cleanup()
        except (PrinterError, OSError, printer_settings.PrinterSettingsError) as error:
            dziennik.blad_zrodla("printer-skany", error)
            return
        if result["removed"]:
            dziennik.info(f"drukarka: retencja skanów usunęła {len(result['removed'])} plików")

    def _offline_status(self, now: float, reason: str) -> dict[str, Any]:
        if self._offline_since is None:
            self._offline_since = now
        with self._lock:
            last = self._last_online
        return {"online": False, "checked_at": iso(now), "state": None, "state_reasons": [], "state_message": "", "error": reason,
                "offline_since": iso(self._offline_since), "last_online_at": last["checked_at"] if last else None,
                "markers": last["markers"] if last else [], "trays": last["trays"] if last else [], "alerts": [],
                "counters": last["counters"] if last else {"pages_total": None}, "printer": last["printer"] if last else {}}

    def _with_since(self, alerts: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
        active = {a["id"] for a in alerts}
        self._since = {key: value for key, value in self._since.items() if key in active}
        for alert in alerts:
            alert["since"] = self._since.setdefault(alert["id"], iso(now) or "")
        return alerts

    def _seed_since(self, settings: PrinterSettings) -> None:
        """Czas początku alarmów z poprzedniego pliku kontroli, żeby ponowne uruchomienie usługi nie przesuwało „od”."""
        if self._seeded:
            return
        self._seeded = True
        try:
            previous = json.loads((settings.data_dir / "checks" / CONTROL_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for check in previous.get("checks") or [] if isinstance(previous, dict) else []:
            if isinstance(check, dict) and check.get("state") == "warning" and isinstance(check.get("since"), str) and unix_z_iso(check["since"]):
                self._since[str(check.get("key"))] = check["since"]

    def _write_control(self, settings: PrinterSettings, status: dict[str, Any], now: float) -> None:
        document = control_document(status["alerts"], now, settings, status["online"])
        try:
            zapisz_atomowo(settings.data_dir / "checks" / CONTROL_FILE, json.dumps(document, ensure_ascii=False), 0o644)
        except OSError as error:
            dziennik.blad_zrodla("printer-kontrola", error)

    def _append_history(self, settings: PrinterSettings, status: dict[str, Any], now: float) -> None:
        sample = {"ts": iso(now), "online": status["online"], "state": status["state"], "min_marker_level": _min_marker_level(status)}
        try:
            path = printer_settings.printer_data_path(settings, HISTORY_FILE)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(sample) + "\n")
            self._polls += 1
            if self._polls % HISTORY_PRUNE_EVERY == 1:
                self._prune_history(settings, now)
        except (OSError, printer_settings.PrinterSettingsError) as error:
            dziennik.blad_zrodla("printer-historia", error)

    def _prune_history(self, settings: PrinterSettings, now: float) -> None:
        path = printer_settings.printer_data_path(settings, HISTORY_FILE)
        kept = [s for s in self._read_history(settings) if (unix_z_iso(s.get("ts")) or 0) >= now - HISTORY_RETENTION_S]
        zapisz_atomowo(path, "".join(json.dumps(s) + "\n" for s in kept), 0o640)

    @staticmethod
    def _read_history(settings: PrinterSettings) -> list[dict[str, Any]]:
        try:
            lines = (settings.data_dir / "printer" / HISTORY_FILE).read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        samples = []
        for line in lines:
            try:
                sample = json.loads(line)
            except ValueError:
                continue
            if isinstance(sample, dict) and isinstance(sample.get("ts"), str):
                samples.append(sample)
        return samples

    def history(self, hours: int) -> list[dict[str, Any]]:
        """Próbki `{ts, online, state, min_marker_level}` z ostatnich `hours` godzin (1–168), od najstarszej."""
        settings = self.settings()
        if settings is None:
            return []
        start = self._clock() - max(1, min(HISTORY_MAX_HOURS, hours)) * 3600
        return [s for s in self._read_history(settings) if (unix_z_iso(s["ts"]) or 0) >= start]
