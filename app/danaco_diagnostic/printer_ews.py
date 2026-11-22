# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Klient EWS drukarki HP (FutureSmart 5): logowanie administratora, odczyt i zapis formularzy, wylogowanie.

Jedna sesja administratora naraz w całym procesie (globalna blokada), bo drukarka ma limit równoległych sesji. Hasło
czytane z pliku przy każdym logowaniu; nie trafia do dziennika, komunikatów, wyjątków ani `repr`. Reguły budowy zapisu
formularza: specyfikacja modułu, zasady odczytu formularza (zaznaczenie po atrybucie `checked`, pola haseł i PIN pomijane, przycisk w ciele).
"""

from __future__ import annotations

import http.client
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlencode, urlsplit

from .log import dziennik
from .printer_settings import PrinterSettings, PrinterSettingsError, read_secret

SIGN_IN_PATH = "/hp/device/SignIn/Index"
SIGN_OUT_PATH = "/hp/device/SignIn/Leave"
PASSWORD_PATH = "/hp/device/GeneralSecurity/Index"
STATUS_PATH = "/hp/device/DeviceStatus/Index"
SIGNED_IN_MARKER = re.compile(r"isSignedIn\s*=\s*['\"]True['\"]")
CSRF_SCRIPT = re.compile(r"""var\s+CSRFToken\s*=\s*["']([^"']+)["']""")
SUCCESS_MARKERS = ("Operacja została wykonana pomyślnie", "The operation was successful")
MESSAGE_PATTERN = re.compile(r"(Operacja[^|]{0,160}|[^|]{0,60}(?:nieprawidłow|Nieprawidłow|musi|wymagan|Błąd|błąd|rror)[^|]{0,160})")
SECRET_FIELD = re.compile(r"(?i)(password|passwd|servicepin|pin$)")
SEARCH_FORM_ACTION = "/hp/device/SearchResult/"
SKIPPED_INPUT_TYPES = {"submit", "button", "image", "reset", "file"}
MAX_PAGE_BYTES = 8 * 1024 * 1024
MAX_REDIRECTS = 5
LOCK_TIMEOUT_S = 900.0
AUTH_BACKOFF_S = 300.0
MIN_PASSWORD_LENGTH = 8
USER_AGENT = "danaco-diagnostic-printer"

_session_lock = threading.Lock()
_auth_state_lock = threading.Lock()
_last_auth_failure = 0.0


class PrinterError(Exception):
    """Błąd modułu drukarki; `code` to kod błędu API z kontraktu, `message` zdanie po polsku bez sekretów."""

    code = "printer_error"

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


class PrinterUnavailable(PrinterError):
    code = "printer_unavailable"


class PrinterBusy(PrinterUnavailable):
    """Inna operacja administratora trzyma sesję EWS dłużej niż limit oczekiwania."""


class PrinterAuthError(PrinterError):
    code = "printer_auth"


class PrinterFormError(PrinterError):
    code = "printer_form"


class PrinterNotImplemented(PrinterError):
    """Funkcja części modułu, która nie jest jeszcze dostarczona (API odpowiada 501)."""

    code = "not_implemented"

    def __init__(self, feature: str) -> None:
        super().__init__(f"Funkcja „{feature}” modułu drukarki nie jest jeszcze dostępna.")


@dataclass
class EwsForm:
    """Formularz strony EWS. `fields` to wartości do odesłania (także ukryte), bez pól haseł i PIN; odznaczony checkbox nie ma klucza."""

    action: str
    method: str = "post"
    enctype: str = "application/x-www-form-urlencoded"
    fields: dict[str, str] = field(default_factory=dict)
    selects: dict[str, list[tuple[str, str, bool]]] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    hidden: dict[str, str] = field(default_factory=dict)
    buttons: list[str] = field(default_factory=list)
    button_values: dict[str, str] = field(default_factory=dict)
    types: dict[str, str] = field(default_factory=dict)
    radios: dict[str, list[tuple[str, str, bool]]] = field(default_factory=dict)
    multi: dict[str, list[str]] = field(default_factory=dict)
    secret_fields: list[str] = field(default_factory=list)
    disabled: list[str] = field(default_factory=list)

    def pairs(self) -> list[tuple[str, str]]:
        """Pary nazwa-wartość w kolejności formularza; pola wielowartościowe (`multi`) rozwinięte."""
        result: list[tuple[str, str]] = []
        for name, value in self.fields.items():
            result.extend((name, v) for v in self.multi.get(name, [value]))
        return result


@dataclass
class EwsResult:
    ok: bool
    status: int
    message: str
    html: str = field(repr=False, default="")
    verified: dict[str, str | None] = field(default_factory=dict)
    mismatched: list[str] = field(default_factory=list)


@dataclass
class _Control:
    name: str
    kind: str
    value: str
    checked: bool = False
    element_id: str | None = None
    disabled: bool = False
    options: list[tuple[str, str, bool]] = field(default_factory=list)


@dataclass
class _ParsedForm:
    action: str
    method: str
    enctype: str
    controls: list[_Control] = field(default_factory=list)
    buttons: list[tuple[str, str]] = field(default_factory=list)


class _FormParser(HTMLParser):
    """Formularze strony: pola, przyciski, opcje i etykiety; znaczniki i atrybuty bez rozróżniania wielkości liter (strony Jetdirect)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[_ParsedForm] = []
        self.labels: dict[str, str] = {}
        self._form: _ParsedForm | None = None
        self._select: _Control | None = None
        self._option: tuple[str | None, bool] | None = None
        self._option_text: list[str] = []
        self._textarea: _Control | None = None
        self._textarea_text: list[str] = []
        self._label_for: str | None = None
        self._label_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name: (value if value is not None else "") for name, value in attrs}
        flags = {name for name, _ in attrs}
        if tag == "form":
            self._form = _ParsedForm(attributes.get("action", "").strip(), attributes.get("method", "get").lower(),
                                     attributes.get("enctype", "application/x-www-form-urlencoded").lower())
            self.forms.append(self._form)
        elif tag == "label":
            self._label_for, self._label_text = attributes.get("for"), []
        elif self._form is None:
            return
        elif tag == "input":
            self._input(attributes, flags)
        elif tag == "select" and attributes.get("name"):
            kind = "select-multiple" if "multiple" in flags else "select"
            self._select = _Control(attributes["name"], kind, "", element_id=attributes.get("id"), disabled="disabled" in flags)
            self._form.controls.append(self._select)
        elif tag == "option" and self._select is not None:
            self._finish_option()
            self._option, self._option_text = (attributes.get("value"), "selected" in flags), []
        elif tag == "textarea" and attributes.get("name"):
            self._textarea = _Control(attributes["name"], "textarea", "", element_id=attributes.get("id"), disabled="disabled" in flags)
            self._textarea_text = []

    def _input(self, attributes: dict[str, str], flags: set[str]) -> None:
        assert self._form is not None
        name = attributes.get("name", "")
        kind = attributes.get("type", "text").strip().lower() or "text"
        if not name:
            return
        if kind in ("submit", "image", "button"):
            if kind != "button":
                self._form.buttons.append((name, attributes.get("value", "")))
            return
        if kind in SKIPPED_INPUT_TYPES:
            return
        default_value = "on" if kind in ("checkbox", "radio") else ""
        self._form.controls.append(_Control(name, kind, attributes.get("value", default_value), checked="checked" in flags,
                                            element_id=attributes.get("id"), disabled="disabled" in flags))

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._finish_option()
            self._form = None
        elif tag == "label":
            if self._label_for:
                self.labels[self._label_for] = " ".join("".join(self._label_text).split())
            self._label_for = None
        elif tag == "option":
            self._finish_option()
        elif tag == "select":
            self._finish_option()
            self._select = None
        elif tag == "textarea" and self._textarea is not None and self._form is not None:
            self._textarea.value = "".join(self._textarea_text)
            self._form.controls.append(self._textarea)
            self._textarea = None

    def handle_data(self, data: str) -> None:
        if self._label_for is not None:
            self._label_text.append(data)
        if self._option is not None:
            self._option_text.append(data)
        if self._textarea is not None:
            self._textarea_text.append(data)

    def _finish_option(self) -> None:
        if self._option is None or self._select is None:
            self._option = None
            return
        value, selected = self._option
        label = " ".join("".join(self._option_text).split())
        self._select.options.append((label if value is None else value, label, selected))
        self._option = None


