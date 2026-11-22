# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor konfiguracji drukarki HP (formularze EWS z historią i cofaniem) oraz zmiana hasła administratora EWS.

Zapis idzie przez klienta `printer_ews`: odczyt formularza, zmiana tylko wskazanych pól, ponowny odczyt i porównanie.
Hasło administratora nie trafia do odpowiedzi, dziennika, historii ani treści wyjątku.
"""

import dataclasses
import json
import os
import re
import secrets
import stat
import string
import tempfile
import threading
from collections.abc import Iterable
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from . import printer_settings
from .printer_ews import (
    EwsClient, PrinterAuthError, PrinterError, PrinterFormError, PrinterUnavailable, login_check, reset_auth_backoff,
)
from .printer_settings import printer_data_path


GROUPS: tuple[tuple[str, str, tuple[tuple[str, str], ...]], ...] = (
    ("print-copy", "Druk i kopiowanie", (
        ("/hp/device/DefaultPrintOptions/Index", "Domyślne opcje druku"),
        ("/hp/device/GeneralPrintSettingsGroup/Index", "Ogólne ustawienia druku"),
        ("/hp/device/Copy/Index", "Kopiowanie"),
        ("/hp/device/StaplerStacker/Index", "Zszywacz i układacz"),
        ("/hp/device/RestrictColor/Index", "Ograniczenie koloru"),
        ("/hp/device/StoredJobManagement/Index", "Zapisane zlecenia"),
    )),
    ("scan", "Skanowanie i zestawy", (
        ("/hp/device/BasicSend/Index", "Skanowanie do e-mail"),
        ("/hp/device/Usb/Index", "Skanowanie na USB"),
        ("/hp/device/Folder/Index", "Skanowanie do folderu"),
        ("/hp/device/EmailDomainsRestriction/Index", "Ograniczenie domen e-mail"),
        ("/hp/device/QuickSets/Index", "Szybkie zestawy"),
    )),
    ("panel", "Panel i ekran główny", (
        ("/hp/device/DisplaySettings/Index", "Ustawienia wyświetlacza"),
        ("/hp/device/ControlPanelLanguageKeyboardLayout/Index", "Język i klawiatura panelu"),
        ("/hp/device/HomeScreenCustomization/Index", "Ekran główny"),
    )),
    ("mail-alerts", "Poczta i alarmy", (
        ("/hp/device/Alerts/Index", "Alarmy"),
        ("/hp/device/AutoSend/Index", "AutoSend"),
        ("/hp/device/PrintReportsAndPages/Index", "Raporty i serwery SMTP"),
    )),
    ("security", "Zabezpieczenia i protokoły", (
        ("/hp/device/GeneralSecurity/Index", "Zabezpieczenia ogólne"),
        ("/hp/device/AccountPolicy/Index", "Zasady kont"),
        ("/hp/device/ProtectStoredData/Index", "Ochrona zapisanych danych"),
        ("/hp/device/WebServicesSecurity/Index", "Zabezpieczenia usług sieciowych"),
        ("/application_param.htm", "Protokoły sieciowe"),
        ("/snmp_creds.html", "SNMP"),
        ("/secure_comm.html", "Komunikacja bezpieczna (TLS)"),
    )),
    ("time-power", "Czas i energia", (
        ("/hp/device/DateAndTime/Index", "Data i godzina"),
        ("/hp/device/SleepSchedule/Index", "Ustawienia energii"),
        ("/hp/device/ScheduledRestart/Index", "Zaplanowany restart"),
    )),
    ("supplies-trays", "Materiały i podajniki", (
        ("/hp/device/ManageSupplies/Index", "Materiały eksploatacyjne"),
        ("/hp/device/TrayManager/Index", "Zarządzanie podajnikami"),
        ("/hp/device/AdjustPaperTypes/Index", "Rodzaje papieru"),
    )),
    ("general", "Ogólne", (
        ("/hp/device/GeneralSettings/Index", "Ustawienia ogólne"),
        ("/hp/device/JobStatistics/Index", "Statystyka zadań"),
        ("/hp/device/OnlineSolutions/Index", "Rozwiązania online"),
        ("/hp/device/CalibrationCleaning/Index", "Kalibracja i czyszczenie"),
    )),
)
# Strony bez zwykłego formularza (kreator, interfejs programistyczny): tylko odczyt.
READ_ONLY_PAGES = ("/hp/device/QuickSets/Index", "/hp/device/HomeScreenCustomization/Index")
DEFAULT_FORBIDDEN = (
    "/tcpipv4.htm", "/tcpipv6.htm", "/network_id.htm", "/config_pro.htm", "/tcp_param.htm",
    "/hp/device/ResetFactoryDefaults", "/hp/device/FirmwareUpgrade", "/hp/device/PageRedirect/Index?id=firmwareupgrade",
    "/hp/device/BackupAndRestore", "/hp/device/ImportClone", "/hp/device/SolutionInstaller", "/websecurity/http_mgmt.html",
)
FORBIDDEN_LABELS = {
    "/tcpipv4.htm": "TCP/IP v4", "/tcpipv6.htm": "TCP/IP v6", "/network_id.htm": "Identyfikacja sieci",
    "/config_pro.htm": "Konfiguracja sieci", "/tcp_param.htm": "Parametry TCP/IP",
    "/hp/device/ResetFactoryDefaults": "Przywróć ustawienia fabryczne", "/hp/device/FirmwareUpgrade": "Aktualizacja firmware",
    "/hp/device/PageRedirect/Index?id=firmwareupgrade": "Aktualizacja firmware", "/hp/device/BackupAndRestore": "Archiwizacja i przywracanie",
    "/hp/device/ImportClone": "Import plików", "/hp/device/SolutionInstaller": "Instalator rozwiązań",
    "/websecurity/http_mgmt.html": "Zarządzanie HTTPS",
}

SAFE_PATH = re.compile(r"^/[A-Za-z0-9_./-]{1,150}(\?[A-Za-z0-9_=&-]{1,80})?$")
SENSITIVE_NAME = re.compile(r"(?i)(password|passwd|passphrase|pin\d*$|community|secret|encryptionkey|csrf)")
FIELD_NAME = re.compile(r"^[A-Za-z0-9_.:\[\]-]{1,120}$")
NUMBER_VALUE = re.compile(r"^-?\d{1,10}(\.\d{1,4})?$")
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
ENTRY_ID = re.compile(r"^\d{8}T\d{6}-[0-9a-f]{6}$")
SKIPPED_INPUT_TYPES = {"hidden", "password", "submit", "button", "image", "reset", "file"}
TEXT_INPUT_TYPES = {"", "text", "email", "url", "tel", "search", "date", "time"}
NUMBER_INPUT_TYPES = {"number", "range"}
SUBMIT_BUTTONS = ("FormButtonSubmit", "Apply", "Applie")
REVERTIBLE = {"verified", "mismatch", "rejected", "pending", "error"}
MAX_CHANGES = 60
MAX_TEXT = 1000
MAX_TEXTAREA = 4000
MAX_HISTORY = 1000
PASSWORD_LENGTH = 24
PASSWORD_ALPHABET = string.ascii_letters + string.digits

_history_lock = threading.Lock()
_password_lock = threading.Lock()


class ConfigVerificationError(PrinterFormError):
    """Zapis przyjęty, ale ponowny odczyt pokazuje inne wartości; `result` zawiera pola niezgodne."""

    def __init__(self, message: str, result: dict[str, Any]) -> None:
        super().__init__(message)
        self.result = result


@dataclasses.dataclass
class _Control:
    tag: str
    name: str
    kind: str
    value: str | None
    element_id: str
    checked: bool = False
    disabled: bool = False
    multiple: bool = False
    maxlength: int | None = None
    options: list[tuple[str, str, bool]] = dataclasses.field(default_factory=list)
    inline_label: str = ""
    title: str = ""


class _FormParser(HTMLParser):
    """Formularze strony z typami pól i etykietami <label>; nazwy znaczników bez rozróżniania wielkości liter (Jetdirect)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[tuple[str, list[_Control]]] = []
        self.labels: dict[str, str] = {}
        self.select_options: dict[str, list[str]] = {}
        self._controls: list[_Control] | None = None
        self._select: _Control | None = None
        self._option: list[Any] | None = None
        self._textarea: list[str] | None = None
        self._label: tuple[str, list[str], list[_Control]] | None = None
        self._textarea_control: _Control | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v if v is not None else "") for k, v in attrs}
        if tag == "form":
            self._controls = []
            self.forms.append((a.get("action", ""), self._controls))
        elif tag == "label":
            self._label = (a.get("for", ""), [], [])
        elif tag == "option":
            self._close_option()
            self._option = [_attr_value(attrs, "value"), [], "selected" in a]
        elif tag in ("input", "select", "textarea"):
            self._start_control(tag, a, attrs)

    def _start_control(self, tag: str, a: dict[str, str], attrs: list[tuple[str, str | None]]) -> None:
        maxlength = a.get("maxlength", "")
        control = _Control(
            tag=tag, name=a.get("name", ""), kind=a.get("type", "").lower() if tag == "input" else tag,
            value=_attr_value(attrs, "value"), element_id=a.get("id", ""), checked="checked" in a,
            disabled="disabled" in a or "readonly" in a, multiple="multiple" in a,
            maxlength=int(maxlength) if maxlength.isdigit() else None, title=a.get("title", ""),
        )
        if self._label is not None and not self._label[0]:
            self._label[2].append(control)
        if tag == "select":
            self._select = control
        elif tag == "textarea":
            self._textarea = []
            self._textarea_control = control
        if self._controls is not None:
            self._controls.append(control)

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._controls = None
        elif tag == "option":
            self._close_option()
        elif tag == "select":
            self._close_option()
            if self._select is not None and self._select.element_id:
                self.select_options[self._select.element_id] = [v for v, _, _ in self._select.options]
            self._select = None
        elif tag == "textarea" and self._textarea is not None and self._textarea_control is not None:
            self._textarea_control.value = "".join(self._textarea)
            self._textarea = None
        elif tag == "label" and self._label is not None:
            target, parts, inner = self._label
            text = " ".join("".join(parts).split()).rstrip(":").strip()
            if target and text:
                self.labels.setdefault(target, text)
            for control in inner:
                control.inline_label = control.inline_label or text
            self._label = None

    def handle_data(self, data: str) -> None:
        if self._option is not None:
            self._option[1].append(data)
        if self._textarea is not None:
            self._textarea.append(data)
        if self._label is not None:
            self._label[1].append(data)

    def _close_option(self) -> None:
        if self._option is None or self._select is None:
            self._option = None
            return
        value, parts, selected = self._option
        text = " ".join("".join(parts).split())
        self._select.options.append((text if value is None else value, text, selected))
        self._option = None


