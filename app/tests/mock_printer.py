# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Mocki drukarki HP dla testów modułu „Drukarka”: serwer EWS (logowanie, formularze, zmiana hasła) i serwer IPP na localhost.

Oba serwery wymagają nagłówka `Host: 192.168.137.102` (prawdziwa drukarka bez niego zwraca 400) i zapisują otrzymane żądania,
żeby test sprawdził treść wysłaną przez klienta. Atrybuty IPP w `SAMPLE_PRINTER_ATTRIBUTES` pochodzą z odczytu prawdziwej
drukarki z 21.10.2026 (bez numerów seryjnych).
"""

from __future__ import annotations

import secrets
import struct
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from danaco_diagnostic import printer_ipp
from danaco_diagnostic.printer_ipp import IppValue
from danaco_diagnostic.printer_settings import PrinterSettings

PRINTER_HOST = "192.168.137.102"
ADMIN_PASSWORD = "Haslo-Probne-Drukarki-1"
CSRF = "TokenCsrfProbny123"
SUCCESS_PAGE = "<html><body><div class='message'>Operacja została wykonana pomyślnie.</div><script>var isSignedIn = 'True';</script></body></html>"


def printer_settings_for(directory: Path, ews_port: int = 9, ipp_port: int = 9, **overrides: Any) -> PrinterSettings:
    password_file = directory / "admin.password"
    if not password_file.exists():
        password_file.write_text(ADMIN_PASSWORD + "\n", encoding="utf-8")
    values: dict[str, Any] = {"host": "127.0.0.1", "ews_port": ews_port, "ipp_port": ipp_port, "host_header": PRINTER_HOST, "timeout_s": 2.0,
                              "admin_password_file": password_file, "data_dir": directory / "data"}
    values.update(overrides)
    return PrinterSettings(**values)


def _sign_in_page(signed_in: bool, message: str = "") -> str:
    return (f"<html><body><form action='/hp/device/SignIn/Index' method='post'>"
            f"<input type='hidden' id='CSRFToken' name='CSRFToken' value='{CSRF}' />"
            "<select name='agentIdSelect'><option value='hp_EmbeddedPin_v1'>PIN</option></select>"
            "<input type='password' name='PasswordTextBox' /><input type='submit' name='signInOk' value='Zarejestruj' /></form>"
            f"<p>{message}</p><script>var isSignedIn = '{'True' if signed_in else 'False'}';</script></body></html>")


def form_page(state: dict[str, Any]) -> str:
    """Strona formularza w stylu FutureSmart z pułapkami: `CountChecked()`, `CHECKED` wielkimi literami, pola haseł i PIN."""
    checked = "checked='checked'" if state["Enabled"] else ""
    return f"""<html><body>
