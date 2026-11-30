# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy API strony „Przeglądarka” (jeden wpis w `server.py`: `**preview_browser_routes.routes(self)` i `prefix_route`). Tylko administrator (właściciel).

  GET  /api/preview-browser/targets            projekty z produkcją, stagingiem i kandydatami oraz pozostałe witryny (Caddy obu serwerów)
  POST /api/preview-browser/ticket             {"url"} → bilet podglądu i ścieżka ramki; host musi być na liście dozwolonych
  POST /api/preview-browser/probe              {"url"} → kod odpowiedzi, czas, rozmiar i zdjęte nagłówki blokujące ramkę (jedno pobranie przez proxy)
  POST /api/preview-browser/screenshot         {"url", "width": 400|1366} → zrzut strony z przeglądarki bezgłowej na nexusie (PNG jako data:)
  GET  /api/preview-browser/frame/<bilet>/<ścieżka>[?zapytanie]   treść strony przez proxy (uwierzytelnia bilet w adresie, bez nagłówka Authorization,
                                               bo ramka nie może go wysłać); `__dpb/sync.js` i `__dpb/ping` to zasoby proxy

Żadna z tras nie zmienia stanu serwera ani drugiego serwera; wpisy w dzienniku akcji zawierają host, nigdy bilet, ścieżkę, zapytanie ani poświadczenia.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from functools import partial
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import preview_browser_proxy as proxy
from . import preview_browser_screenshot as screenshots
from . import preview_browser_targets as targets_module
from .log import dziennik
from .context import iso
from .authentication import ROLA_DOWODY, BladAkcji

CREDENTIALS_FILE = Path("/etc/danaco/secrets/danaco-official/previews-basic-auth")
CREDENTIAL_FILES = {"previews": CREDENTIALS_FILE}
CREDENTIALS_TTL_S = 60.0
MAX_URL = 2048


class State:
    """Stan procesu usługi: klucz podpisu biletów (nowy przy każdym starcie, więc bilety nie przeżywają restartu), proxy i pamięć poświadczeń."""

    def __init__(self, targets: Callable[[], targets_module.Targets], credential_files: dict[str, Path] | None = None, **proxy_arguments: Any) -> None:
        self.key = os.urandom(32)
        self.targets = targets
        self._files = credential_files or CREDENTIAL_FILES
        self._memory: dict[str, tuple[float, tuple[str, str] | None]] = {}
        self._lock = threading.Lock()
        self.proxy = proxy.Proxy(lambda: targets().hosts(), self.credentials, self.key, **proxy_arguments)

    def credentials(self, name: str) -> tuple[str, str] | None:
        """Login i hasło z pliku sekretu (`login:hasło`, plik 0600 czytany przez usługę); wynik pamiętany krótko, wartości nigdzie nie są zapisywane ani logowane."""
        now = time.monotonic()
        with self._lock:
            entry = self._memory.get(name)
            if entry is not None and now - entry[0] < CREDENTIALS_TTL_S:
                return entry[1]
        value: tuple[str, str] | None = None
        path = self._files.get(name)
        if path is not None:
            try:
                text = path.read_text(encoding="utf-8").strip()
            except (OSError, UnicodeDecodeError):
                text = ""
            login, colon, password = text.partition(":")
            if colon and login and password and "\n" not in text:
                value = (login, password)
        with self._lock:
            self._memory[name] = (now, value)
        return value

    def credentials_available(self, name: str) -> bool:
        return self.credentials(name) is not None


_state: State | None = None
_state_lock = threading.Lock()


def process_state(handler: Any) -> State:
    global _state
    with _state_lock:
        if _state is None:
            settings = handler.usluga.ustawienia
            peer = "danaco-nexus" if settings.serwer == "danaco-server" else None
            _state = State(lambda: targets_module.cached_targets(server=settings.serwer, caddy_files=list(settings.strony.pliki_caddy), peer=peer))
        return _state


def _require_administrator(handler: Any, activity: bool) -> None:
    handler._wymagaj_sesji(aktywnosc=activity)
    if handler.usluga.uwierzytelnianie.rola_sesji(handler._klucz_sesji()) == ROLA_DOWODY:
        raise BladAkcji("brak-dostepu", "Przeglądarka jest dostępna tylko dla administratora.")