def _attr_value(attrs: list[tuple[str, str | None]], name: str) -> str | None:
    for key, value in attrs:
        if key == name:
            return value or ""
    return None


@dataclasses.dataclass
class _Page:
    path: str
    action: str
    fields: dict[str, dict[str, Any]]
    button: str
    button_value: str
    extra: dict[str, str] | None

    def value_of(self, name: str) -> str | None:
        field = self.fields.get(name)
        return None if field is None else field["value"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _forbidden_prefixes(settings: Any) -> list[str]:
    configured = getattr(settings, "forbidden_config_paths", None) or ()
    return [p.lower() for p in (*DEFAULT_FORBIDDEN, *configured) if isinstance(p, str) and p]


def _is_forbidden(path: str, settings: Any) -> bool:
    lowered = path.lower()
    return any(lowered.startswith(prefix) for prefix in _forbidden_prefixes(settings))


def _check_path(path: Any) -> str:
    if not isinstance(path, str) or not SAFE_PATH.match(path) or ".." in path or "//" in path:
        raise PrinterFormError("Nieprawidłowa ścieżka strony EWS.")
    return path


def _check_editable(path: str, settings: Any) -> None:
    if _is_forbidden(path, settings):
        raise PrinterFormError(f"Strona {path} jest zablokowana do edycji z Diagnostic.")
    if path.lower() in (p.lower() for p in READ_ONLY_PAGES):
        raise PrinterFormError(f"Strona {path} jest dostępna tylko do odczytu.")


def _check_actor(actor: Any) -> str:
    if not isinstance(actor, str) or not actor.strip():
        raise PrinterFormError("Brak nazwy użytkownika wykonującego zmianę.")
    return actor.strip()[:100]


def _select_form(forms: list[tuple[str, list[_Control]]], action: str) -> list[_Control]:
    candidates = [(a, c) for a, c in forms if "searchresult" not in a.lower()]
    for form_action, controls in candidates:
        if form_action == action:
            return controls
    for form_action, controls in candidates:
        if form_action.lower() == action.lower():
            return controls
    if len(candidates) == 1:
        return candidates[0][1]
    raise PrinterFormError("Nie znaleziono formularza strony w odpowiedzi drukarki.")


def _label_for(control: _Control, labels: dict[str, str], form_labels: dict[str, str]) -> str:
    return (labels.get(control.element_id) if control.element_id else None) or control.inline_label \
        or form_labels.get(control.name) or control.title or control.name


def _build_fields(controls: list[_Control], labels: dict[str, str], form: Any) -> dict[str, dict[str, Any]]:
    values: dict[str, str] = dict(getattr(form, "fields", {}) or {})
    selects: dict[str, list[tuple[str, str, bool]]] = dict(getattr(form, "selects", {}) or {})
    form_labels: dict[str, str] = dict(getattr(form, "labels", {}) or {})
    checkbox_count: dict[str, int] = {}
    for control in controls:
        if control.kind == "checkbox":
            checkbox_count[control.name] = checkbox_count.get(control.name, 0) + 1
    fields: dict[str, dict[str, Any]] = {}
    for control in controls:
        name = control.name
        if not name or not FIELD_NAME.match(name) or SENSITIVE_NAME.search(name) or control.kind in SKIPPED_INPUT_TYPES:
            continue
        label = _label_for(control, labels, form_labels)
        if control.kind == "radio":
            field = fields.setdefault(name, {"name": name, "type": "radio", "value": None, "options": [],
                                             "label": form_labels.get(name) or control.title or name, "disabled": False})
            option_value = control.value if control.value is not None else "on"
            field["options"].append({"value": option_value, "label": label})
            field["disabled"] = field["disabled"] or control.disabled
            if name in values:
                field["value"] = values[name]
            elif control.checked:
                field["value"] = option_value
            continue
        if name in fields:
            continue
        if control.kind == "checkbox":
            if checkbox_count.get(name, 0) > 1:
                continue
            checked_value = control.value or "on"
            fields[name] = {"name": name, "type": "checkbox", "value": checked_value if name in values else None,
                            "options": [{"value": checked_value, "label": label}], "label": label, "disabled": control.disabled}
            continue
        if control.tag == "select":
            if control.multiple:
                continue
            options = selects.get(name) or control.options
            current = values.get(name)
            if current is None:
                current = next((v for v, _, chosen in options if chosen), None)
            if current is None:
                continue
            fields[name] = {"name": name, "type": "select", "value": current,
                            "options": [{"value": v, "label": text} for v, text, _ in options], "label": label,
                            "disabled": control.disabled}
            continue
        if control.tag == "textarea":
            kind = "textarea"
        elif control.kind in NUMBER_INPUT_TYPES:
            kind = "number"
        elif control.kind in TEXT_INPUT_TYPES:
            kind = "text"
        else:
            continue
        if name not in values:
            continue
        fields[name] = {"name": name, "type": kind, "value": values[name], "options": [], "label": label,
                        "disabled": control.disabled}
        if control.maxlength:
            fields[name]["maxlength"] = control.maxlength
    return fields


def _submit_button(controls: list[_Control]) -> tuple[str, str]:
    buttons = {c.name: c.value or "" for c in controls if c.name and c.kind in ("submit", "button", "image")}
    for name in SUBMIT_BUTTONS:
        if name in buttons:
            return name, buttons[name] or ("Zastosuj" if name == "FormButtonSubmit" else "Apply")
    return "FormButtonSubmit", "Zastosuj"


def _page_extra(controls: list[_Control], parser: _FormParser) -> dict[str, str] | None:
    """Strona `secure_comm`: skrypt strony składa ukryte `cipherList` z listy `destinationSelect`; robimy to samo."""
    if any(c.name == "cipherList" for c in controls) and "destinationSelect" in parser.select_options:
        return {"cipherList": ",".join(parser.select_options["destinationSelect"])}
    return None


def _load_page(ews: Any, path: str) -> _Page:
    html = ews.get_page(path)
    form = ews.read_form(path)
    parser = _FormParser()
    parser.feed(html.replace("&#47;", "/"))
    parser.close()
    action = str(getattr(form, "action", "") or "")
    controls = _select_form(parser.forms, action)
    button, button_value = _submit_button(controls)
    return _Page(path=path, action=action, fields=_build_fields(controls, parser.labels, form), button=button,
                 button_value=button_value, extra=_page_extra(controls, parser))


def list_groups() -> list[dict]:
    settings = printer_settings.load()
    read_only = {p.lower() for p in READ_ONLY_PAGES}
    groups = [
        {"id": group_id, "label": label, "pages": [
            {"path": path, "label": page_label,
             "editable": path.lower() not in read_only and not _is_forbidden(path, settings)}
            for path, page_label in pages
        ]}
        for group_id, label, pages in GROUPS
    ]
    configured = [p for p in getattr(settings, "forbidden_config_paths", None) or () if isinstance(p, str) and p]
    locked = list(dict.fromkeys([*DEFAULT_FORBIDDEN, *configured]))
    groups.append({"id": "locked", "label": "Zablokowane do edycji", "pages": [
        {"path": path, "label": FORBIDDEN_LABELS.get(path, path), "editable": False} for path in locked
    ]})
    return groups


def read_page(path: str) -> dict:
    path = _check_path(path)
    settings = printer_settings.load()
    with EwsClient(settings) as ews:
        page = _load_page(ews, path)
    editable = not _is_forbidden(path, settings) and not _is_forbidden(page.action, settings) \
        and path.lower() not in (p.lower() for p in READ_ONLY_PAGES)
    return {"path": path, "form_action": page.action, "editable": editable, "fields": list(page.fields.values())}


def _normalize_value(field: dict[str, Any], value: Any) -> str | None:
    name, kind = field["name"], field["type"]
    if kind == "checkbox":
        checked_value = field["options"][0]["value"]
        if value is None or value is False or value in ("", "off"):
            return None
        if value is True or value == checked_value:
            return checked_value
        raise PrinterFormError(f"Pole {name}: nieprawidłowa wartość pola wyboru.")
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise PrinterFormError(f"Pole {name}: wartość musi być tekstem.")
    value = str(value)
    if kind in ("select", "radio"):
        if value not in {o["value"] for o in field["options"]}:
            raise PrinterFormError(f"Pole {name}: wartości nie ma na liście opcji drukarki.")
        return value
    if kind == "number" and not NUMBER_VALUE.match(value):
        raise PrinterFormError(f"Pole {name}: oczekiwana liczba.")
    limit = min(field.get("maxlength") or MAX_TEXT, MAX_TEXT) if kind != "textarea" else MAX_TEXTAREA
    if len(value) > limit:
        raise PrinterFormError(f"Pole {name}: wartość dłuższa niż {limit} znaków.")
    if CONTROL_CHARS.search(value) or (kind != "textarea" and ("\n" in value or "\r" in value or "\t" in value)):
        raise PrinterFormError(f"Pole {name}: niedozwolone znaki sterujące.")
    return value


def _validate_changes(page: _Page, changes: dict[str, Any]) -> dict[str, str | None]:
    unknown = [n for n in changes if not isinstance(n, str) or n not in page.fields]
    if unknown:
        listed = ", ".join(str(n)[:60] for n in unknown[:10])
        raise PrinterFormError(f"Nieznane albo niedozwolone pola formularza: {listed}.")
    normalized: dict[str, str | None] = {}
    for name, value in changes.items():
        field = page.fields[name]
        if field["disabled"]:
            raise PrinterFormError(f"Pole {name} jest nieaktywne na stronie drukarki.")
        normalized[name] = _normalize_value(field, value)
    return normalized


def _history_file(settings: Any) -> Path:
    return Path(printer_data_path(settings, "config-history.jsonl"))


def _append_history(settings: Any, record: dict[str, Any]) -> None:
    target = _history_file(settings)
    line = json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
    with _history_lock:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())


