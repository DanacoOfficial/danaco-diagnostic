# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przeglądarka: wewnętrzne proxy podglądu (osadzenie strony produkcji albo stagingu w ramce Diagnostic).

To nie jest otwarte proxy. Zasady, które egzekwuje ten moduł (każda ma test w `tests/test_preview_browser_proxy.py`):

- Cel wyznacza bilet podpisany HMAC kluczem procesu (wystawiany tylko administratorowi, ważny 30 minut, związany z jednym hostem). Host musi
  być na liście dozwolonych (domeny z konfiguracji Caddy obu serwerów), sprawdzanej przy wystawieniu biletu i przy każdym żądaniu.
- SSRF: każdy host jest rozwiązywany DNS-em, a połączenie idzie wyłącznie na adres z tej odpowiedzi (bez ponownego rozwiązywania); adresy
  niepubliczne (pętla zwrotna, sieci prywatne, link-local, metadane chmury, multicast) są odrzucane. Przekierowań proxy nie śledzi:
  przekierowanie wraca do przeglądarki jako nowe żądanie przez proxy, więc przechodzi tę samą kontrolę.
- Tylko GET i HEAD, tylko https (port 443), limit czasu 15 s i rozmiaru 12 MiB (3 MiB dla HTML i CSS, które są przepisywane).
- Basic-auth dokładany po stronie serwera wyłącznie dla witryn, których Caddy używa poświadczenia znanego backendowi (`previews`); wartość
  nigdy nie trafia do odpowiedzi, dziennika ani komunikatów błędów. Ciasteczek Diagnostic proxy nie czyta ani nie przekazuje dalej;
  ciasteczek serwera docelowego nie zapisuje (`Set-Cookie` jest usuwany).
- Nagłówki blokujące ramkę (`X-Frame-Options`, `frame-ancestors` w `Content-Security-Policy`) są usuwane WYŁĄCZNIE w odpowiedzi proxy.
  Odpowiedź dostaje `Content-Security-Policy: sandbox …` bez `allow-same-origin`: strona z podglądu ma nieprzejrzystą domenę, więc nie sięgnie do
  sesji ani pamięci Diagnostic, także po otwarciu adresu proxy w osobnej karcie.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import re
import socket
import ssl
import threading
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from html import escape
from typing import Any
from urllib.parse import quote, urlsplit

FRAME_PREFIX = "/api/preview-browser/frame/"
INTERNAL_PATH = "__dpb/"
REFRESH_PARAMETER = "_dpb"
TICKET_TTL_S = 1800
SCREENSHOT_TICKET_TTL_S = 240
CONNECT_TIMEOUT_S = 5.0
TOTAL_TIMEOUT_S = 15.0
SIZE_LIMIT_B = 12 * 1024 * 1024
REWRITE_SIZE_LIMIT_B = 3 * 1024 * 1024
MAX_PARALLEL = 12
MAX_TARGET_LENGTH = 2048
CLIENT_NAME = "DanacoDiagnostic-PreviewBrowser/1"
SANDBOX_CSP = "sandbox allow-scripts allow-forms allow-popups"
REWRITTEN_TYPES = ("text/html", "application/xhtml+xml")
CSS_TYPE = "text/css"
# Nagłówki odpowiedzi serwera docelowego przekazywane przeglądarce (reszta jest odrzucana); `Location` i `Content-Security-Policy` przechodzą przez obróbkę.
FORWARDED_HEADERS = ("content-type", "content-language", "last-modified", "content-encoding")
# Nagłówki, których usunięcie widać w sondzie (dowód, że proxy zdjęło blokadę ramki, a nie że serwer jej nie wysłał).
FRAME_BLOCKING_HEADERS = ("x-frame-options", "content-security-policy")
TICKET_PATTERN = re.compile(r"^[A-Za-z0-9_-]{20,400}\.[A-Za-z0-9_-]{43}$")
CONTROL_CHARS = re.compile(r"[\x00-\x20\x7f]")
URL_ATTRIBUTE = re.compile(r"""(?P<before>\b(?:href|src|action|formaction|poster|background|data-src|data-href|longdesc|cite)\s*=\s*)(?P<q>["'])(?P<value>[^"'<>]*?)(?P=q)""", re.IGNORECASE)
SRCSET_ATTRIBUTE = re.compile(r"""(?P<before>\bsrcset\s*=\s*)(?P<q>["'])(?P<value>[^"'<>]*?)(?P=q)""", re.IGNORECASE)
META_REFRESH = re.compile(r"""(<meta\b[^>]*http-equiv\s*=\s*["']?refresh["']?[^>]*content\s*=\s*["'][^"']*?url\s*=\s*)([^"']+)(["'])""", re.IGNORECASE)
CSS_URL = re.compile(r"""url\(\s*(?P<q>["']?)(?P<value>[^)"']+)(?P=q)\s*\)""", re.IGNORECASE)
CSS_IMPORT = re.compile(r"""(@import\s+)(?P<q>["'])(?P<value>[^"']+)(?P=q)""", re.IGNORECASE)
CHARSET = re.compile(r"charset\s*=\s*[\"']?([A-Za-z0-9_.:-]+)", re.IGNORECASE)
HEAD_TAG = re.compile(r"<head\b[^>]*>", re.IGNORECASE)
DOCUMENT_TAG = re.compile(r"<html\b[^>]*>|<!doctype[^>]*>", re.IGNORECASE)