def _action_error(error: Exception) -> BladAkcji:
    if isinstance(error, (proxy.ProxyError, screenshots.ScreenshotError)):
        return BladAkcji(error.code, error.message)
    raise error


def _address_from_request(request: dict[str, Any]) -> tuple[str, str, str]:
    url = request.get("url")
    if not isinstance(url, str) or not url or len(url) > MAX_URL:
        raise BladAkcji("adres-niepoprawny", "Podaj adres strony (https://…).")
    parts = targets_module.split_address(url)
    if parts is None:
        raise BladAkcji("adres-niepoprawny", "Adres musi zaczynać się od https://, mieć nazwę hosta i nie zawierać danych logowania ani nietypowego portu.")
    return parts


def _log(handler: Any, action: str, host: str, result: str) -> None:
    """Wiersz dziennika usługi (nie dziennika napraw: odczyt podglądu niczego nie zmienia): operacja, źródło, host i wynik — bez biletu, ścieżki i poświadczeń."""
    dziennik.info(f"{action} zrodlo={handler.zrodlo()} host={host} wynik={result}")


def _targets(handler: Any) -> None:
    _require_administrator(handler, activity=False)
    state = process_state(handler)
    data = state.targets().as_data()
    handler._json({"ok": True, **data, "server": handler.usluga.ustawienia.serwer, "frame": {"prefix": proxy.FRAME_PREFIX, "ttl_s": proxy.TICKET_TTL_S},
                   "credentials": {name: state.credentials_available(name) for name in CREDENTIAL_FILES}})


def _ticket(handler: Any) -> None:
    request = handler._zadanie_akcji("preview-browser")
    _require_administrator(handler, activity=True)
    _, host, path = _address_from_request(request)
    state = process_state(handler)
    try:
        site = state.proxy.site(host)
        ticket, expires = state.proxy.issue(host)
    except proxy.ProxyError as error:
        _log(handler, "preview-browser-ticket", host, "odmowa:" + error.code)
        raise _action_error(error) from None
    _log(handler, "preview-browser-ticket", host, "ok")
    handler._json({
        "ok": True, "ticket": ticket, "host": host, "url": f"https://{host}{path}", "frame_path": proxy.FRAME_PREFIX + ticket + proxy.encode_path(path),
        "valid_until": iso(expires), "auth": site.auth, "credentials": bool(site.credential and state.credentials_available(site.credential)),
    })


def probe_data(response: proxy.Response, host: str) -> dict[str, Any]:
    return {"status": response.status, "elapsed_ms": response.elapsed_ms, "size_b": response.size_b, "type": response.content_type.split(";")[0].strip(),
            "removed_headers": response.removed_headers, "redirect_blocked": response.redirect_blocked, "credentials_used": response.auth_used, "host": host,
            "redirect": (response.location if response.status in (301, 302, 303, 307, 308) else None)}


def _probe(handler: Any) -> None:
    request = handler._zadanie_akcji("preview-browser")
    _require_administrator(handler, activity=False)
    _, host, path = _address_from_request(request)
    try:
        response = process_state(handler).proxy.fetch_url(host, path)
    except proxy.ProxyError as error:
        _log(handler, "preview-browser-probe", host, "odmowa:" + error.code)
        raise _action_error(error) from None
    _log(handler, "preview-browser-probe", host, f"http-{response.status}")
    handler._json({"ok": True, **probe_data(response, host)})


def _screenshot(handler: Any) -> None:
    request = handler._zadanie_akcji("preview-browser")
    _require_administrator(handler, activity=True)
    _, host, path = _address_from_request(request)
    width = request.get("width")
    if isinstance(width, bool) or width not in screenshots.WIDTHS:
        raise BladAkcji("dane-niepoprawne", "Szerokość zrzutu to 400 albo 1366 px.")
    settings = handler.usluga.ustawienia
    peer = screenshots.peer_with_browser(settings)
    base = screenshots.diagnostic_base_url(settings)
    if peer is None or base is None:
        raise BladAkcji("brak-agenta", "Zrzut wymaga przeglądarki na danaco-nexus: serwer nie ma skonfigurowanego sąsiada z dostępem SSH albo adresu usługi dla nexusa.")
    state = process_state(handler)
    try:
        ticket, _ = state.proxy.issue(host, proxy.SCREENSHOT_TICKET_TTL_S)
        probe = probe_data(state.proxy.fetch_url(host, path), host)
        shot = screenshots.take_screenshot(peer, base + proxy.FRAME_PREFIX + ticket + proxy.encode_path(path), width)
    except (proxy.ProxyError, screenshots.ScreenshotError) as error:
        _log(handler, "preview-browser-screenshot", host, "odmowa:" + error.code)
        raise _action_error(error) from None
    _log(handler, "preview-browser-screenshot", host, "ok")
    handler._json({"ok": True, **shot.as_data(), "probe": probe, "taken_at": iso(time.time()), "server": peer.serwer})