def _read_history(settings: Any) -> list[dict[str, Any]]:
    try:
        lines = _history_file(settings).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise PrinterError("Nie można odczytać historii zmian konfiguracji drukarki.") from exc
    entries: dict[str, dict[str, Any]] = {}
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict) or not isinstance(record.get("id"), str):
            continue
        if "path" in record:
            entries[record["id"]] = dict(record)
        elif record["id"] in entries:
            entries[record["id"]].update({k: v for k, v in record.items() if k != "id"})
    return list(entries.values())


def _apply(path: Any, changes: Any, actor: Any, kind: str, revert_of: str | None = None) -> dict:
    path = _check_path(path)
    actor = _check_actor(actor)
    settings = printer_settings.load()
    _check_editable(path, settings)
    if not isinstance(changes, dict) or not changes:
        raise PrinterFormError("Brak zmian do zapisania.")
    if len(changes) > MAX_CHANGES:
        raise PrinterFormError(f"Za dużo pól w jednej zmianie (najwyżej {MAX_CHANGES}).")
    with EwsClient(settings) as ews:
        page = _load_page(ews, path)
        if _is_forbidden(page.action, settings):
            raise PrinterFormError("Formularz strony zapisuje do adresu zablokowanego do edycji.")
        wanted = _validate_changes(page, changes)
        effective = {n: v for n, v in wanted.items() if page.value_of(n) != v}
        if not effective:
            return {"ok": True, "verified": {}, "mismatches": {}, "entry_id": None}
        entry_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(3)
        _append_history(settings, {
            "id": entry_id, "ts": _now(), "actor": actor, "path": path, "action": page.action, "kind": kind,
            "revert_of": revert_of, "status": "pending",
            "changes": {n: {"before": page.value_of(n), "after": v} for n, v in effective.items()},
        })
        try:
            result = ews.submit_form(path, effective, remove=list(page.extra or ()), button=page.button,
                                     button_value=page.button_value, action=page.action, extra=page.extra)
            after = _load_page(ews, path)
        except PrinterError as exc:
            _append_history(settings, {"id": entry_id, "status": "error", "finished_at": _now(), "message": type(exc).__name__})
            raise
    actual = {n: after.value_of(n) for n in effective}
    mismatches = {n: {"expected": v, "actual": actual[n]} for n, v in effective.items() if actual[n] != v}
    verified = {n: actual[n] for n in effective if n not in mismatches}
    accepted = bool(result.ok or getattr(result, "mismatched", None))
    status = "verified" if accepted and not mismatches else ("mismatch" if accepted else "rejected")
    message = " ".join(str(getattr(result, "message", "") or "").split())[:300]
    _append_history(settings, {"id": entry_id, "status": status, "finished_at": _now(), "actual": actual,
                               "mismatches": mismatches, "message": message})
    if not accepted:
        raise PrinterFormError(f"Drukarka odrzuciła zapis strony {path}: {message or 'brak komunikatu'}.")
    if mismatches:
        names = ", ".join(sorted(mismatches))
        raise ConfigVerificationError(
            f"Po zapisie strona {path} pokazuje inne wartości pól: {names}.",
            {"ok": False, "verified": verified, "mismatches": mismatches, "entry_id": entry_id},
        )
    return {"ok": True, "verified": verified, "mismatches": {}, "entry_id": entry_id}


