# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy API modułu „Drukarka” (rejestrowane jednym wpisem `**printer_routes.trasy(self)` w server.py; wszystkie wymagają sesji).

Błędy w formacie `server.py` (`ok`, `kod`, `komunikat`) z polem `error` z kontraktu: 503 `printer_unavailable` (komputer albo
drukarka nie odpowiada, moduł wyłączony), 502 `printer_auth`, 400 `printer_form`, 501 `not_implemented`.
Zmiany idą przez okno potwierdzenia `akcje/przygotuj` → `akcje/wykonaj` (`printer_actions`: `printer.backup.create|restore|delete|import`,
`printer.print`, `printer.config.apply|revert`, `printer.password.change`, `printer.scan.start|delete`), nie tymi trasami.

  GET  /api/printer/status                  stan z ostatniego odczytu monitora (odczyt na żądanie, gdy nieświeży)
  GET  /api/printer/status/history?hours=24 próbki {ts, online, state, min_marker_level}
  GET  /api/printer/backups, /api/printer/restore-checklist
  GET  /api/printer/backups/status[?id=]    stan zadania kopii w tle (bez id: zadanie trwające i ostatnie zadania)
  GET  /api/printer/presets                 {presets, upload_dir} (katalog plików do druku dla `/api/pliki/wyslij`)
  GET  /api/printer/jobs?id=N               stan zlecenia druku
  POST /api/printer/print/validate          {"file_id" (ścieżka w upload_dir), "preset", "copies"}
  GET  /api/printer/config/groups, /api/printer/config/page?path=…, /api/printer/config/history, /api/printer/password/status
  GET  /api/printer/scan/capabilities       możliwości skanera eSCL (źródła, tryby koloru, formaty, rozdzielczości, obszar)
  GET  /api/printer/scan/status             stan skanera i zadań (eSCL) oraz zadanie skanowania w tle (`running`, `tasks`)
  GET  /api/printer/scan/tasks[?id=]        stan zadania skanowania w tle (bez id: trwające i ostatnie zadania; bez łączności z drukarką)
  GET  /api/printer/scans                   lista zapisanych skanów {scans (z pages i expires_at), usage, trash} (trash: czy skany mogą iść do kosza serwera)
  GET  /api/printer/scans/<name>            pobranie pliku skanu (Content-Type z formatu, Content-Disposition: attachment); trasa z końcówką w ścieżce
  GET  /api/printer/scans/<name>/preview?page=N  obraz strony do podglądu w panelu (JPEG albo PNG; 422 `printer_scan_preview`, gdy kodowania nie da się pokazać)
