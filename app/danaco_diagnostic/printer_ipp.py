# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Klient IPP drukarki (RFC 8010 kodowanie, RFC 8011 operacje): Get-Printer-Attributes, Validate-Job, Print-Job, Get-Job-Attributes.

IPP idzie po HTTP (`POST /ipp/print`, `Content-Type: application/ipp`) przez tunel do komputera biurowego, z nagłówkiem `Host`
adresu drukarki (bez niego drukarka zwraca 400). Typy wartości atrybutów zlecenia wynikają z nazwy atrybutu (tabele niżej)
albo z typu Pythona; wartość `IppValue` ustala znacznik jawnie.
"""

from __future__ import annotations

import http.client
import itertools
import struct
import threading
from dataclasses import dataclass, field
from typing import Any

from .printer_ews import PrinterError, PrinterFormError, PrinterUnavailable
from .printer_settings import PrinterSettings

IPP_VERSION = (2, 0)
OP_PRINT_JOB = 0x0002
OP_VALIDATE_JOB = 0x0004
OP_GET_JOB_ATTRIBUTES = 0x0009
OP_GET_PRINTER_ATTRIBUTES = 0x000B

TAG_OPERATION = 0x01
TAG_JOB = 0x02
TAG_END = 0x03
TAG_PRINTER = 0x04
TAG_UNSUPPORTED_GROUP = 0x05
GROUP_NAMES = {TAG_OPERATION: "operation", TAG_JOB: "job", TAG_PRINTER: "printer", TAG_UNSUPPORTED_GROUP: "unsupported"}

TAG_UNSUPPORTED = 0x10
TAG_UNKNOWN = 0x12
TAG_NO_VALUE = 0x13
TAG_INTEGER = 0x21
TAG_BOOLEAN = 0x22
TAG_ENUM = 0x23
TAG_OCTET_STRING = 0x30
TAG_DATE_TIME = 0x31
TAG_RESOLUTION = 0x32
TAG_RANGE = 0x33
TAG_BEGIN_COLLECTION = 0x34
TAG_TEXT_WITH_LANGUAGE = 0x35
TAG_NAME_WITH_LANGUAGE = 0x36
TAG_END_COLLECTION = 0x37
TAG_TEXT = 0x41
TAG_NAME = 0x42
TAG_KEYWORD = 0x44
TAG_URI = 0x45
TAG_URI_SCHEME = 0x46
TAG_CHARSET = 0x47
TAG_LANGUAGE = 0x48
TAG_MIME_TYPE = 0x49
TAG_MEMBER_NAME = 0x4A
TAG_EXTENSION = 0x7F
STRING_TAGS = {TAG_TEXT, TAG_NAME, TAG_KEYWORD, TAG_URI, TAG_URI_SCHEME, TAG_CHARSET, TAG_LANGUAGE, TAG_MIME_TYPE, TAG_MEMBER_NAME}
OUT_OF_BAND_TAGS = {TAG_UNSUPPORTED, TAG_UNKNOWN, TAG_NO_VALUE}

JOB_STATES = {3: "pending", 4: "pending-held", 5: "processing", 6: "processing-stopped", 7: "canceled", 8: "aborted", 9: "completed"}
PRINTER_STATES = {3: "idle", 4: "processing", 5: "stopped"}
OPERATION_ATTRIBUTES = {"document-format", "document-name", "job-name", "requesting-user-name", "ipp-attribute-fidelity", "job-id",
                        "compression", "job-k-octets", "job-impressions", "job-media-sheets"}
ENUM_ATTRIBUTES = {"finishings", "orientation-requested", "print-quality", "job-state", "printer-state", "operations-supported"}
NAME_ATTRIBUTES = {"job-name", "requesting-user-name", "document-name"}
TEXT_ATTRIBUTES = {"job-message-to-operator"}
MIME_ATTRIBUTES = {"document-format"}
DOCUMENT_SIGNATURES = ((b"%PDF-", "application/pdf"), (b"\xff\xd8\xff", "image/jpeg"), (b"II*\x00", "image/tiff"), (b"MM\x00*", "image/tiff"))
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
USER_NAME = "danaco-diagnostic"

_request_ids = itertools.count(1)
_request_ids_lock = threading.Lock()


class IppError(PrinterFormError):
    """Drukarka odpowiedziała statusem IPP innym niż powodzenie (błąd żądania, atrybuty nieobsługiwane)."""

    def __init__(self, message: str, ipp_status: int, unsupported: dict[str, list[Any]] | None = None) -> None:
        super().__init__(message)
        self.ipp_status = ipp_status
        self.unsupported = unsupported or {}


@dataclass(frozen=True)
class IppValue:
    """Wartość z jawnym znacznikiem typu (np. `IppValue(TAG_ENUM, 4)`)."""

    tag: int
    value: Any


@dataclass
class IppResponse:
    version: tuple[int, int]
    status_code: int
    request_id: int
    groups: list[tuple[str, dict[str, list[Any]]]] = field(default_factory=list)

    @property
    def successful(self) -> bool:
        return self.status_code < 0x0100

    def group(self, name: str) -> dict[str, list[Any]]:
        """Atrybuty pierwszej grupy o danej nazwie (`operation`, `printer`, `job`, `unsupported`); brak grupy = pusty słownik."""
        return next((attributes for group_name, attributes in self.groups if group_name == name), {})

    @property
    def status_message(self) -> str:
        values = self.group("operation").get("status-message") or [""]
        return str(values[0] or "")


def status_name(code: int) -> str:
    names = {0x0000: "successful-ok", 0x0001: "successful-ok-ignored-or-substituted-attributes", 0x0002: "successful-ok-conflicting-attributes",
             0x0400: "client-error-bad-request", 0x0401: "client-error-forbidden", 0x0403: "client-error-not-authorized",
             0x0406: "client-error-not-found", 0x040A: "client-error-document-format-not-supported",
             0x040B: "client-error-attributes-or-values-not-supported", 0x040D: "client-error-conflicting-attributes",
             0x0500: "server-error-internal-error", 0x0501: "server-error-operation-not-supported", 0x0506: "server-error-not-accepting-jobs",
             0x0507: "server-error-busy", 0x0508: "server-error-job-canceled"}
    return names.get(code, f"0x{code:04x}")


def _encode_value(tag: int, value: Any) -> bytes:
    if tag in OUT_OF_BAND_TAGS:
        return b""
    if isinstance(value, bytes):
        return value
    if tag in (TAG_TEXT_WITH_LANGUAGE, TAG_NAME_WITH_LANGUAGE):
        language, text = (part.encode("utf-8") for part in value)
        return struct.pack(">H", len(language)) + language + struct.pack(">H", len(text)) + text
    if tag in (TAG_INTEGER, TAG_ENUM):
        return struct.pack(">i", int(value))
    if tag == TAG_BOOLEAN:
        return b"\x01" if value else b"\x00"
    if tag == TAG_RANGE:
        low, high = value
        return struct.pack(">ii", int(low), int(high))
    if tag == TAG_RESOLUTION:
        x, y, units = value
        return struct.pack(">iib", int(x), int(y), int(units))
    if tag == TAG_OCTET_STRING:
        return value if isinstance(value, bytes) else str(value).encode("utf-8")
    if tag in STRING_TAGS:
        return str(value).encode("utf-8")
    raise ValueError(f"Nieobsługiwany znacznik IPP 0x{tag:02x} przy kodowaniu.")


def _infer(name: str, value: Any) -> tuple[int, Any]:
    if isinstance(value, IppValue):
        return value.tag, value.value
    if isinstance(value, bool):
        return TAG_BOOLEAN, value
    if isinstance(value, int):
        return (TAG_ENUM if name in ENUM_ATTRIBUTES else TAG_INTEGER), value
    if isinstance(value, dict):
        return TAG_BEGIN_COLLECTION, value
    if isinstance(value, tuple) and len(value) == 2 and all(isinstance(v, int) for v in value):
        return TAG_RANGE, value
    if isinstance(value, str):
        if name in NAME_ATTRIBUTES:
            return TAG_NAME, value
        if name in TEXT_ATTRIBUTES:
            return TAG_TEXT, value
        if name in MIME_ATTRIBUTES:
            return TAG_MIME_TYPE, value
        if name.endswith("-uri"):
            return TAG_URI, value
        return TAG_KEYWORD, value
    raise ValueError(f"Nie da się zakodować wartości atrybutu IPP {name} typu {type(value).__name__}.")


def encode_attribute(name: str, value: Any, member: bool = False) -> bytes:
    """Atrybut (albo członek kolekcji, gdy `member`) z jedną lub wieloma wartościami; kolekcje zagnieżdżone według RFC 8010 3.1.6."""
    values = value if isinstance(value, list) else [value]
    if not values:
        raise ValueError(f"Atrybut IPP {name} nie ma wartości.")
    out = bytearray()
    if member:
        out += bytes([TAG_MEMBER_NAME]) + struct.pack(">H", 0) + struct.pack(">H", len(name.encode())) + name.encode()
    for index, item in enumerate(values):
        tag, raw = _infer(name, item)
        attribute_name = b"" if member or index else name.encode("utf-8")
        if tag == TAG_BEGIN_COLLECTION:
            out += bytes([TAG_BEGIN_COLLECTION]) + struct.pack(">H", len(attribute_name)) + attribute_name + struct.pack(">H", 0)
            for member_name, member_value in raw.items():
                out += encode_attribute(member_name, member_value, member=True)
            out += bytes([TAG_END_COLLECTION]) + struct.pack(">HH", 0, 0)
            continue
        encoded = _encode_value(tag, raw)
        out += bytes([tag]) + struct.pack(">H", len(attribute_name)) + attribute_name + struct.pack(">H", len(encoded)) + encoded
    return bytes(out)


def encode_request(operation: int, request_id: int, operation_attributes: list[tuple[str, Any]],
                   job_attributes: list[tuple[str, Any]] | None = None, document: bytes = b"") -> bytes:
    """Żądanie IPP: nagłówek, grupa operacji (zaczyna się od charset i języka), opcjonalna grupa zlecenia, koniec, dane dokumentu."""
    out = bytearray(struct.pack(">bbHI", IPP_VERSION[0], IPP_VERSION[1], operation, request_id))
    out.append(TAG_OPERATION)
    out += encode_attribute("attributes-charset", IppValue(TAG_CHARSET, "utf-8"))
    out += encode_attribute("attributes-natural-language", IppValue(TAG_LANGUAGE, "en"))
    for name, value in operation_attributes:
        out += encode_attribute(name, value)
    if job_attributes:
        out.append(TAG_JOB)
        for name, value in job_attributes:
            out += encode_attribute(name, value)
    out.append(TAG_END)
    return bytes(out) + document


def _decode_value(tag: int, raw: bytes) -> Any:
    if tag in OUT_OF_BAND_TAGS:
        return None
    if tag in (TAG_INTEGER, TAG_ENUM) and len(raw) == 4:
        return struct.unpack(">i", raw)[0]
    if tag == TAG_BOOLEAN and len(raw) == 1:
        return raw != b"\x00"
    if tag == TAG_RANGE and len(raw) == 8:
        return struct.unpack(">ii", raw)
    if tag == TAG_RESOLUTION and len(raw) == 9:
        return struct.unpack(">iib", raw)
    if tag == TAG_DATE_TIME and len(raw) == 11:
        year, month, day, hour, minute, second, _, sign, off_h, off_m = struct.unpack(">HBBBBBBcBB", raw)
        return f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:{second:02d}{sign.decode()}{off_h:02d}:{off_m:02d}"
    if tag in (TAG_TEXT_WITH_LANGUAGE, TAG_NAME_WITH_LANGUAGE) and len(raw) >= 4:
        language_length = struct.unpack(">H", raw[:2])[0]
        text = raw[2 + language_length:]
        return text[2:].decode("utf-8", errors="replace")
    if tag in STRING_TAGS or tag == TAG_OCTET_STRING:
        return raw.decode("utf-8", errors="replace")
    return raw.hex()


class _Reader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.position = 0

    def take(self, count: int) -> bytes:
        if self.position + count > len(self.data):
            raise ValueError("Odpowiedź IPP jest ucięta.")
        chunk = self.data[self.position:self.position + count]
        self.position += count
        return chunk

    def byte(self) -> int:
        return self.take(1)[0]

    def short(self) -> int:
        return struct.unpack(">H", self.take(2))[0]

    def peek(self) -> int:
        if self.position >= len(self.data):
            raise ValueError("Odpowiedź IPP nie ma znacznika końca.")
        return self.data[self.position]

    def attribute(self) -> tuple[int, str, bytes]:
        tag = self.byte()
        if tag == TAG_EXTENSION:
            tag = struct.unpack(">I", self.take(4))[0]
        name = self.take(self.short()).decode("utf-8", errors="replace")
        return tag, name, self.take(self.short())


def _decode_collection(reader: _Reader) -> dict[str, list[Any]]:
    collection: dict[str, list[Any]] = {}
    member: str | None = None
    while True:
        tag, _, raw = reader.attribute()
        if tag == TAG_END_COLLECTION:
            return collection
        if tag == TAG_MEMBER_NAME:
            member = raw.decode("utf-8", errors="replace")
            collection.setdefault(member, [])
            continue
        if member is None:
            raise ValueError("Kolekcja IPP bez nazwy członka.")
        collection[member].append(_decode_collection(reader) if tag == TAG_BEGIN_COLLECTION else _decode_value(tag, raw))


def decode_response(data: bytes) -> IppResponse:
    """Odpowiedź IPP jako grupy atrybutów; każda wartość jest listą (1setOf), kolekcje to słowniki list."""
    return decode_message(data)[0]


def decode_message(data: bytes) -> tuple[IppResponse, bytes]:
    """Komunikat IPP i dane po znaczniku końca (dokument żądania Print-Job); w żądaniu `status_code` to numer operacji."""
    reader = _Reader(data)
    major, minor = reader.byte(), reader.byte()
    status_code = reader.short()
    request_id = struct.unpack(">I", reader.take(4))[0]
    response = IppResponse((major, minor), status_code, request_id)
    attributes: dict[str, list[Any]] | None = None
    last_name: str | None = None
    while True:
        tag = reader.peek()
        if tag == TAG_END:
            reader.take(1)
            return response, data[reader.position:]
        if tag <= 0x0F:
            reader.take(1)
            attributes = {}
            response.groups.append((GROUP_NAMES.get(tag, f"group-{tag}"), attributes))
            last_name = None
            continue
        if attributes is None:
            raise ValueError("Atrybut IPP przed znacznikiem grupy.")
        value_tag, name, raw = reader.attribute()
        if name:
            last_name = name
            attributes.setdefault(name, [])
        if last_name is None:
            raise ValueError("Dodatkowa wartość IPP bez nazwy atrybutu.")
        attributes[last_name].append(_decode_collection(reader) if value_tag == TAG_BEGIN_COLLECTION else _decode_value(value_tag, raw))


def detect_document_format(document: bytes | None) -> str | None:
    if not document:
        return None
    return next((mime for signature, mime in DOCUMENT_SIGNATURES if document.startswith(signature)), None)


def _next_request_id() -> int:
    with _request_ids_lock:
        return next(_request_ids) % 0x7FFFFFFF or 1


def _single(values: list[Any] | None) -> Any:
    return values[0] if values else None


class IppClient:
    def __init__(self, settings: PrinterSettings) -> None:
        self.settings = settings

    def __repr__(self) -> str:
        return f"IppClient(url={self.settings.ipp_url!r})"

    def _call(self, operation: int, operation_attributes: list[tuple[str, Any]], job_attributes: list[tuple[str, Any]] | None = None,
              document: bytes = b"", timeout_s: float | None = None) -> IppResponse:
        request_id = _next_request_id()
        body = encode_request(operation, request_id, [("printer-uri", IppValue(TAG_URI, self.settings.printer_uri)), *operation_attributes],
                              job_attributes, document)
        headers = {"Host": self.settings.host_header, "Content-Type": "application/ipp", "Accept": "application/ipp", "Connection": "close",
                   "User-Agent": USER_NAME}
        connection = http.client.HTTPConnection(self.settings.host, self.settings.ipp_port, timeout=timeout_s or self.settings.timeout_s)
        try:
            connection.request("POST", self.settings.ipp_path, body=body, headers=headers)
            reply = connection.getresponse()
            data = reply.read(MAX_RESPONSE_BYTES + 1)
            http_status = reply.status
        except (OSError, http.client.HTTPException) as error:
            raise PrinterUnavailable(f"Komputer biurowy albo drukarka nie odpowiada na IPP ({type(error).__name__}).") from None
        finally:
            connection.close()
        if http_status != 200:
            raise PrinterUnavailable(f"Drukarka zwróciła HTTP {http_status} na żądanie IPP.", status=http_status)
        if len(data) > MAX_RESPONSE_BYTES:
            raise PrinterUnavailable("Odpowiedź IPP drukarki jest zbyt duża.")
        try:
            response = decode_response(data)
        except (ValueError, struct.error) as error:
            raise PrinterUnavailable(f"Odpowiedź IPP drukarki jest nieczytelna ({error}).") from None
        if response.request_id != request_id:
            raise PrinterUnavailable("Odpowiedź IPP dotyczy innego żądania.")
        return response

    def _raise_for_status(self, response: IppResponse, operation: str) -> None:
        if response.successful:
            return
        detail = response.status_message or status_name(response.status_code)
        if response.status_code >= 0x0500:
            raise PrinterUnavailable(f"Drukarka nie wykonała operacji {operation}: {detail}.")
        raise IppError(f"Drukarka odrzuciła operację {operation}: {detail}.", response.status_code, response.group("unsupported"))

    def get_attributes(self, names: list[str]) -> dict[str, Any]:
        """Atrybuty drukarki: nazwa → lista wartości (zawsze lista; kolekcje jako słowniki list)."""
        response = self._call(OP_GET_PRINTER_ATTRIBUTES, [("requesting-user-name", USER_NAME), ("requested-attributes", list(names) or ["all"])])
        self._raise_for_status(response, "Get-Printer-Attributes")
        return dict(response.group("printer"))

    def _split_attributes(self, attrs: dict[str, Any], document: bytes | None) -> tuple[list[tuple[str, Any]], list[tuple[str, Any]]]:
        operation: dict[str, Any] = {"requesting-user-name": USER_NAME}
        job: list[tuple[str, Any]] = []
        for name, value in attrs.items():
            if name in OPERATION_ATTRIBUTES:
                operation[name] = value
            else:
                job.append((name, value))
        if "document-format" not in operation and (detected := detect_document_format(document)):
            operation["document-format"] = detected
        return list(operation.items()), job

    def validate_job(self, document: bytes | None, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validate-Job (bez druku); dokument służy tylko do rozpoznania formatu. Odrzucenie nie jest wyjątkiem, tylko `ok: False`."""
        operation, job = self._split_attributes(attrs, document)
        response = self._call(OP_VALIDATE_JOB, operation, job)
        if response.status_code >= 0x0500:
            self._raise_for_status(response, "Validate-Job")
        return {"ok": response.successful, "status": status_name(response.status_code), "status_code": response.status_code,
                "message": response.status_message, "unsupported": response.group("unsupported")}

    def print_job(self, document: bytes, attrs: dict[str, Any]) -> int:
        """Print-Job z danymi dokumentu; zwraca `job-id`. Limit czasu dłuższy, bo drukarka czyta cały plik przed odpowiedzią."""
        if not document:
            raise PrinterFormError("Dokument do druku jest pusty.")
        if len(document) > self.settings.max_print_bytes:
            raise PrinterFormError(f"Dokument przekracza limit {self.settings.max_print_bytes} B.")
        operation, job = self._split_attributes(attrs, document)
        response = self._call(OP_PRINT_JOB, operation, job, document, timeout_s=max(self.settings.timeout_s, 120.0))
        self._raise_for_status(response, "Print-Job")
        job_id = _single(response.group("job").get("job-id"))
        if not isinstance(job_id, int):
            raise PrinterError("Drukarka przyjęła zlecenie, ale nie podała jego numeru (job-id).")
        return job_id

    def get_job(self, job_id: int) -> dict[str, Any]:
        """Stan zlecenia: `job-state` jako słowo kluczowe, przyczyny i liczba wydrukowanych stron."""
        if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
            raise PrinterFormError("Numer zlecenia musi być dodatnią liczbą całkowitą.")
        response = self._call(OP_GET_JOB_ATTRIBUTES, [("job-id", job_id), ("requesting-user-name", USER_NAME),
                                                      ("requested-attributes", ["job-id", "job-state", "job-state-reasons", "job-name",
                                                                                "job-impressions-completed", "job-state-message"])])
        self._raise_for_status(response, "Get-Job-Attributes")
        job = response.group("job")
        state_code = _single(job.get("job-state"))
        return {"job-id": _single(job.get("job-id")) or job_id, "job-state": JOB_STATES.get(state_code, "unknown"), "job-state-code": state_code,
                "job-state-reasons": [r for r in job.get("job-state-reasons") or [] if r], "job-state-message": _single(job.get("job-state-message")),
                "job-name": _single(job.get("job-name")), "job-impressions-completed": _single(job.get("job-impressions-completed"))}