def apply_changes(path: str, changes: dict, actor: str) -> dict:
    return _apply(path, changes, actor, "apply")


def history(limit: int = 100) -> list[dict]:
    try:
        limit = max(1, min(int(limit), MAX_HISTORY))
    except (TypeError, ValueError) as exc:
        raise PrinterFormError("Nieprawidłowy limit historii.") from exc
    return list(reversed(_read_history(printer_settings.load())))[:limit]


def revert(entry_id: str, actor: str) -> dict:
    if not isinstance(entry_id, str) or not ENTRY_ID.match(entry_id):
        raise PrinterFormError("Nieprawidłowy identyfikator wpisu historii.")
    entry = next((e for e in _read_history(printer_settings.load()) if e["id"] == entry_id), None)
    if entry is None:
        raise PrinterFormError("Nie ma takiego wpisu w historii zmian.")
    if entry.get("status") not in REVERTIBLE or not isinstance(entry.get("changes"), dict):
        raise PrinterFormError("Tego wpisu historii nie można cofnąć.")
    restore = {name: change.get("before") for name, change in entry["changes"].items() if isinstance(change, dict)}
    return _apply(entry["path"], restore, actor, "revert", revert_of=entry_id)


def _generate_password() -> str:
    while True:
        candidate = "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(PASSWORD_LENGTH))
        if any(c.islower() for c in candidate) and any(c.isupper() for c in candidate) and any(c.isdigit() for c in candidate):
            return candidate