def page_text(html: str) -> str:
    """Tekst strony bez skryptów i znaczników; fragmenty rozdzielone „|” (do wyszukania komunikatu wyniku)."""
    without_scripts = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html)
    text = re.sub(r"<[^>]+>", "|", without_scripts)
    return re.sub(r"(\|\s*)+", "|", re.sub(r"\s+", " ", unescape(text)))


def csrf_token(html: str) -> str | None:
    parser = _FormParser()
    parser.feed(html)
    for form in parser.forms:
        for control in form.controls:
            if control.name == "CSRFToken" and control.value:
                return control.value
    match = CSRF_SCRIPT.search(html)
    return match.group(1) if match else None


def _is_secret(control: _Control) -> bool:
    return control.kind == "password" or bool(SECRET_FIELD.search(control.name))


def _build_form(parsed: _ParsedForm, labels_by_id: dict[str, str], page_csrf: str | None) -> EwsForm:
    form = EwsForm(action=parsed.action, method=parsed.method, enctype=parsed.enctype)
    for control in parsed.controls:
        if control.element_id and control.element_id in labels_by_id:
            form.labels.setdefault(control.name, labels_by_id[control.element_id])
        if _is_secret(control):
            if control.name not in form.secret_fields:
                form.secret_fields.append(control.name)
            continue
        form.types.setdefault(control.name, control.kind)
        if control.disabled and control.name not in form.disabled:
            form.disabled.append(control.name)
        if control.kind == "radio":
            label = labels_by_id.get(control.element_id or "", control.value)
            form.radios.setdefault(control.name, []).append((control.value, label, control.checked))
        values: list[str]
        if control.kind in ("checkbox", "radio"):
            values = [control.value] if control.checked else []
        elif control.kind in ("select", "select-multiple"):
            form.selects[control.name] = list(control.options)
            chosen = [value for value, _, selected in control.options if selected]
            if control.kind == "select" and not chosen and control.options:
                chosen = [control.options[0][0]]
            values = chosen if control.kind == "select-multiple" else chosen[:1]
        else:
            values = [control.value]
        if control.kind == "hidden":
            form.hidden[control.name] = control.value
        for value in values:
            if control.name in form.fields:
                form.multi.setdefault(control.name, [form.fields[control.name]]).append(value)
            else:
                form.fields[control.name] = value
        if control.kind == "select-multiple" and len(values) == 1:
            form.multi[control.name] = list(values)
    for name, value in parsed.buttons:
        if name not in form.buttons:
            form.buttons.append(name)
            form.button_values[name] = value
    if "CSRFToken" not in form.fields and page_csrf:
        form.fields["CSRFToken"] = page_csrf
        form.hidden["CSRFToken"] = page_csrf
    return form