class ProxyError(Exception):
    """Odmowa albo błąd proxy: `code` jak w kontrakcie API (`serwer.STATUSY_BLEDOW`), `message` po polsku bez sekretów."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


# --- bilety --------------------------------------------------------------------------------------------------------

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue_ticket(key: bytes, host: str, now: float, ttl_s: int = TICKET_TTL_S) -> tuple[str, float]:
    """Bilet `<ładunek>.<podpis>`: host i termin ważności; podpis HMAC-SHA256 kluczem procesu."""
    expires = now + ttl_s
    payload = _b64(json.dumps({"h": host, "e": int(expires)}, separators=(",", ":")).encode("utf-8"))
    return payload + "." + _b64(hmac.new(key, payload.encode("ascii"), hashlib.sha256).digest()), expires


def check_ticket(key: bytes, ticket: str, now: float) -> str:
    """Host z ważnego biletu; zły format, podpis albo termin kończą się odmową bez ujawniania powodu."""
    refusal = ProxyError("bilet-niewazny", "Bilet podglądu wygasł albo jest niepoprawny. Odśwież podgląd.", 410)
    if not isinstance(ticket, str) or not TICKET_PATTERN.match(ticket):
        raise refusal
    payload, _, signature = ticket.partition(".")
    expected = _b64(hmac.new(key, payload.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, signature):
        raise refusal
    try:
        data = json.loads(_b64_decode(payload))
        host, expires = data["h"], int(data["e"])
    except (ValueError, KeyError, TypeError):
        raise refusal from None
    if not isinstance(host, str) or expires < now:
        raise refusal
    return host


# --- kontrola adresów (SSRF) ----------------------------------------------------------------------------------------

def public_address(ip: str) -> bool:
    """Czy adres jest publicznie routowalny: odrzuca pętlę zwrotną, sieci prywatne i współdzielone, link-local (też metadane chmury 169.254.169.254),
    multicast, nieokreślone i zarezerwowane; adresy IPv4 odwzorowane w IPv6 są oceniane jako IPv4."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_global and not (address.is_multicast or address.is_unspecified or address.is_loopback or address.is_link_local or address.is_private or address.is_reserved)