def _scrub(text: str, hidden: Iterable[str]) -> str:
    for value in hidden:
        if value:
            text = text.replace(value, "***")
    return text


def _scrubbed_error(exc: PrinterError, hidden: Iterable[str]) -> PrinterError:
    message = _scrub(str(exc), hidden)
    try:
        return type(exc)(message)
    except TypeError:
        return PrinterError(message)


def _stage_secret(target: Path, value: str) -> Path:
    """Plik przejściowy w katalogu docelowym z prawami i grupą obecnego pliku, zapisany na dysk przed użyciem."""
    try:
        current = os.stat(target)
    except OSError as exc:
        raise PrinterAuthError("Brak pliku z hasłem administratora drukarki.") from exc
    try:
        handle, name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".new", dir=target.parent)
    except OSError as exc:
        raise PrinterError("Katalog pliku hasła drukarki nie pozwala na zapis; hasła nie zmieniono.") from exc
    try:
        try:
            os.fchown(handle, -1, current.st_gid)
        except OSError:
            pass
        os.fchmod(handle, stat.S_IMODE(current.st_mode))
        os.write(handle, (value + "\n").encode("utf-8"))
        os.fsync(handle)
    except OSError as exc:
        os.close(handle)
        Path(name).unlink(missing_ok=True)
        raise PrinterError("Nie udało się przygotować pliku hasła drukarki; hasła nie zmieniono.") from exc
    os.close(handle)
    return Path(name)