def parse_forms(html: str) -> list[EwsForm]:
    """Wszystkie formularze strony (z wyszukiwarką EWS); akcja z encjami `&#47;` zamienionymi na `/`."""
    parser = _FormParser()
    parser.feed(html)
    parser.close()
    script_csrf = CSRF_SCRIPT.search(html)
    return [_build_form(f, parser.labels, script_csrf.group(1) if script_csrf else None) for f in parser.forms]


def select_form(forms: list[EwsForm], action: str | None = None) -> EwsForm | None:
    """Formularz o podanej akcji, a bez niej pierwszy formularz strony inny niż wyszukiwarka EWS."""
    if action is not None:
        wanted = action.replace("&#47;", "/")
        return next((f for f in forms if f.action.replace("&#47;", "/") == wanted), None)
    return next((f for f in forms if SEARCH_FORM_ACTION not in f.action), None)


def response_message(html: str) -> tuple[bool, str]:
    """Czy strona po zapisie potwierdza powodzenie i krótki komunikat drukarki (sukces albo błąd walidacji)."""
    text = page_text(html)
    for marker in SUCCESS_MARKERS:
        if marker in text:
            return True, marker
    match = MESSAGE_PATTERN.search(text)
    return False, match.group(0).strip(" |") if match else ""


def _encode_multipart(pairs: list[tuple[str, str]]) -> tuple[bytes, str]:
    boundary = "----danaco" + secrets.token_hex(12)
    chunks: list[bytes] = []
    for name, value in pairs:
        chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode() + value.encode() + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _auth_backoff_left() -> float:
    with _auth_state_lock:
        return max(0.0, _last_auth_failure + AUTH_BACKOFF_S - time.monotonic()) if _last_auth_failure else 0.0


