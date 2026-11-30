# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Mock skanera eSCL drukarki HP dla testów skanowania: serwer HTTP na localhost z `ScannerCapabilities` z odczytu prawdziwej drukarki
(21.10.2026, numer seryjny i UUID zamienione na wartości próbne), `ScannerStatus`, `POST /eSCL/ScanJobs` z nagłówkiem `Location`
(adres drukarki z sieci biurowej, jak w prawdziwej odpowiedzi), `NextDocument` z kolejnymi stronami i 404 po ostatniej oraz `DELETE` zadania.

Jak mocki EWS i IPP z `mock_printer.py` serwer wymaga nagłówka `Host: 192.168.137.102` i zapisuje odebrane żądania w `EsclState.requests`.
"""

from __future__ import annotations

import contextlib
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .mock_printer import PRINTER_HOST, MockServer

CAPABILITIES_FILE = Path(__file__).resolve().parent / "data" / "escl-scanner-capabilities.xml"
JOB_ID = "6f3a1c52-0b7e-4d0e-9a55-3c1f8d2e7b10"
SCANNER_STATUS = ('<?xml version="1.0" encoding="UTF-8"?><scan:ScannerStatus xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm" '
                  'xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03"><pwg:Version>2.9</pwg:Version><pwg:State>{state}</pwg:State>'
                  '<scan:AdfState>ScannerAdfLoaded</scan:AdfState><scan:Jobs>{jobs}</scan:Jobs></scan:ScannerStatus>')
JOB_INFO = ('<scan:JobInfo><pwg:JobUri>/eSCL/ScanJobs/{job}</pwg:JobUri><pwg:JobUuid>{job}</pwg:JobUuid><scan:Age>{age}</scan:Age>'
            '<pwg:ImagesCompleted>{done}</pwg:ImagesCompleted><pwg:ImagesToTransfer>{left}</pwg:ImagesToTransfer>'
            '<pwg:JobState>{state}</pwg:JobState><pwg:JobStateReasons><pwg:JobStateReason>{reason}</pwg:JobStateReason></pwg:JobStateReasons></scan:JobInfo>')


def pdf_page(number: int) -> bytes:
    return f"%PDF-1.4\n% strona {number}\n%%EOF\n".encode()


def jpeg_page(number: int) -> bytes:
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + f"strona {number}".encode() + b"\xff\xd9"


@dataclass
class EsclState:
    capabilities: bytes = field(default_factory=CAPABILITIES_FILE.read_bytes)
    capabilities_status: int = 200
    scanner_state: str = "Idle"
    create_status: int = 201
    location: str | None = None
    documents: list[bytes] = field(default_factory=lambda: [pdf_page(1), pdf_page(2)])
    not_ready_replies: int = 0
    job_state: str = "Completed"
    job_reason: str = "JobCompletedSuccessfully"
    fail_after: int | None = None
    post_delay_s: float = 0.0
    post_creates_job: bool = True
    job_age_s: int = 3
    requests: list[tuple[str, str, str, bytes]] = field(default_factory=list)
    served: int = 0
    canceled: bool = False
    created: bool = False

    def job_xml(self) -> str:
        if not self.created:
            return ""
        return JOB_INFO.format(job=JOB_ID, age=self.job_age_s, done=self.served, left=max(0, len(self.documents) - self.served), state=self.job_state, reason=self.job_reason)


class _EsclHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *_: Any) -> None:
        return

    @property
    def state(self) -> EsclState:
        return self.server.state  # type: ignore[attr-defined]

    def _reply(self, status: int, body: bytes = b"", content_type: str = "text/xml", headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _record(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self.state.requests.append((self.command, urlsplit(self.path).path, self.headers.get("Host") or "", body))
        return body

    def _host_ok(self) -> bool:
        if self.headers.get("Host") != PRINTER_HOST:
            self._reply(400, b"Bad Request (Host)", "text/plain")
            return False
        return True

    def do_GET(self) -> None:
        self._record()
        if not self._host_ok():
            return
        state, path = self.state, urlsplit(self.path).path
        if path == "/eSCL/ScannerCapabilities":
            self._reply(state.capabilities_status, state.capabilities if state.capabilities_status == 200 else b"")
        elif path == "/eSCL/ScannerStatus":
            self._reply(200, SCANNER_STATUS.format(state=state.scanner_state, jobs=state.job_xml()).encode())
        elif path == f"/eSCL/ScanJobs/{JOB_ID}/NextDocument" and state.created:
            self._next_document()
        else:
            self._reply(404, b"Not found", "text/plain")

    def _next_document(self) -> None:
        state = self.state
        if state.not_ready_replies > 0:
            state.not_ready_replies -= 1
            self._reply(503, b"", "text/plain", {"Retry-After": "1"})
        elif state.fail_after is not None and state.served >= state.fail_after:
            self._reply(500, b"", "text/plain")
        elif state.served < len(state.documents):
            document = state.documents[state.served]
            state.served += 1
            self._reply(200, document, "application/pdf" if document.startswith(b"%PDF") else "image/jpeg")
        else:
            self._reply(404, b"", "text/plain")

    def do_POST(self) -> None:
        body = self._record()
        if not self._host_ok():
            return
        state = self.state
        if urlsplit(self.path).path != "/eSCL/ScanJobs" or b"ScanSettings" not in body:
            self._reply(400, b"Bad Request", "text/plain")
        elif state.create_status != 201:
            self._reply(state.create_status, b"", "text/plain")
        else:
            # Prawdziwa drukarka odpowiada 201 dopiero po zeskanowaniu strony z szyby: zadanie widać w ScannerStatus przed odpowiedzią.
            if state.post_creates_job:
                state.created, state.served, state.canceled = True, 0, False
            time.sleep(state.post_delay_s)
            with contextlib.suppress(OSError):
                self._reply(201, b"", "text/plain", {"Location": state.location or f"http://{PRINTER_HOST}/eSCL/ScanJobs/{JOB_ID}"})

    def do_DELETE(self) -> None:
        self._record()
        if not self._host_ok():
            return
        if urlsplit(self.path).path == f"/eSCL/ScanJobs/{JOB_ID}":
            self.state.canceled = True
            self._reply(200, b"", "text/plain")
        else:
            self._reply(404, b"", "text/plain")


def start_escl(state: EsclState | None = None) -> MockServer:
    return MockServer(_EsclHandler, state or EsclState())