def _fsync_dir(directory: Path) -> None:
    handle = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def _login_state(settings: Any) -> bool | None:
    """True lub False według odpowiedzi drukarki; None, gdy drukarka nie odpowiada. Przerwa po nieudanym logowaniu nie dotyczy
    tej kontroli, bo w przebiegu zmiany hasła logowań jest najwyżej trzy."""
    reset_auth_backoff()
    try:
        return bool(login_check(settings))
    except PrinterUnavailable:
        return None
    except PrinterError:
        return False


def _write_meta(settings: Any, data: dict[str, Any]) -> None:
    target = Path(printer_data_path(settings, "password-meta.json"))
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".new", dir=target.parent)
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(name, target)


def _read_meta(settings: Any) -> dict[str, Any]:
    try:
        data = json.loads(Path(printer_data_path(settings, "password-meta.json")).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _resolve_failed_change(settings: Any, staged_settings: Any, staged: Path, target: Path, old: str, new: str,
                           change_error: PrinterError | None) -> PrinterError:
    """Nowe hasło nie przeszło weryfikacji: powrót do starego hasła albo zachowanie nowego do ręcznej kontroli."""
    if change_error is None:
        reset_auth_backoff()
        try:
            with EwsClient(staged_settings) as ews:
                ews.change_admin_password(old)
        except PrinterError:
            pass
    if _login_state(settings) is True:
        staged.unlink(missing_ok=True)
        if change_error is not None:
            return _scrubbed_error(change_error, (old, new))
        return PrinterAuthError("Nowe hasło nie przeszło weryfikacji logowania; drukarka ma poprzednie hasło.")
    quarantine = _quarantine(staged, target)
    return PrinterUnavailable(
        f"Nie ustalono, które hasło działa w drukarce. Poprzednie zostaje w {target.name}, "
        f"nowe zapisano w {quarantine.name} do ręcznej kontroli."
    )


def _quarantine(staged: Path, target: Path) -> Path:
    quarantine = target.with_name(target.name + ".unverified")
    os.replace(staged, quarantine)
    return quarantine


def change_password(actor: str) -> dict:
    actor = _check_actor(actor)
    settings = printer_settings.load()
    target = Path(settings.admin_password_file)
    with _password_lock:
        try:
            old = printer_settings.read_secret(target)
        except (OSError, ValueError) as exc:
            raise PrinterAuthError("Brak pliku z hasłem administratora drukarki albo plik jest pusty.") from exc
        if not old:
            raise PrinterAuthError("Plik hasła administratora drukarki jest pusty.")
        new = _generate_password()
        staged = _stage_secret(target, new)
        staged_settings = dataclasses.replace(settings, admin_password_file=staged)
        logged_in = False
        try:
            change_error: PrinterError | None = None
            try:
                with EwsClient(settings) as ews:
                    logged_in = True
                    ews.change_admin_password(new)
            except PrinterError as exc:
                if not logged_in:
                    raise _scrubbed_error(exc, (old, new)) from None
                change_error = exc
            if _login_state(staged_settings) is not True:
                error = _resolve_failed_change(settings, staged_settings, staged, target, old, new, change_error)
                raise error from None
            os.replace(staged, target)
            _fsync_dir(target.parent)
        finally:
            if staged.exists():
                if logged_in:
                    _quarantine(staged, target)
                else:
                    staged.unlink(missing_ok=True)
        changed_at = _now()
        _write_meta(settings, {"changed_at": changed_at, "actor": actor})
    return {"ok": True, "changed_at": changed_at}


def password_status() -> dict:
    settings = printer_settings.load()
    try:
        present = Path(settings.admin_password_file).stat().st_size > 0
    except OSError:
        present = False
    changed_at = _read_meta(settings).get("changed_at")
    return {"set": present, "changed_at": changed_at if isinstance(changed_at, str) else None}
