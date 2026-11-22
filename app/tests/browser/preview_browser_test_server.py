# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Serwer próbny strony „Przeglądarka” dla scenariuszy w Chromium (`preview-browser.cjs`).

Uruchamia PRAWDZIWE trasy `/api/preview-browser/*` i proxy (`preview_browser_routes`, `preview_browser_proxy`, `preview_browser_targets`) z fałszywym DNS-em
i połączeniem z lokalnym „serwerem stron” (prod.example.pl, test.example.pl, hp.example.pl za basic-auth, redir.example.pl), bez sesji logowania.
Zrzut wykonuje prawdziwe polecenie zdalne (`flock`, Chrome z katalogu programów nexusa) lokalnie zamiast przez SSH, więc test działa na nexusie.
Pierwszy wiersz wyjścia: `{"port": …, "sites": …, "password": …}`. Sterowanie: `POST /_set?xfo=1` (dokłada `X-Frame-Options: DENY` do każdej odpowiedzi usługi, jak Caddy
przed Diagnostic), `GET /_requests` (żądania, które dotarły do serwera stron: host, ścieżka, czy miały ciasteczko i Authorization).
"""

from __future__ import annotations

import base64
import http.client
import json
import socket
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from danaco_diagnostic import preview_browser_routes as routes
from danaco_diagnostic import preview_browser_screenshot as screenshots
from danaco_diagnostic import preview_browser_targets as targets_module
from danaco_diagnostic.server import Obsluga
from danaco_diagnostic.settings import Sasiad

PASSWORD = "haslo-probne-podgladow-31337"
LOGIN = "danaco-official"
PNG_1X1 = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
REQUESTS: list[dict] = []
FILLER = "x" * 20


def paragraphs(count: int, label: str) -> str:
    return "".join(f"<p>{label} — akapit {i}. {FILLER}</p>" for i in range(1, count + 1))


def page_html(title: str, version: str, count: int) -> str:
    return (f'<!doctype html><html lang="pl"><head><meta charset="utf-8"><title>{title}</title><link rel="stylesheet" href="/s.css"></head><body>'
            f'<h1 id="heading">{title}</h1><p id="version">Wersja {version}</p><a id="next" href="/o-nas">O nas</a> <a id="foreign" href="https://obcy.example.org/x">Obcy</a>'
            f'<img id="logo" src="/logo.png" width="40" height="40" alt="Logo"><div class="long">{paragraphs(count, title)}</div>'
            "<script>document.getElementById('heading').setAttribute('data-js','tak')</script></body></html>")


class SiteServer(BaseHTTPRequestHandler):
    """Strony kilku „witryn” rozpoznawane po nagłówku Host (proxy łączy się z jednym portem, ale z nazwą hosta)."""

    protocol_version = "HTTP/1.0"

    def log_message(self, *_):
        return

    def reply(self, status: int, body: bytes, content_type: str = "text/html; charset=utf-8", extra: list[tuple[str, str]] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in extra or []:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        path = urlsplit(self.path).path
        REQUESTS.append({"host": host, "path": self.path, "cookie": self.headers.get("Cookie") is not None, "auth": self.headers.get("Authorization") is not None,
                         "agent": self.headers.get("User-Agent")})
        blocking = [("X-Frame-Options", "DENY"), ("Content-Security-Policy", "default-src 'self' 'unsafe-inline' data:; frame-ancestors 'none'"), ("Set-Cookie", "sid=abc; Path=/")]
        if host == "hp.example.pl":
            expected = "Basic " + base64.b64encode(f"{LOGIN}:{PASSWORD}".encode()).decode()
            if self.headers.get("Authorization") != expected:
                return self.reply(401, b"Wymagane haslo", "text/plain; charset=utf-8", [("WWW-Authenticate", 'Basic realm="Podglady"')])
            return self.reply(200, page_html("Drukarka HP za hasłem", "hp", 10).encode(), extra=blocking)
        if host == "redir.example.pl":
            target = {"/": "https://prod.example.pl/o-nas", "/zewn": "http://169.254.169.254/latest/meta-data/", "/wew": "/o-nas"}.get(path)
            if target:
                return self.reply(302, b"", extra=[("Location", target)])
            return self.reply(200, page_html("Redir", "r", 3).encode())
        if path == "/s.css":
            return self.reply(200, b"body{font-family:sans-serif;background:#fff url(/tlo.png)} h1{color:#036} .long p{margin:2rem 0}", "text/css; charset=utf-8", blocking[:1])
        if path in ("/logo.png", "/tlo.png"):
            return self.reply(200, PNG_1X1, "image/png")
        if path == "/o-nas":
            return self.reply(200, page_html("O nas — " + host, "o-nas", 5).encode(), extra=blocking)
        if path == "/brak":
            return self.reply(404, page_html("Nie znaleziono", "404", 1).encode())
        if path == "/":
            if host == "prod.example.pl":
                return self.reply(200, page_html("Produkcja danaco-test", "aaaa1111", 60).encode(), extra=blocking)
            if host == "test.example.pl":
                return self.reply(200, page_html("Kandydat bbbb2222", "bbbb2222", 90).encode(), extra=blocking)
        self.reply(404, b"Nie ma", "text/plain; charset=utf-8")


class LocalConnection(http.client.HTTPConnection):
    """Połączenie z logiczną nazwą hosta (nagłówek Host), ale z lokalnym serwerem stron."""

    site_port = 0

    def connect(self) -> None:
        self.sock = socket.create_connection(("127.0.0.1", self.site_port), timeout=self.timeout)


def build_targets(directory: Path) -> targets_module.Targets:
    def site(host, project, environment, auth="none", credential=None, target="proxy"):
        return targets_module.Site(host, "danaco-server", project, environment, auth, credential, target, "test.caddy")
    sites = [site("prod.example.pl", "danaco-test", "production"), site("test.example.pl", "danaco-test", "staging"), site("hp.example.pl", None, "other", "basic", "previews"),
             site("redir.example.pl", None, "other", "none", None, "redirect")]
    projects = [
        {"project": "danaco-test", "component": None, "production": "2026-10-01-aaaa1111", "staging": "2026-10-05-bbbb2222", "releases_count": 4, "releases": [
            {"id": "2026-10-01-aaaa1111", "version": "aaaa1111", "commit": "a" * 40, "state": "production", "date": "2026-10-01T10:00:00Z", "production_since": "2026-10-01T10:05:00Z"},
            {"id": "2026-10-05-bbbb2222", "version": "bbbb2222", "commit": "b" * 40, "state": "staging", "date": "2026-10-05T10:00:00Z", "production_since": None},
            {"id": "2026-10-06-cccc3333", "version": "cccc3333", "commit": "c" * 40, "state": "candidate", "date": "2026-10-06T09:00:00Z", "production_since": None},
            {"id": "2026-09-30-0000aaaa", "version": "0000aaaa", "commit": "0" * 40, "state": "failed", "date": "2026-09-30T09:00:00Z", "production_since": None}]},
        {"project": "danaco-poisoned", "component": None, "production": None, "staging": None, "releases_count": 1, "releases": [
            {"id": "x1", "version": "<img src=x onerror=window.__xss=1>", "commit": None, "state": "released", "date": "2026-10-02T10:00:00Z", "production_since": None}]},
    ]
    return targets_module.Targets(sites, targets_module.add_addresses(projects, sites, directory / "previews"), [], time.time())


class TestHandler(Obsluga):
    """Prawdziwa obsługa API usługi bez logowania (sesja zawsze ważna, rola właściciela) i z opcjonalnym `X-Frame-Options` jak z Caddy przed usługą."""

    def _wymagaj_sesji(self, aktywnosc: bool) -> None:
        return

    def _klucz_sesji(self):
        return "sesja-probna"

    def _wyslij(self, status, tresc, typ="application/json; charset=utf-8", dodatkowe=None, cors=True):
        everything = list(dodatkowe or [])
        if getattr(self.server, "xfo", False):
            everything.append(("X-Frame-Options", "DENY"))
        super()._wyslij(status, tresc, typ, everything, cors)

    def _obsluz(self) -> None:
        address = urlsplit(self.path)
        if address.path == "/_set" and self.command == "POST":
            self.server.xfo = parse_qs(address.query).get("xfo", ["0"])[0] == "1"
            return self._json({"ok": True, "xfo": self.server.xfo}, cors=False)
        if address.path == "/_requests":
            return self._json({"ok": True, "requests": REQUESTS}, cors=False)
        if address.path == "/api/zdrowie":
            return self._json({"ok": True}, cors=False)
        super()._obsluz()


def run_locally(argv, **named):
    """Zamiast `ssh … nexus <polecenie>`: to samo polecenie zdalne w lokalnej powłoce (testy działają na nexusie)."""
    return subprocess.run(["sh", "-c", argv[-1]], capture_output=True, timeout=named.get("timeout"), stdin=subprocess.DEVNULL, check=False)


def main() -> None:
    directory = Path(tempfile.mkdtemp(prefix="dpb-test-"))
    (directory / "password").write_text(f"{LOGIN}:{PASSWORD}\n", encoding="utf-8")
    sites_server = ThreadingHTTPServer(("127.0.0.1", 0), SiteServer)
    LocalConnection.site_port = sites_server.server_address[1]
    threading.Thread(target=sites_server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    hosts = ("prod.example.pl", "test.example.pl", "hp.example.pl", "redir.example.pl")

    def resolve(host, port, type=0):  # noqa: A002
        if host not in hosts:
            raise socket.gaierror(-2, "nieznany")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    targets = build_targets(directory)
    state = routes.State(lambda: targets, {"previews": directory / "password"}, resolver=resolve, connect=lambda host, ip, limit: LocalConnection(host, 80, timeout=limit))
    routes._state = state
    routes.dziennik = SimpleNamespace(info=lambda text: None)
    settings = SimpleNamespace(serwer="danaco-server", adresy_strony=(), adres_publiczny=None, nasluch=("127.0.0.1",), port=0, strony=SimpleNamespace(pliki_caddy=()),
                               sasiad=lambda name: Sasiad("danaco-nexus", (), "danaco-nexus", "danaco-diagnostic-remote"))
    service = SimpleNamespace(ustawienia=settings, uwierzytelnianie=SimpleNamespace(rola_sesji=lambda key: "wlasciciel"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
    server.usluga, server.przez_caddy, server.xfo = service, False, False
    port = server.server_address[1]
    settings.port = port
    take = screenshots.take_screenshot
    patches = [mock.patch.object(screenshots, "diagnostic_base_url", lambda s: f"http://127.0.0.1:{port}"), mock.patch.object(screenshots, "take_screenshot", lambda p, u, w, run=None: take(p, u, w, run_locally))]
    for patch in patches:
        patch.start()
    print(json.dumps({"port": port, "sites": sites_server.server_address[1], "password": PASSWORD}), flush=True)
    server.serve_forever(poll_interval=0.05)


if __name__ == "__main__":
    main()
