# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wspólne elementy klientów chmury: odczyt plików z kluczami, wymienny transport HTTP i błędy dla strony.

Klucze czyta wyłącznie usługa, przy każdym wywołaniu, z plików `export NAZWA=wartość` (0640/0600). Wartości nie trafiają do odpowiedzi API,
dziennika ani komunikatów błędów; do komunikatów wolno wpisać tylko nazwę pliku i nazwę zmiennej.
Transport jest wymienny (testy podstawiają mock bez sieci): `Transport = Callable[[HttpRequest], HttpResponse]`.
"""

from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

from .authentication import BladAkcji

MAX_ENV_BYTES = 64 * 1024
MAX_BODY_BYTES = 8 * 1024 * 1024
ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


class CloudError(BladAkcji):
    """Błąd odczytu albo czynności w chmurze; kod z rodziny `chmura-*` (statusy HTTP w `serwer.STATUSY_BLEDOW`)."""


@dataclass
class HttpRequest:
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes | None = None
    # Treść z pliku (wysyłanie obiektu): transport czyta ją strumieniowo, `Content-Length` jest w nagłówkach.
    body_file: Path | None = None
    timeout_s: float = 20.0
    # Odpowiedź jako strumień (pobieranie obiektu): `HttpResponse.stream` zamiast `body`.
    stream: bool = False


@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""
    stream: IO[bytes] | None = None

    def close(self) -> None:
        if self.stream is not None:
            self.stream.close()

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError:
            return None


Transport = Callable[[HttpRequest], HttpResponse]


def http_transport(request: HttpRequest) -> HttpResponse:
    """Transport przez `urllib` (https); błędy sieci zamienia w `CloudError`, statusy 4xx/5xx zwraca jako odpowiedź."""
    handle: IO[bytes] | None = None
    data: Any = request.body
    if request.body_file is not None:
        handle = request.body_file.open("rb")
        data = handle
    prepared = urllib.request.Request(request.url, data=data, method=request.method, headers=request.headers)
    try:
        try:
            response = urllib.request.urlopen(prepared, timeout=request.timeout_s)
            status = response.status
        except urllib.error.HTTPError as error:
            response, status = error, error.code
        headers = {name.lower(): value for name, value in response.headers.items()}
        if request.stream and 200 <= status < 300:
            return HttpResponse(status, headers, b"", response)
        with response:
            body = response.read(MAX_BODY_BYTES + 1)
        if len(body) > MAX_BODY_BYTES:
            raise CloudError("chmura-blad", "Odpowiedź dostawcy jest większa niż dopuszczalne 8 MiB.")
        return HttpResponse(status, headers, body)
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as error:
        reason = "nie odpowiedział na czas" if isinstance(error, (socket.timeout, TimeoutError)) else "nie odpowiada"
        raise CloudError("chmura-niedostepny", f"Dostawca chmury {reason}. Spróbuj za chwilę.") from None
    finally:
        if handle is not None:
            handle.close()


def read_env_file(path: Path) -> dict[str, str]:
    """Zmienne z pliku `export NAZWA=wartość`; bez pliku albo prawa odczytu rzuca `CloudError` z nazwą pliku (nigdy z wartością)."""
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_ENV_BYTES + 1)
    except FileNotFoundError:
        raise CloudError("chmura-brak-danych", f"Brak pliku z kluczami {path}.") from None
    except PermissionError:
        raise CloudError("chmura-brak-danych", f"Konto usługi nie ma prawa odczytu pliku z kluczami {path}.") from None
    except OSError as error:
        raise CloudError("chmura-brak-danych", f"Nie można odczytać pliku z kluczami {path} ({error.strerror or type(error).__name__}).") from None
    if len(raw) > MAX_ENV_BYTES:
        raise CloudError("chmura-brak-danych", f"Plik z kluczami {path} jest większy niż 64 KiB.")
    values: dict[str, str] = {}
    for line in raw.decode("utf-8", errors="replace").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = ENV_LINE.match(line)
        if not match:
            continue
        value = match.group(2)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[match.group(1)] = value
    return values


def require(values: dict[str, str], names: tuple[str, ...], path: Path) -> list[str]:
    """Wartości wymaganych zmiennych; brak którejkolwiek to `CloudError` z samymi nazwami brakujących zmiennych."""
    missing = [name for name in names if not values.get(name)]
    if missing:
        raise CloudError("chmura-brak-danych", f"W pliku {path} brakuje zmiennych: {', '.join(missing)}.")
    return [values[name] for name in names]


def error_from_status(provider: str, status: int, detail: str | None = None) -> CloudError:
    """Błąd dla odpowiedzi z kodem 4xx/5xx; `detail` to krótki opis z odpowiedzi dostawcy (nie zawiera kluczy)."""
    suffix = f" ({detail[:160]})" if detail else ""
    if status in (401, 403):
        return CloudError("chmura-odmowa", f"{provider} odmówił dostępu: klucz nie ma uprawnień do tego odczytu{suffix}.", http=status)
    if status == 404:
        return CloudError("chmura-nie-ma", f"{provider}: nie ma takiego zasobu{suffix}.", http=status)
    if status == 429:
        return CloudError("chmura-limit", f"{provider} ogranicza liczbę zapytań. Spróbuj za kilka minut{suffix}.", http=status)
    return CloudError("chmura-blad", f"{provider} zwrócił błąd {status}{suffix}.", http=status)