# --- ramka -----------------------------------------------------------------------------------------------------------

def _error_response(handler: Any, error: proxy.ProxyError) -> None:
    status = HTTPStatus(error.status) if error.status in HTTPStatus._value2member_map_ else HTTPStatus.BAD_GATEWAY
    title = {410: "Bilet podglądu wygasł", 409: "Adres niedozwolony", 405: "Niedozwolona metoda"}.get(error.status, "Nie udało się pobrać podglądu")
    handler._wyslij(status, proxy.error_page(error.status, title, error.message), "text/html; charset=utf-8", [
        ("Content-Security-Policy", proxy.SANDBOX_CSP), ("Access-Control-Allow-Origin", "*")], cors=False)


def _frame(handler: Any, after_prefix: str) -> None:
    state = process_state(handler)
    ticket, _, rest = after_prefix.partition("/")
    try:
        if rest.startswith(proxy.INTERNAL_PATH) and rest[len(proxy.INTERNAL_PATH):].split("?")[0] in ("sync.js", "ping"):
            state.proxy.host_from_ticket(ticket)
            name = rest[len(proxy.INTERNAL_PATH):].split("?")[0]
            headers = [("Content-Security-Policy", proxy.SANDBOX_CSP), ("Access-Control-Allow-Origin", "*"), ("Access-Control-Expose-Headers", "X-Frame-Options, Content-Security-Policy")]
            if name == "ping":
                handler._wyslij(HTTPStatus.OK, b"ok", "text/plain; charset=utf-8", headers, cors=False)
            else:
                handler._wyslij(HTTPStatus.OK, proxy.sync_script(proxy.ticket_prefix(ticket)).encode("utf-8"), "text/javascript; charset=utf-8", headers, cors=False)
            return
        client_headers = {n: handler.headers.get(n) for n in ("Accept", "Accept-Language") if handler.headers.get(n)}
        response = state.proxy.fetch(ticket, "/" + rest, handler.command, client_headers)
    except proxy.ProxyError as error:
        _error_response(handler, error)
        return
    if response.redirect_blocked:
        _error_response(handler, proxy.ProxyError("cel-niedozwolony", "Strona przekierowuje poza listę dozwolonych adresów Danaco; proxy nie podąży za tym przekierowaniem.", 409))
        return
    handler._wyslij(response.status, response.body, response.content_type, proxy.browser_headers(response), cors=False)


def prefix_route(handler: Any, method: str, path: str) -> Callable[[], None] | None:
    """Trasa z końcówką w ścieżce (`/api/preview-browser/frame/<bilet>/…`): ramka nie wysyła nagłówka Authorization, więc uwierzytelnia ją bilet w adresie.
    Przyjmuje GET (inne metody dostają stronę błędu 405 z proxy)."""
    if not path.startswith(proxy.FRAME_PREFIX) or method not in ("GET", "POST"):
        return None
    query = urlsplit(handler.path).query
    return partial(_frame, handler, path[len(proxy.FRAME_PREFIX):] + ("?" + query if query else ""))


def routes(handler: Any) -> dict[tuple[str, str], Callable[[], None]]:
    return {
        ("GET", "/api/preview-browser/targets"): partial(_targets, handler),
        ("POST", "/api/preview-browser/ticket"): partial(_ticket, handler),
        ("POST", "/api/preview-browser/probe"): partial(_probe, handler),
        ("POST", "/api/preview-browser/screenshot"): partial(_screenshot, handler),
    }