"""

from __future__ import annotations

import json
from collections.abc import Callable
from functools import partial
from http import HTTPStatus
from typing import Any
from urllib.parse import parse_qs, urlsplit

from . import printer_actions, printer_backup, printer_config, printer_print, printer_scan, printer_settings, printer_tasks
from .context import unix_z_iso
from .printer_ews import PrinterAuthError, PrinterError, PrinterFormError, PrinterNotImplemented, PrinterUnavailable
from .authentication import BladAkcji

HISTORY_DEFAULT_HOURS = 24
HISTORY_MAX_HOURS = 168
CONFIG_HISTORY_MAX = 1000
TASKS_SHOWN = 10
SCAN_TASKS_SHOWN = 5
SCAN_FILE_PREFIX = "/api/printer/scans/"
SCAN_PREVIEW_SUFFIX = "/preview"
MAX_PREVIEW_PAGE = 100000
MAX_QUERY_VALUE = 300


def _send(handler: Any, status: HTTPStatus, payload: dict[str, Any]) -> None:
    handler._wyslij(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def _error_status(error: Exception) -> tuple[HTTPStatus, str, str]:
    if isinstance(error, printer_settings.PrinterSettingsError):
        return HTTPStatus.SERVICE_UNAVAILABLE, "printer_unavailable", str(error)
    if isinstance(error, PrinterNotImplemented):
        return HTTPStatus.NOT_IMPLEMENTED, "not_implemented", error.message
    if isinstance(error, PrinterUnavailable):
        return HTTPStatus.SERVICE_UNAVAILABLE, "printer_unavailable", error.message
    if isinstance(error, PrinterAuthError):
        return HTTPStatus.BAD_GATEWAY, "printer_auth", error.message
    if isinstance(error, PrinterFormError):
        return HTTPStatus.BAD_REQUEST, "printer_form", error.message
    if isinstance(error, (printer_scan.ScanBusy, printer_scan.ScanTrashUnavailable)):
        return HTTPStatus.CONFLICT, error.code, error.message
    if isinstance(error, printer_scan.ScanPreviewUnavailable):
        return HTTPStatus.UNPROCESSABLE_ENTITY, error.code, error.message
    if isinstance(error, printer_scan.ScanNotFound):
        return HTTPStatus.NOT_FOUND, error.code, error.message
    assert isinstance(error, PrinterError)
    return HTTPStatus.BAD_GATEWAY, error.code, error.message


def send_error(handler: Any, error: Exception, **extra: Any) -> None:
    status, code, message = _error_status(error)
    _send(handler, status, {"ok": False, "kod": code, "error": code, "komunikat": message, **extra})


def _query(handler: Any) -> dict[str, str]:
    return {key: values[0] for key, values in parse_qs(urlsplit(handler.path).query).items() if values and len(values[0]) <= MAX_QUERY_VALUE}


def _int_param(query: dict[str, str], name: str, default: int | None, minimum: int, maximum: int) -> int:
    raw = query.get(name)
    if raw is None and default is not None:
        return default
    if raw is None or not raw.isascii() or not raw.isdigit() or not minimum <= int(raw) <= maximum:
        raise BladAkcji("dane-niepoprawne", f"Parametr {name} musi być liczbą od {minimum} do {maximum}.")
    return int(raw)


def _monitor(handler: Any) -> Any:
    monitor = getattr(handler.usluga, "printer", None)
    if monitor is None or not monitor.enabled():
        raise printer_settings.PrinterSettingsError("Moduł drukarki nie jest włączony na tym serwerze (brak sekcji printer w ustawieniach).")
    return monitor


def _status(handler: Any) -> None:
    monitor = _monitor(handler)
    settings = monitor.settings()
    status = monitor.current()
    checked = unix_z_iso(status.get("checked_at")) if status else None
    if status is None or checked is None or monitor.now() - checked > 2 * settings.poll_interval_s:
        status = monitor.poll_once() or status
    if status and status.get("online"):
        _send(handler, HTTPStatus.OK, {"ok": True, **status})
        return
    reason = (status or {}).get("error") or "Komputer biurowy albo drukarka nie odpowiada."
    send_error(handler, PrinterUnavailable(reason), status=status)


def _status_history(handler: Any) -> None:
    hours = _int_param(_query(handler), "hours", HISTORY_DEFAULT_HOURS, 1, HISTORY_MAX_HOURS)
    _send(handler, HTTPStatus.OK, {"ok": True, "hours": hours, "samples": _monitor(handler).history(hours)})


def _result(handler: Any, key: str, value: Any) -> None:
    _send(handler, HTTPStatus.OK, {"ok": True, key: value})


def _print_validate(handler: Any, request: dict[str, Any]) -> None:
    file_id, preset, copies = request.get("file_id"), request.get("preset"), request.get("copies", 1)
    if not isinstance(file_id, str) or not isinstance(preset, str) or isinstance(copies, bool) or not isinstance(copies, int) or not 1 <= copies <= 999:
        raise BladAkcji("dane-niepoprawne", "Podaj file_id, preset i copies (1–999).")
    file_path = printer_actions.upload_path(printer_settings.load(), file_id)
    _result(handler, "validation", printer_print.validate_print(file_path, preset, copies))


def _presets(handler: Any) -> None:
    upload_dir = printer_actions.upload_dir(printer_settings.load())
    _send(handler, HTTPStatus.OK, {"ok": True, "presets": printer_print.list_presets(), "upload_dir": str(upload_dir)})


def _backup_status(handler: Any) -> None:
    settings, task_id = printer_settings.load(), _query(handler).get("id")
    if task_id is not None:
        _result(handler, "task", printer_tasks.get(settings, task_id))
        return
    _send(handler, HTTPStatus.OK, {"ok": True, "running": printer_tasks.running(settings, printer_actions.BACKUP_GROUP),
                                   "tasks": printer_tasks.recent(settings, printer_actions.BACKUP_GROUP, TASKS_SHOWN)})


def _scan_tasks_view(settings: printer_settings.PrinterSettings) -> dict[str, Any]:
    return {"running": printer_tasks.running(settings, printer_actions.SCAN_GROUP), "progress": printer_scan.progress(),
            "tasks": printer_tasks.recent(settings, printer_actions.SCAN_GROUP, SCAN_TASKS_SHOWN)}


def _scan_status(handler: Any) -> None:
    settings = printer_settings.load()
    try:
        scanner = printer_scan.status()
    except PrinterError as error:
        send_error(handler, error, **_scan_tasks_view(settings))
        return
    _send(handler, HTTPStatus.OK, {"ok": True, "scanner": scanner, **_scan_tasks_view(settings)})


def _scan_tasks(handler: Any) -> None:
    settings, task_id = printer_settings.load(), _query(handler).get("id")
    if task_id is not None:
        _result(handler, "task", printer_tasks.get(settings, task_id))
        return
    _send(handler, HTTPStatus.OK, {"ok": True, **_scan_tasks_view(settings)})


def _scan_file(handler: Any, name: str) -> None:
    handler._wymagaj_sesji(aktywnosc=False)
    try:
        printer_settings.load()
        handle, entry = printer_scan.open_scan(name)
    except (PrinterError, printer_settings.PrinterSettingsError) as error:
        send_error(handler, error)
        return
    with handle:
        extension = name.rsplit(".", 1)[-1]
        handler._wyslij_strumien(handle, entry["size"], printer_scan.CONTENT_TYPE[extension],
                                 [("Content-Disposition", f'attachment; filename="{name}"')])


def _scans(handler: Any) -> None:
    settings = printer_settings.load()
    ustawienia = handler.usluga.ustawienia
    trash = printer_scan.trash_state(ustawienia.rm_kosz, ustawienia.kosz, settings.scans_dir)
    _send(handler, HTTPStatus.OK, {"ok": True, **printer_scan.list_scans(trash)})


def _scan_preview(handler: Any, name: str) -> None:
    handler._wymagaj_sesji(aktywnosc=False)
    try:
        printer_settings.load()
        page = _int_param(_query(handler), "page", 1, 1, MAX_PREVIEW_PAGE)
        content, content_type = printer_scan.preview(name, page)
    except (PrinterError, printer_settings.PrinterSettingsError) as error:
        send_error(handler, error)
        return
    handler._wyslij(HTTPStatus.OK, content, content_type, [("Content-Disposition", "inline")])


def trasa_prefiksowa(handler: Any, method: str, path: str) -> Callable[[], None] | None:
    """Trasy z końcówką w ścieżce (`GET /api/printer/scans/<name>` i `…/<name>/preview`), których nie da się wpisać do rejestru tras; nazwa musi mieć postać pliku skanu."""
    if method != "GET" or not path.startswith(SCAN_FILE_PREFIX):
        return None
    rest = path[len(SCAN_FILE_PREFIX):]
    if printer_scan.SCAN_NAME.match(rest):
        return partial(_scan_file, handler, rest)
    if rest.endswith(SCAN_PREVIEW_SUFFIX) and printer_scan.SCAN_NAME.match(rest[:-len(SCAN_PREVIEW_SUFFIX)]):
        return partial(_scan_preview, handler, rest[:-len(SCAN_PREVIEW_SUFFIX)])
    return None


def _groups() -> list[dict[str, Any]]:
    return [{**group, "pages": [{**page, "locked": not page.get("editable", False)} for page in group["pages"]]}
            for group in printer_config.list_groups()]


def _page(path: str) -> dict[str, Any]:
    page = printer_config.read_page(path)
    return {**page, "locked": not page.get("editable", False)}


def _history(limit: int) -> list[dict[str, Any]]:
    """Wpisy historii z polami widoku: `at`, `before`, `after` i `reverted` (czy późniejszy wpis cofnął tę zmianę)."""
    entries = printer_config.history(limit)
    reverted = {e.get("revert_of") for e in printer_config.history(CONFIG_HISTORY_MAX) if e.get("revert_of")}
    view = []
    for entry in entries:
        changes = entry.get("changes") if isinstance(entry.get("changes"), dict) else {}
        view.append({**entry, "at": entry.get("ts"), "reverted": entry.get("id") in reverted,
                     "before": {n: c.get("before") for n, c in changes.items() if isinstance(c, dict)},
                     "after": {n: c.get("after") for n, c in changes.items() if isinstance(c, dict)}})
    return view


def _checklist() -> list[dict[str, Any]]:
    return [{**step, "commands": [step["command"]]} if step.get("command") else step for step in printer_backup.restore_checklist()]


READS: dict[str, Callable[[Any], None]] = {
    "/api/printer/status": _status,
    "/api/printer/status/history": _status_history,
    "/api/printer/backups": lambda h: _result(h, "backups", printer_backup.list_backups()),
    "/api/printer/backups/status": _backup_status,
    "/api/printer/restore-checklist": lambda h: _result(h, "steps", _checklist()),
    "/api/printer/presets": _presets,
    "/api/printer/jobs": lambda h: _result(h, "job", printer_print.job_status(_int_param(_query(h), "id", None, 1, 2**31 - 1))),
    "/api/printer/config/groups": lambda h: _result(h, "groups", _groups()),
    "/api/printer/config/page": lambda h: _result(h, "page", _page(_path_param(h))),
    "/api/printer/config/history": lambda h: _result(h, "entries", _history(_int_param(_query(h), "limit", 100, 1, CONFIG_HISTORY_MAX))),
    "/api/printer/password/status": lambda h: _result(h, "password", printer_config.password_status()),
    "/api/printer/scan/capabilities": lambda h: _result(h, "capabilities", printer_scan.capabilities()),
    "/api/printer/scan/status": _scan_status,
    "/api/printer/scan/tasks": _scan_tasks,
    "/api/printer/scans": _scans,
}
WRITES: dict[str, Callable[[Any, dict[str, Any]], None]] = {
    "/api/printer/print/validate": _print_validate,
}


def _path_param(handler: Any) -> str:
    path = _query(handler).get("path", "")
    if not path.startswith("/") or any(c in path for c in "\r\n\x00"):
        raise BladAkcji("dane-niepoprawne", "Parametr path musi być ścieżką strony EWS zaczynającą się od /.")
    return path


def _handle_read(handler: Any, route: str) -> None:
    handler._wymagaj_sesji(aktywnosc=False)
    try:
        READS[route](handler)
    except (PrinterError, printer_settings.PrinterSettingsError) as error:
        send_error(handler, error)


def _handle_write(handler: Any, route: str) -> None:
    request = handler._zadanie_akcji("printer")
    handler._wymagaj_sesji(aktywnosc=True)
    try:
        _monitor(handler)
        WRITES[route](handler, request)
    except (PrinterError, printer_settings.PrinterSettingsError) as error:
        send_error(handler, error)


def trasy(handler: Any) -> dict[tuple[str, str], Callable[[], None]]:
    """Trasy modułu do rejestru tras usługi (jeden wpis w server.py)."""
    return {
        **{("GET", route): partial(_handle_read, handler, route) for route in READS},
        **{("POST", route): partial(_handle_write, handler, route) for route in WRITES},
    }