def _record_auth_result(ok: bool) -> None:
    global _last_auth_failure
    with _auth_state_lock:
        _last_auth_failure = 0.0 if ok else time.monotonic()


def reset_auth_backoff() -> None:
    """Zdejmuje przerwę po nieudanym logowaniu (np. po wpisaniu nowego hasła do pliku)."""
    _record_auth_result(True)


class _HttpSession:
    """Połączenia HTTP do EWS z nagłówkiem Host drukarki, ciasteczkami sesji i przekierowaniami w obrębie drukarki."""

    def __init__(self, settings: PrinterSettings) -> None:
        self.settings = settings
        self.cookies: dict[str, str] = {}

    def request(self, method: str, path: str, body: bytes | None = None, content_type: str | None = None) -> tuple[int, str, str]:
        """Status, ostateczna ścieżka i HTML; przekierowania 30x idą metodą GET."""
        for _ in range(MAX_REDIRECTS + 1):
            status, location, html = self._once(method, path, body, content_type)
            if status in (301, 302, 303, 307, 308) and location:
                target = urlsplit(location)
                path = (target.path or "/") + (f"?{target.query}" if target.query else "")
                method, body, content_type = "GET", None, None
                continue
            return status, path, html
        raise PrinterUnavailable("Drukarka zwraca zbyt wiele przekierowań.")

    def _once(self, method: str, path: str, body: bytes | None, content_type: str | None) -> tuple[int, str | None, str]:
        headers = {"Host": self.settings.host_header, "User-Agent": USER_AGENT, "Accept": "text/html,*/*", "Accept-Language": "pl",
                   "Connection": "close"}
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in self.cookies.items())
        if body is not None:
            headers["Content-Type"] = content_type or "application/x-www-form-urlencoded"
        connection = http.client.HTTPConnection(self.settings.host, self.settings.ews_port, timeout=self.settings.timeout_s)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            raw = response.read(MAX_PAGE_BYTES + 1)
            self._store_cookies(response.headers.get_all("Set-Cookie") or [])
            location = response.headers.get("Location")
            status = response.status
        except (OSError, http.client.HTTPException) as error:
            raise PrinterUnavailable(f"Komputer biurowy albo drukarka nie odpowiada ({type(error).__name__}).") from None
        finally:
            connection.close()
        if len(raw) > MAX_PAGE_BYTES:
            raise PrinterUnavailable("Odpowiedź drukarki jest zbyt duża.")
        if status >= 500:
            raise PrinterUnavailable(f"Drukarka zwróciła błąd HTTP {status}.", status=status)
        return status, location, raw.decode("utf-8", errors="replace")

    def _store_cookies(self, values: list[str]) -> None:
        for header in values:
            name, _, value = header.split(";", 1)[0].strip().partition("=")
            if not name:
                continue
            expired = re.search(r"(?i)max-age=0\b|expires=[^;]*1970", header)
            if value and not expired:
                self.cookies[name] = value
            else:
                self.cookies.pop(name, None)


def fetch_public_page(settings: PrinterSettings, path: str = STATUS_PATH) -> str:
    """Strona EWS bez logowania (np. strona stanu); tylko odczyt."""
    status, _, html = _HttpSession(settings).request("GET", path)
    if status != 200:
        raise PrinterUnavailable(f"Drukarka zwróciła HTTP {status} dla strony {path}.", status=status)
    return html