<form action="/hp/device/SearchResult/Save" method="post"><input type="text" name="SearchText" value=""/></form>
<form novalidate action="&#47;hp&#47;device&#47;Test&#47;Save" method="post" enctype="application/x-www-form-urlencoded">
<input type="hidden" id="CSRFToken" name="CSRFToken" value="{CSRF}" />
<label for="Host">Serwer SMTP:</label><input type="text" id="Host" name="Host" value="{state['Host']}"/>
<input type="checkbox" id="Enabled" name="Enabled" {checked} onClick="CountChecked()"/>
<input type="checkbox" id="Notify" name="Notify" value="yes" onClick="CountChecked()"/>
<INPUT name="Legacy" type="checkbox" id="Legacy" CHECKED>
<input type="radio" name="Mode" value="A" id="ModeA" {"checked" if state["Mode"] == "A" else ""}/><label for="ModeA">Tryb A</label>
<input type="radio" name="Mode" value="B" id="ModeB" {"checked" if state["Mode"] == "B" else ""}/><label for="ModeB">Tryb B</label>
<select name="Size" id="Size"><option value="a4" {"selected" if state["Size"] == "a4" else ""}>A4</option>
<option value="a3" {"selected" if state["Size"] == "a3" else ""}>A3</option></select>
<select name="Tray"><option value="tray-2">Podajnik 2</option><option value="tray-3">Podajnik 3</option></select>
<textarea name="Signature" id="Signature">{state['Signature']}</textarea>
<input type="password" name="SmtpPassword" value="********"/>
<input type="text" id="EncryptionKey" name="EncryptionKey" maxlength="32"/>
<input type="text" name="ServicePin" value="1234"/>
<input type="text" name="AccessPin" value="9876"/>
<input type="submit" id="FormButtonSubmit" name="FormButtonSubmit" value="Zastosuj"/>
<input type="submit" id="FormButtonCancel" name="FormButtonCancel" value="Anuluj"/>
</form></body></html>"""


PASSWORD_PAGE = f"""<html><body><form action="/hp/device/SearchResult/Save" method="post"></form>
<form action="&#47;hp&#47;device&#47;GeneralSecurity&#47;Save" method="post">
<input type="hidden" name="CSRFToken" value="{CSRF}" />
<input type="password" name="oldPassword" value=""/><input type="password" name="newPassword" value=""/>
<input type="password" name="verifyPassword" value=""/>
<input type="submit" id="FormButtonSubmit" name="FormButtonSubmit" value="Zastosuj"/></form></body></html>"""

CONFLICT_PAGE = f"""<html><body><form action="/hp/device/Conflict/Save" method="post">
<input type="hidden" name="CSRFToken" value="{CSRF}" /><input type="checkbox" name="UseAutoSend" checked/></form></body></html>"""


@dataclass
class EwsState:
    password: str = ADMIN_PASSWORD
    sessions: set[str] = field(default_factory=set)
    signed_in: set[str] = field(default_factory=set)
    login_posts: int = 0
    logouts: int = 0
    posts: list[tuple[str, list[tuple[str, str]]]] = field(default_factory=list)
    hosts: list[str] = field(default_factory=list)
    form: dict[str, Any] = field(default_factory=lambda: {"Host": "mail.danaco-group.pl", "Enabled": True, "Mode": "A", "Size": "a3",
                                                           "Signature": "Linia 1\nLinia 2 &lt;b&gt;"})
    hold: threading.Event | None = None


class _EwsHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *_: Any) -> None:
        return

    @property
    def state(self) -> EwsState:
        return self.server.state  # type: ignore[attr-defined]

    def _session(self) -> str | None:
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "sessionId" and value in self.state.sessions:
                return value
        return None

    def _reply(self, status: int, html: str = "", headers: dict[str, str] | None = None) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _host_ok(self) -> bool:
        self.state.hosts.append(self.headers.get("Host") or "")
        if self.headers.get("Host") != PRINTER_HOST:
            self._reply(400, "Bad Request (Host)")
            return False
        return True

    def do_GET(self) -> None:
        if not self._host_ok():
            return
        path = urlsplit(self.path).path
        session = self._session()
        if path == "/hp/device/SignIn/Index":
            headers = {}
            if session is None:
                session = secrets.token_hex(8)
                self.state.sessions.add(session)
                headers["Set-Cookie"] = f"sessionId={session}; path=/; HttpOnly"
            self._reply(200, _sign_in_page(session in self.state.signed_in), headers)
        elif path == "/hp/device/SignIn/Leave":
            self.state.logouts += 1
            self.state.signed_in.discard(session or "")
            self._reply(302, "", {"Location": "/hp/device/SignIn/Index"})
        elif path == "/hp/device/DeviceStatus/Index":
            self._reply(200, f"<html><body><h1>Stan urządzenia</h1><script>var isSignedIn = '{'True' if session in self.state.signed_in else 'False'}';"
                             "</script></body></html>")
        elif session not in self.state.signed_in:
            self._reply(302, "", {"Location": "/hp/device/SignIn/Index?ReturnUrl=" + path})
        elif path == "/hp/device/Test/Index":
            if self.state.hold is not None:
                self.state.hold.wait(5)
            self._reply(200, form_page(self.state.form))
        elif path == "/hp/device/GeneralSecurity/Index":
            self._reply(200, PASSWORD_PAGE)
        elif path == "/hp/device/Conflict/Index":
            self._reply(200, CONFLICT_PAGE)
        else:
            self._reply(404, "Not found")

    def do_POST(self) -> None:
        if not self._host_ok():
            return
        path = urlsplit(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        pairs = parse_qsl(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
        values = dict(pairs)
        session = self._session()
        if path == "/hp/device/SignIn/Index":
            self.state.login_posts += 1
            if session and values.get("CSRFToken") == CSRF and values.get("PasswordTextBox") == self.state.password:
                self.state.signed_in.add(session)
                self._reply(302, "", {"Location": "/hp/device/DeviceStatus/Index"})
            else:
                self._reply(200, _sign_in_page(False, "Nieprawidłowe hasło."))
            return
        if session not in self.state.signed_in:
            self._reply(302, "", {"Location": "/hp/device/SignIn/Index"})
            return
        self.state.posts.append((path, pairs))
        if path == "/hp/device/Conflict/Save":
            self._reply(409, "<html><body>Konflikt</body></html>")
        elif path == "/hp/device/Test/Save":
            if "Signature" not in values or values.get("CSRFToken") != CSRF:
                self._reply(400, "<html><body>Bad Request</body></html>")
                return
            self.state.form.update(Host=values.get("Host", ""), Enabled="Enabled" in values, Mode=values.get("Mode", ""), Size=values.get("Size", ""),
                                   Signature=values["Signature"])
            self._reply(200, SUCCESS_PAGE)
        elif path == "/hp/device/GeneralSecurity/Save":
            if values.get("oldPassword") == self.state.password and values.get("newPassword") == values.get("verifyPassword"):
                self.state.password = values["newPassword"]
                self._reply(200, SUCCESS_PAGE)
            else:
                self._reply(200, "<html><body><div class='error'>Nieprawidłowe stare hasło.</div></body></html>")
        else:
            self._reply(404, "Not found")


class MockServer:
    """Serwer HTTP mocka w osobnym wątku na losowym porcie localhost."""

    def __init__(self, handler: type[BaseHTTPRequestHandler], state: Any) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.server.daemon_threads = True
        self.server.state = state  # type: ignore[attr-defined]
        self.state = state
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def start_ews(state: EwsState | None = None) -> MockServer:
    return MockServer(_EwsHandler, state or EwsState())


SAMPLE_PRINTER_ATTRIBUTES: list[tuple[str, Any]] = [
    ("printer-state", IppValue(printer_ipp.TAG_ENUM, 3)),
    ("printer-state-reasons", ["none"]),
    ("printer-state-message", IppValue(printer_ipp.TAG_TEXT, "")),
    ("printer-name", IppValue(printer_ipp.TAG_NAME, "HPE87660")),
    ("printer-make-and-model", IppValue(printer_ipp.TAG_TEXT, "HP Color LaserJet Flow E87660")),
    ("printer-up-time", 188933),
    ("marker-names", [IppValue(printer_ipp.TAG_NAME, n) for n in (
        "Yellow Cartridge", "Magenta Cartridge", "Cyan Cartridge", "Black Cartridge", "Yellow Drum", "Magenta Drum", "Cyan Drum", "Black Drum",
        "Yellow Developer Unit", "Magenta Developer Unit", "Cyan Developer Unit", "Black Developer Unit", "Transfer Belt", "Transfer Cleaning Unit",
        "Fuser Kit", "Transfer Rollers")]),
    ("marker-types", ["toner-cartridge"] * 4 + ["opc"] * 4 + ["developer"] * 4 + ["transfer-unit", "transfer-unit", "fuser", "transfer-unit"]),
    ("marker-levels", [83, 44, 52, 54, 22, 48, 23, 5, 85, 85, 85, 4, 66, 33, 62, 100]),
    ("marker-low-levels", [5, 5, 5, 5] + [0] * 12),
    ("marker-high-levels", [100] * 16),
    ("marker-colors", [IppValue(printer_ipp.TAG_NAME, c) for c in ("#FFFF00", "#FF00FF", "#00FFFF", "#000000") * 2 + ("none",) * 8]),
    ("media-ready", ["iso_a4_210x297mm", "iso_a4_210x297mm", "iso_a4_210x297mm", "custom_tray-2_229x324mm", "iso_c5_162x229mm"]),
    ("media-col-ready", [
        {"media-size": {"x-dimension": 21000, "y-dimension": 29700}, "media-source": "tray-5", "media-type": "stationery"},
        {"media-size": {"x-dimension": 21000, "y-dimension": 29700}, "media-source": "tray-4", "media-type": "stationery"},
        {"media-size": {"x-dimension": 21000, "y-dimension": 29700}, "media-source": "tray-3", "media-type": "stationery"},
        {"media-size": {"x-dimension": 22900, "y-dimension": 32400}, "media-source": "tray-2", "media-type": "envelope"},
        {"media-size": {"x-dimension": 16200, "y-dimension": 22900}, "media-source": "tray-1", "media-type": "envelope"},
    ]),
    ("printer-input-tray", [IppValue(printer_ipp.TAG_OCTET_STRING, entry) for entry in (
        "type=other;mediafeed=82677;mediaxfeed=116929;maxcapacity=520;level=100;status=0;name=auto;",
        "type=sheetFeedAutoNonRemovableTray;mediafeed=82677;mediaxfeed=116929;maxcapacity=520;level=100;status=0;name=Tray 5;",
        "type=sheetFeedAutoNonRemovableTray;mediafeed=82677;mediaxfeed=116929;maxcapacity=520;level=20;status=0;name=Tray 4;",
        "type=sheetFeedAutoNonRemovableTray;mediafeed=116929;mediaxfeed=82677;maxcapacity=520;level=5;status=0;name=Tray 3;",
        "type=sheetFeedAutoNonRemovableTray;mediafeed=127559;mediaxfeed=90157;maxcapacity=520;level=20;status=0;name=Tray 2;",
        "type=sheetFeedAutoNonRemovableTray;mediafeed=90157;mediaxfeed=63779;maxcapacity=100;level=-2;status=0;name=Tray 1;")]),
]


def encode_ipp_response(status_code: int, request_id: int, groups: list[tuple[int, list[tuple[str, Any]]]]) -> bytes:
    """Odpowiedź IPP zbudowana tym samym kodowaniem atrybutów co klient (charset i język w grupie operacji)."""
    out = bytearray(struct.pack(">bbHI", 2, 0, status_code, request_id))
    out.append(printer_ipp.TAG_OPERATION)
    out += printer_ipp.encode_attribute("attributes-charset", IppValue(printer_ipp.TAG_CHARSET, "utf-8"))
    out += printer_ipp.encode_attribute("attributes-natural-language", IppValue(printer_ipp.TAG_LANGUAGE, "en"))
    for tag, attributes in groups:
        if tag != printer_ipp.TAG_OPERATION:
            out.append(tag)
        for name, value in attributes:
            out += printer_ipp.encode_attribute(name, value)
    out.append(printer_ipp.TAG_END)
    return bytes(out)


@dataclass
class IppState:
    printer_attributes: list[tuple[str, Any]] = field(default_factory=lambda: list(SAMPLE_PRINTER_ATTRIBUTES))
    validate_status: int = 0x0000
    print_status: int = 0x0000
    http_status: int = 200
    raw_reply: bytes | None = None
    requests: list[tuple[printer_ipp.IppResponse, bytes, dict[str, str]]] = field(default_factory=list)
    job_state: int = 9


class _IppHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *_: Any) -> None:
        return

    def do_POST(self) -> None:
        state: IppState = self.server.state  # type: ignore[attr-defined]
        data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.headers.get("Host") != PRINTER_HOST or self.path != "/ipp/print" or self.headers.get("Content-Type") != "application/ipp":
            self._reply(400, b"Bad Request")
            return
        request, document = printer_ipp.decode_message(data)
        state.requests.append((request, document, dict(self.headers)))
        if state.http_status != 200 or state.raw_reply is not None:
            self._reply(state.http_status, state.raw_reply or b"")
            return
        operation, request_id = request.status_code, request.request_id
        if operation == printer_ipp.OP_GET_PRINTER_ATTRIBUTES:
            reply = encode_ipp_response(0, request_id, [(printer_ipp.TAG_PRINTER, state.printer_attributes)])
        elif operation == printer_ipp.OP_VALIDATE_JOB:
            unsupported = [(printer_ipp.TAG_UNSUPPORTED_GROUP, [("finishings", IppValue(printer_ipp.TAG_ENUM, 99))])] if state.validate_status else []
            reply = encode_ipp_response(state.validate_status, request_id,
                                        [(printer_ipp.TAG_OPERATION, [("status-message", IppValue(printer_ipp.TAG_TEXT, "Unsupported finishings"))])]
                                        + unsupported if state.validate_status else [])
        elif operation == printer_ipp.OP_PRINT_JOB:
            groups = [(printer_ipp.TAG_JOB, [("job-id", 42), ("job-state", IppValue(printer_ipp.TAG_ENUM, 3))])] if state.print_status < 0x100 else []
            reply = encode_ipp_response(state.print_status, request_id, groups)
        elif operation == printer_ipp.OP_GET_JOB_ATTRIBUTES:
            reply = encode_ipp_response(0, request_id, [(printer_ipp.TAG_JOB, [
                ("job-id", 42), ("job-state", IppValue(printer_ipp.TAG_ENUM, state.job_state)), ("job-state-reasons", ["job-completed-successfully"]),
                ("job-impressions-completed", 2), ("job-name", IppValue(printer_ipp.TAG_NAME, "Test"))])])
        else:
            reply = encode_ipp_response(0x0501, request_id, [])
        self._reply(200, reply, "application/ipp")

    def _reply(self, status: int, body: bytes, content_type: str = "text/plain") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def start_ipp(state: IppState | None = None) -> MockServer:
    return MockServer(_IppHandler, state or IppState())