def resolve_host(host: str, resolver: Callable[..., list] = socket.getaddrinfo, allow_non_public: bool = False) -> list[str]:
    """Adresy IP hosta (najpierw IPv4); każdy musi być publiczny, inaczej odmowa — jeden adres wewnętrzny w odpowiedzi DNS wystarcza do odrzucenia."""
    try:
        entries = resolver(host, 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise ProxyError("serwer-niedostepny", "Nie udało się rozwiązać nazwy hosta podglądu.", 502) from None
    addresses = sorted({e[4][0] for e in entries}, key=lambda a: (":" in a, a))
    if not addresses:
        raise ProxyError("serwer-niedostepny", "Host podglądu nie ma adresu IP.", 502)
    if not allow_non_public and not all(public_address(a) for a in addresses):
        raise ProxyError("cel-niedozwolony", "Nazwa hosta wskazuje adres spoza internetu publicznego; proxy podglądu go nie obsługuje.", 409)
    return addresses


class _PinnedConnection(http.client.HTTPSConnection):
    """Połączenie TLS z adresem IP z już sprawdzonej odpowiedzi DNS, ale z nazwą hosta w SNI, weryfikacji certyfikatu i nagłówku Host (bez drugiego rozwiązywania nazw)."""

    def __init__(self, host: str, ip: str, limit_s: float) -> None:
        super().__init__(host, 443, timeout=limit_s, context=ssl.create_default_context())
        self._ip = ip

    def connect(self) -> None:
        raw = socket.create_connection((self._ip, 443), timeout=self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def connect_https(host: str, ip: str, limit_s: float) -> http.client.HTTPSConnection:
    return _PinnedConnection(host, ip, limit_s)


# --- obróbka odpowiedzi ---------------------------------------------------------------------------------------------

def ticket_prefix(ticket: str) -> str:
    return f"{FRAME_PREFIX}{ticket}/"


def rewrite_url(value: str, host: str, prefix: str) -> str:
    """Adres z treści strony → adres przez proxy, gdy wskazuje ten sam host (od korzenia, protokół-względny albo bezwzględny); inne zostają bez zmian."""
    text = value.strip()
    if text.startswith("//"):
        parts = urlsplit("https:" + text)
        if (parts.hostname or "").lower() != host:
            return value
        return prefix + (parts.path or "/").lstrip("/") + (("?" + parts.query) if parts.query else "") + (("#" + parts.fragment) if parts.fragment else "")
    if text.startswith("/"):
        return prefix + text[1:]
    match = re.match(r"^https?://([^/?#:]+)(?::\d+)?(/[^?#]*)?(\?[^#]*)?(#.*)?$", text, re.IGNORECASE)
    if match and match.group(1).lower() == host:
        return prefix + (match.group(2) or "/").lstrip("/") + (match.group(3) or "") + (match.group(4) or "")
    return value


def rewrite_css(text: str, host: str, prefix: str) -> str:
    def replace_url(m: re.Match) -> str:
        return f"url({m.group('q')}{rewrite_url(m.group('value'), host, prefix)}{m.group('q')})"

    def replace_import(m: re.Match) -> str:
        return f"{m.group(1)}{m.group('q')}{rewrite_url(m.group('value'), host, prefix)}{m.group('q')}"

    return CSS_IMPORT.sub(replace_import, CSS_URL.sub(replace_url, text))


def _rewrite_srcset(m: re.Match, host: str, prefix: str) -> str:
    candidates = []
    for item in m.group("value").split(","):
        parts = item.strip().split(None, 1)
        if parts:
            parts[0] = rewrite_url(parts[0], host, prefix)
            candidates.append(" ".join(parts))
    return f"{m.group('before')}{m.group('q')}{', '.join(candidates)}{m.group('q')}"


def sync_script(prefix: str) -> str:
    """Skrypt wstrzykiwany do stron HTML (osobny plik `__dpb/sync.js`, bo CSP strony może blokować skrypty w treści): zgłasza oknu nadrzędnemu gotowość,
    przewinięcie (jako ułamek) i bieżący adres (ścieżkę na hoście), a na polecenie ustawia przewinięcie. Rozmawia tylko z oknem nadrzędnym."""
    return (
        "(function(){var p=window.parent;if(!p||p===window)return;var P=" + json.dumps(prefix) + ",ign=false;"
        "function max(){var d=document.documentElement,b=document.body;return Math.max(d.scrollHeight,b?b.scrollHeight:0)-window.innerHeight;}"
        "function ad(){var s=location.pathname;if(s.indexOf(P)===0)s=s.slice(P.length-1);"
        "return s+location.search.replace(/([?&])_dpb=[^&]*&?/g,'$1').replace(/[?&]$/,'');}"
        "function wy(t,x){x.danacoPreviewBrowser=1;x.type=t;try{p.postMessage(x,'*');}catch(e){}}"
        "window.addEventListener('scroll',function(){if(ign)return;var m=max();wy('scroll',{fraction:m>0?window.scrollY/m:0});},{passive:true});"
        "window.addEventListener('message',function(e){var d=e.data;if(e.source!==p||!d||d.danacoPreviewBrowser!==1||d.type!=='set')return;"
        "ign=true;window.scrollTo(0,Math.round(max()*Math.min(1,Math.max(0,Number(d.fraction)||0))));setTimeout(function(){ign=false;},80);});"
        "function hello(){wy('ready',{path:ad(),title:String(document.title||'').slice(0,200)});}"
        "hello();if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',hello);})();\n"
    )


def rewrite_html(text: str, host: str, prefix: str) -> str:
    """HTML strony przez proxy: adresy od korzenia i bezwzględne na ten sam host wskazują proxy, `<base>` i odświeżenie meta też; do `<head>` trafia skrypt synchronizacji."""
    def replace(m: re.Match) -> str:
        return f"{m.group('before')}{m.group('q')}{escape(rewrite_url(m.group('value').replace('&amp;', '&'), host, prefix), quote=False)}{m.group('q')}"

    result = URL_ATTRIBUTE.sub(replace, text)
    result = SRCSET_ATTRIBUTE.sub(lambda m: _rewrite_srcset(m, host, prefix), result)
    result = META_REFRESH.sub(lambda m: m.group(1) + rewrite_url(m.group(2), host, prefix) + m.group(3), result)
    result = CSS_URL.sub(lambda m: f"url({m.group('q')}{rewrite_url(m.group('value'), host, prefix)}{m.group('q')})", result)
    result = CSS_IMPORT.sub(lambda m: f"{m.group(1)}{m.group('q')}{rewrite_url(m.group('value'), host, prefix)}{m.group('q')}", result)
    insert = f'<script src="{prefix}{INTERNAL_PATH}sync.js"></script>'
    head = HEAD_TAG.search(result)
    if head:
        return result[:head.end()] + insert + result[head.end():]
    document = DOCUMENT_TAG.search(result)
    return (result[:document.end()] + insert + result[document.end():]) if document else insert + result


def clean_csp(header: str) -> str:
    """Polityka treści serwera docelowego bez `frame-ancestors` (blokuje ramkę), `sandbox` (zastępuje ją polityka proxy), `report-uri` i `report-to`."""
    directives = [d.strip() for d in header.split(";") if d.strip()]
    return "; ".join(d for d in directives if d.split(None, 1)[0].lower() not in ("frame-ancestors", "sandbox", "report-uri", "report-to"))


def rewrite_location(location: str, host: str, prefix: str, ticket_for_host: Callable[[str], str | None]) -> str | None:
    """Nowe `Location`: ten sam host → przez proxy; inny host z listy → przez proxy z jego biletem; inny → None (odmowa)."""
    text = location.strip()
    if CONTROL_CHARS.search(text):
        return None
    if text.startswith("//") or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", text):
        parts = urlsplit("https:" + text if text.startswith("//") else text)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return None
        target = parts.hostname.lower()
        path = (parts.path or "/").lstrip("/") + (("?" + parts.query) if parts.query else "") + (("#" + parts.fragment) if parts.fragment else "")
        if target == host:
            return prefix + path
        ticket = ticket_for_host(target)
        return None if ticket is None else ticket_prefix(ticket) + path
    if text.startswith("/"):
        return prefix + text[1:]
    return text  # względny: przeglądarka rozwiąże go względem adresu proxy


def error_page(status: int, title: str, description: str) -> bytes:
    return (f'<!doctype html><html lang="pl"><head><meta charset="utf-8"><title>{escape(title)}</title>'
            '<style>body{font:16px/1.5 system-ui,sans-serif;margin:2rem;color:#1d2733;max-width:40rem}h1{font-size:1.25rem}code{background:#eef2f6;padding:0 .25rem}</style></head>'
            f"<body><h1>{escape(title)}</h1><p>{escape(description)}</p><p><code>HTTP {status}</code></p></body></html>").encode("utf-8")


# --- pobranie ----------------------------------------------------------------------------------------------------

@dataclass
class Response:
    status: int
    content_type: str
    body: bytes
    headers: list[tuple[str, str]] = field(default_factory=list)
    elapsed_ms: int = 0
    size_b: int = 0
    removed_headers: list[str] = field(default_factory=list)
    redirect: str | None = None
    auth_used: bool = False
    location: str | None = None
    redirect_blocked: bool = False


def _decode_body(body: bytes, encoding: str, limit: int) -> bytes:
    if encoding in ("", "identity"):
        return body
    if encoding not in ("gzip", "x-gzip", "deflate"):
        raise ProxyError("za-duzy", "Serwer docelowy użył kodowania treści, którego proxy nie obsługuje.", 502)
    decoder = zlib.decompressobj(zlib.MAX_WBITS | 32 if encoding != "deflate" else zlib.MAX_WBITS)
    try:
        result = decoder.decompress(body, limit + 1)
    except zlib.error:
        raise ProxyError("blad-systemu", "Odpowiedź serwera docelowego jest uszkodzona (kodowanie treści).", 502) from None
    if len(result) > limit:
        raise ProxyError("za-duzy", "Odpowiedź serwera docelowego jest zbyt duża.", 502)
    return result


def _text_encoding(content_type: str, head: bytes) -> str:
    m = CHARSET.search(content_type) or CHARSET.search(head[:2048].decode("latin-1"))
    name = (m.group(1) if m else "utf-8").lower()
    try:
        "".encode(name)
    except LookupError:
        return "utf-8"
    return name


class Proxy:
    """Pobranie strony z hosta z listy dozwolonych i przygotowanie odpowiedzi do osadzenia w ramce.

    `hosts`: wywołanie zwracające słownik host → opis witryny (atrybuty `credential`, `auth`); `credentials`: nazwa → (login, hasło)
    albo None; `resolver` i `connect` podmieniają testy (sieć, połączenie)."""

    def __init__(self, hosts: Callable[[], dict[str, Any]], credentials: Callable[[str], tuple[str, str] | None], key: bytes,
                 resolver: Callable[..., list] = socket.getaddrinfo, connect: Callable[[str, str, float], Any] = connect_https,
                 clock: Callable[[], float] = time.time, allow_non_public: bool = False) -> None:
        self._hosts = hosts
        self._credentials = credentials
        self._key = key
        self._resolver = resolver
        self._connect = connect
        self._clock = clock
        self._allow_non_public = allow_non_public
        self._limit = threading.BoundedSemaphore(MAX_PARALLEL)

    # bilety
    def site(self, host: str) -> Any:
        entry = self._hosts().get(host.lower())
        if entry is None:
            raise ProxyError("cel-niedozwolony", "Ten adres nie jest na liście dozwolonych adresów Danaco (konfiguracja Caddy).", 409)
        return entry

    def issue(self, host: str, ttl_s: int = TICKET_TTL_S) -> tuple[str, float]:
        self.site(host)
        return issue_ticket(self._key, host.lower(), self._clock(), ttl_s)

    def fetch_url(self, host: str, path: str, method: str = "GET") -> Response:
        """Pobranie bez udziału przeglądarki (sonda: kod odpowiedzi i czas): krótki bilet własny, te same kontrole co w ramce."""
        ticket, _ = self.issue(host, 60)
        return self.fetch(ticket, path, method)

    def host_from_ticket(self, ticket: str) -> str:
        host = check_ticket(self._key, ticket, self._clock())
        self.site(host)
        return host

    # pobranie
    def fetch(self, ticket: str, path: str, method: str = "GET", client_headers: dict[str, str] | None = None) -> Response:
        """Odpowiedź serwera docelowego dla ścieżki z zapytaniem (`/a/b?c=d`) w formie gotowej do wysłania przeglądarce."""
        if method not in ("GET", "HEAD"):
            raise ProxyError("zla-metoda", "Podgląd przez proxy obsługuje tylko odczyt (GET i HEAD).", 405)
        host = self.host_from_ticket(ticket)
        entry = self.site(host)
        target = self._target(path)
        if not self._limit.acquire(blocking=False):
            raise ProxyError("terminal-limit", "Zbyt wiele równoległych pobrań podglądu. Spróbuj za chwilę.", 429)
        try:
            return self._fetch(ticket, host, entry, target, method, client_headers or {})
        finally:
            self._limit.release()

    @staticmethod
    def _target(path: str) -> str:
        if not path.startswith("/") or len(path) > MAX_TARGET_LENGTH or CONTROL_CHARS.search(path) or "\\" in path:
            raise ProxyError("sciezka-niepoprawna", "Ścieżka strony jest niepoprawna.", 400)
        base, _, query = path.partition("?")
        remaining = "&".join(p for p in query.split("&") if p and p.split("=", 1)[0] != REFRESH_PARAMETER)
        return base + (("?" + remaining) if remaining else "")

    def _request_headers(self, entry: Any, client: dict[str, str]) -> tuple[dict[str, str], bool]:
        headers = {"User-Agent": CLIENT_NAME, "Accept": client.get("Accept", "*/*")[:200], "Accept-Encoding": "identity", "Connection": "close"}
        language = client.get("Accept-Language")
        if language:
            headers["Accept-Language"] = language[:100]
        used = False
        if getattr(entry, "auth", "none") != "none" and getattr(entry, "credential", None):
            data = self._credentials(entry.credential)
            if data is not None:
                headers["Authorization"] = "Basic " + base64.b64encode(f"{data[0]}:{data[1]}".encode("utf-8")).decode("ascii")
                used = True
        return headers, used

    def _fetch(self, ticket: str, host: str, entry: Any, target: str, method: str, client: dict[str, str]) -> Response:
        addresses = resolve_host(host, self._resolver, self._allow_non_public)
        headers, used = self._request_headers(entry, client)
        started = time.monotonic()
        last_error = "brak połączenia"
        for ip in addresses[:3]:
            connection = self._connect(host, ip, CONNECT_TIMEOUT_S)
            try:
                connection.request(method, target, headers=headers)
                answer = connection.getresponse()
                return self._process(ticket, host, answer, method, started, used)
            except ProxyError:
                raise
            except (OSError, http.client.HTTPException, ssl.SSLError) as error:
                last_error = type(error).__name__
                continue
            finally:
                connection.close()
        raise ProxyError("serwer-niedostepny", f"Nie udało się pobrać strony z hosta podglądu ({last_error}).", 502)

    def _read(self, answer: Any, started: float, limit: int) -> bytes:
        chunks, total = [], 0
        while True:
            if time.monotonic() - started > TOTAL_TIMEOUT_S:
                raise ProxyError("limit-czasu", "Pobranie strony przekroczyło limit czasu.", 504)
            chunk = answer.read(64 * 1024)
            if not chunk:
                return b"".join(chunks)
            total += len(chunk)
            if total > limit:
                raise ProxyError("za-duzy", "Odpowiedź serwera docelowego jest zbyt duża.", 502)
            chunks.append(chunk)

    def _process(self, ticket: str, host: str, answer: Any, method: str, started: float, used: bool) -> Response:
        source = {k.lower(): v for k, v in answer.getheaders()}
        content_type = source.get("content-type", "application/octet-stream")
        base_type = content_type.split(";")[0].strip().lower()
        rewritten = base_type in REWRITTEN_TYPES or base_type == CSS_TYPE
        encoding = source.get("content-encoding", "").strip().lower()
        raw = b"" if method == "HEAD" else self._read(answer, started, REWRITE_SIZE_LIMIT_B if rewritten else SIZE_LIMIT_B)
        out_headers: list[tuple[str, str]] = []
        removed = [n for n in FRAME_BLOCKING_HEADERS if n in source and n != "content-security-policy"]
        csp = source.get("content-security-policy")
        if csp is not None and "frame-ancestors" in csp.lower():
            removed.append("content-security-policy: frame-ancestors")
        body = raw
        if encoding and (rewritten or encoding in ("gzip", "x-gzip", "deflate")) and raw:
            body = _decode_body(raw, encoding, REWRITE_SIZE_LIMIT_B if rewritten else SIZE_LIMIT_B)
            encoding = ""
        prefix = ticket_prefix(ticket)
        if rewritten and body:
            text_encoding = _text_encoding(content_type, body)
            try:
                text = body.decode(text_encoding)
            except (UnicodeDecodeError, LookupError):
                text_encoding, text = "latin-1", body.decode("latin-1")
            text = rewrite_css(text, host, prefix) if base_type == CSS_TYPE else rewrite_html(text, host, prefix)
            body = text.encode(text_encoding, errors="replace")
        for name in FORWARDED_HEADERS:
            value = source.get(name)
            # Kodowanie treści zostaje tylko wtedy, gdy proxy nie rozpakowało treści (typy bez przepisywania, np. pliki br).
            if value is None or (name == "content-encoding" and not encoding):
                continue
            out_headers.append((name, value))
        redirect, blocked = None, False
        location = source.get("location")
        if location is not None and 300 <= answer.status < 400:
            redirect = rewrite_location(location, host, prefix, self._ticket_for_host)
            blocked = redirect is None
            if not blocked:
                out_headers.append(("location", redirect))
        if csp is not None:
            cleaned = clean_csp(csp)
            if cleaned:
                out_headers.append(("content-security-policy", cleaned))
        return Response(answer.status, content_type, body, out_headers, int((time.monotonic() - started) * 1000), len(raw), removed, redirect, used,
                        (location[:500] if location else None), blocked)

    def _ticket_for_host(self, host: str) -> str | None:
        try:
            return self.issue(host)[0]
        except ProxyError:
            return None


def browser_headers(response: Response) -> list[tuple[str, str]]:
    """Nagłówki wysyłane przeglądarce: przekazane z serwera docelowego (po obróbce) oraz stałe nagłówki proxy (sandbox, brak odsyłacza i pamięci podręcznej)."""
    result = [("-".join(c.capitalize() for c in n.split("-")), v) for n, v in response.headers if n not in ("content-type", "content-length")]
    result += [
        ("Content-Security-Policy", SANDBOX_CSP), ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
        ("Access-Control-Allow-Origin", "*"), ("Access-Control-Expose-Headers", "X-Frame-Options, Content-Security-Policy"), ("Cross-Origin-Resource-Policy", "cross-origin"),
    ]
    return result


def encode_path(path: str) -> str:
    """Ścieżka z zapytaniem w adresie ramki: znaki spoza ASCII i niedozwolone w ścieżce są kodowane procentowo, istniejące kody zostają."""
    return quote(path, safe="/%?&=+:@!$'()*,;~-._#[]")