class EwsClient:
    """Sesja administratora EWS jako menedżer kontekstu: `__enter__` czeka na blokadę i loguje, `__exit__` wylogowuje i ją zwalnia."""

    def __init__(self, settings: PrinterSettings, lock_timeout_s: float = LOCK_TIMEOUT_S) -> None:
        self.settings = settings
        self._lock_timeout_s = lock_timeout_s
        self._http = _HttpSession(settings)
        self._locked = False
        self.signed_in = False

    def __repr__(self) -> str:
        return f"EwsClient(host={self.settings.host!r}, signed_in={self.signed_in})"

    def __enter__(self) -> EwsClient:
        if not _session_lock.acquire(timeout=self._lock_timeout_s):
            raise PrinterBusy("Drukarka jest zajęta inną operacją administratora. Spróbuj za kilka minut.")
        self._locked = True
        try:
            self._login()
        except BaseException:
            self._release()
            raise
        return self

    def __exit__(self, *_: Any) -> None:
        try:
            if self.signed_in:
                self._logout()
        finally:
            self._release()

    def _release(self) -> None:
        self.signed_in = False
        self._http.cookies.clear()
        if self._locked:
            self._locked = False
            _session_lock.release()

    def _login(self) -> None:
        left = _auth_backoff_left()
        if left:
            raise PrinterAuthError(f"Poprzednie logowanie do drukarki nie powiodło się; kolejna próba będzie możliwa za {int(left) + 1} s.")
        try:
            password = read_secret(self.settings.admin_password_file)
        except PrinterSettingsError as error:
            raise PrinterAuthError(f"Brak hasła administratora drukarki: {error}") from None
        status, _, html = self._http.request("GET", SIGN_IN_PATH)
        token = csrf_token(html) if status == 200 else None
        if not token:
            raise PrinterAuthError(f"Strona logowania drukarki nie zawiera tokenu CSRF (HTTP {status}).", status=status)
        body = urlencode({"CSRFToken": token, "agentIdSelect": "hp_EmbeddedPin_v1", "PinDropDown": "AdminItem",
                          "PasswordTextBox": password, "signInOk": "Zarejestruj"}).encode()
        del password
        status, _, html = self._http.request("POST", SIGN_IN_PATH, body)
        del body
        if status != 200 or not SIGNED_IN_MARKER.search(html):
            _record_auth_result(False)
            dziennik.ostrzezenie(f"drukarka: logowanie administratora EWS nieudane (HTTP {status})")
            raise PrinterAuthError("Drukarka odrzuciła hasło administratora.", status=status)
        _record_auth_result(True)
        self.signed_in = True

    def _logout(self) -> None:
        try:
            self._http.request("GET", SIGN_OUT_PATH)
        except PrinterError as error:
            dziennik.ostrzezenie(f"drukarka: wylogowanie EWS nieudane ({error.message})")

    def _require_session(self) -> None:
        if not self.signed_in:
            raise PrinterAuthError("Operacja wymaga zalogowania do drukarki (użyj `with EwsClient(...)`).")

    def _get(self, path: str) -> str:
        self._require_session()
        status, final_path, html = self._http.request("GET", path)
        if final_path.startswith(SIGN_IN_PATH) and not path.startswith(SIGN_IN_PATH):
            self.signed_in = False
            raise PrinterAuthError("Sesja administratora drukarki wygasła.")
        if status != 200:
            raise PrinterFormError(f"Drukarka zwróciła HTTP {status} dla strony {path}.", status=status)
        return html

    def get_page(self, path: str) -> str:
        return self._get(path)

    def read_form(self, path: str, action: str | None = None) -> EwsForm:
        form = select_form(parse_forms(self._get(path)), action)
        if form is None:
            raise PrinterFormError(f"Na stronie {path} nie ma formularza" + (f" z akcją {action}." if action else "."))
        return form

    def post_form(self, action: str, pairs: list[tuple[str, str]], enctype: str = "application/x-www-form-urlencoded") -> EwsResult:
        """Wysłanie gotowych par (krok kreatora, strona Jetdirect); bez ponownego odczytu, który zerwałby stan kreatora."""
        self._require_session()
        if "multipart" in enctype:
            body, content_type = _encode_multipart(pairs)
        else:
            body, content_type = urlencode(pairs).encode(), "application/x-www-form-urlencoded"
        status, final_path, html = self._http.request("POST", action.replace("&#47;", "/"), body, content_type)
        if final_path.startswith(SIGN_IN_PATH):
            self.signed_in = False
            raise PrinterAuthError("Sesja administratora drukarki wygasła przed zapisem.")
        if status == 400:
            raise PrinterFormError("Drukarka odrzuciła niekompletny formularz (HTTP 400).", status=400)
        if status == 409:
            raise PrinterFormError("Drukarka odrzuciła zmianę z powodu zależnych ustawień (HTTP 409).", status=409)
        if status >= 400:
            raise PrinterFormError(f"Drukarka odrzuciła zapis (HTTP {status}).", status=status)
        ok, message = response_message(html)
        return EwsResult(ok=ok, status=status, message=message, html=html)

    def submit_form(self, path: str, changes: dict[str, str | None], *, remove: list[str] | tuple[str, ...] = (), button: str = "FormButtonSubmit",
                    button_value: str = "Zastosuj", action: str | None = None, extra: dict[str, str] | None = None,
                    verify: bool = True) -> EwsResult:
        """Zapis formularza: aktualne wartości strony, zmienione tylko `changes` (None = usuń klucz), przycisk w ciele, potem ponowny
        odczyt i porównanie zmienionych pól. `extra` (hasła, klucze) zastępuje pola formularza o tej samej nazwie i idzie w ciele,
        ale nie jest porównywany ani zapisywany w dzienniku."""
        form = self.read_form(path, action)
        extra = extra or {}
        dropped = set(remove) | set(extra) | {name for name, value in changes.items() if value is None}
        pairs: list[tuple[str, str]] = []
        written: set[str] = set()
        for name, value in form.pairs():
            if name in dropped or name in written:
                continue
            if name in changes:
                pairs.append((name, changes[name] or ""))
                written.add(name)
            else:
                pairs.append((name, value))
        pairs += [(name, value) for name, value in changes.items() if value is not None and name not in written]
        pairs += list(extra.items())
        if button and all(name != button for name, _ in pairs):
            pairs.append((button, button_value))
        result = self.post_form(form.action or path, pairs, form.enctype)
        if not verify or not changes:
            return result
        after = self.read_form(path, action)
        for name, wanted in changes.items():
            current = after.fields.get(name)
            result.verified[name] = current
            if current != wanted:
                result.mismatched.append(name)
        if result.mismatched:
            result.ok = False
            result.message = (result.message + " " if result.message else "") + f"Po zapisie inne wartości pól: {', '.join(result.mismatched)}."
        elif not result.ok:
            result.ok = True
            result.message = result.message or "Zapis potwierdzony ponownym odczytem strony."
        return result

    def change_admin_password(self, new_password: str) -> None:
        """Zmiana hasła administratora na stronie zabezpieczeń; stare hasło z pliku. Zapis nowego pliku hasła robi wywołujący."""
        if len(new_password) < MIN_PASSWORD_LENGTH:
            raise PrinterFormError(f"Nowe hasło administratora musi mieć co najmniej {MIN_PASSWORD_LENGTH} znaków.")
        forms = parse_forms(self._get(PASSWORD_PATH))
        form = next((f for f in forms if "newPassword" in f.secret_fields), None)
        if form is None:
            raise PrinterFormError(f"Na stronie {PASSWORD_PATH} nie ma formularza zmiany hasła.")
        try:
            old_password = read_secret(self.settings.admin_password_file)
        except PrinterSettingsError as error:
            raise PrinterAuthError(f"Brak hasła administratora drukarki: {error}") from None
        pairs = form.pairs() + [("oldPassword", old_password), ("newPassword", new_password), ("verifyPassword", new_password)]
        del old_password
        if all(name != "FormButtonSubmit" for name, _ in pairs):
            pairs.append(("FormButtonSubmit", form.button_values.get("FormButtonSubmit") or "Zastosuj"))
        result = self.post_form(form.action or PASSWORD_PATH, pairs, form.enctype)
        del pairs
        if not result.ok:
            raise PrinterFormError("Drukarka odrzuciła zmianę hasła administratora" + (f": {result.message}" if result.message else "."))
        dziennik.info("drukarka: hasło administratora EWS zmienione")


def login_check(settings: PrinterSettings) -> bool:
    """Czy hasło z pliku pozwala się zalogować; niedostępność drukarki zgłasza `PrinterUnavailable`, a nie False. Po wpisaniu
    nowego hasła wywołujący zdejmuje przerwę po nieudanym logowaniu (`reset_auth_backoff`)."""
    try:
        with EwsClient(settings):
            return True
    except PrinterAuthError:
        return False
