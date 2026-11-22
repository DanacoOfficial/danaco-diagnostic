# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy `/api/preview-browser/*` przez prawdziwy serwer HTTP usługi: sesja i rola, bilet, ramka z proxy (nagłówki, przepisywanie, odmowy), sonda, zrzut
(z podmienionym uruchomieniem SSH), brak ujawnienia hasła basic-auth w odpowiedziach i dzienniku."""

import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

from danaco_diagnostic import preview_browser_proxy as p
from danaco_diagnostic import preview_browser_routes as r
from danaco_diagnostic import preview_browser_screenshot as screenshots
from danaco_diagnostic import preview_browser_targets as t
from danaco_diagnostic.settings import Sasiad

from .test_preview_browser_proxy import FakeAnswer, FakeConnection, fake_dns
from .test_server import PodstawaSerwera

PASSWORD = "sekretne-haslo-podgladow-77421"
CADDY = """
test.example.pl {
	log {
		output file /srv/logs/danaco-grupa/staging/caddy/a.log
	}
	file_server
}
www.example.pl {
	log {
		output file /srv/logs/danaco-grupa/production/caddy/a.log
	}
	file_server
}
previews.example.pl {
	basic_auth {
		danaco-official {$DANACO_CADDY_PREVIEWS_HASH:abc}
	}
	file_server
}
"""


def png(width: int = 400, height: int = 800) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IEND", b"")


class PreviewBrowserBase(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        directory = Path(self.tmp.name)
        (directory / "Caddyfile").write_text(CADDY, encoding="utf-8")
        (directory / "password").write_text("danaco-official:" + PASSWORD + "\n", encoding="utf-8")
        journal = mock.patch("danaco_diagnostic.preview_browser_routes.dziennik", mock.Mock(info=lambda text: self.wpisy.append((0, text))))
        journal.start()
        self.addCleanup(journal.stop)
        self.dns = {"test.example.pl": ["93.184.216.10"], "www.example.pl": ["93.184.216.11"], "previews.example.pl": ["93.184.216.12"]}
        self.requests: list[dict] = []
        self.answer = FakeAnswer(200, [("Content-Type", "text/html"), ("X-Frame-Options", "DENY"), ("Set-Cookie", "a=b")], b'<html><head></head><body><a href="/x">x</a></body></html>')
        targets = lambda: t.collect_targets(server="danaco-server", caddy_files=[directory / "Caddyfile"], projects_root=directory / "projects", previews_dir=directory / "p", peer=None)  # noqa: E731
        state = r.State(targets, {"previews": directory / "password"}, resolver=fake_dns(self.dns), connect=lambda host, ip, limit: FakeConnection(self.requests, self.answer, host, ip))
        patch = mock.patch.object(r, "_state", state)
        patch.start()
        self.addCleanup(patch.stop)
        self.state = state
        self.headers = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def ticket(self, url: str = "https://test.example.pl/") -> dict:
        status, _, data = self.json("POST", "/api/preview-browser/ticket", {"url": url}, self.headers)
        self.assertEqual((status, data.get("ok")), (200, True), data)
        return data


class TestRoutes(PreviewBrowserBase):
    def test_every_route_requires_a_session(self) -> None:
        status, _, data = self.json("GET", "/api/preview-browser/targets", naglowki={"Origin": "null"})
        self.assertEqual((status, data["kod"]), (401, "sesja-wygasla"))
        for path in ("ticket", "probe", "screenshot"):
            with self.subTest(path=path):
                status, _, data = self.json("POST", "/api/preview-browser/" + path, {"url": "https://test.example.pl/"}, {"Origin": "null"})
                self.assertEqual((status, data["kod"]), (401, "sesja-wygasla"))
        self.assertEqual(self.requests, [])

    def test_trial_account_has_no_access(self) -> None:
        headers = {"Origin": "null", "Authorization": "Bearer " + self.uw.wydaj_konto_probne()}
        status, _, data = self.json("GET", "/api/preview-browser/targets", naglowki=headers)
        self.assertEqual((status, data["kod"]), (403, "brak-dostepu"))
        status, _, data = self.json("POST", "/api/preview-browser/ticket", {"url": "https://test.example.pl/"}, headers)
        self.assertEqual((status, data["kod"]), (403, "brak-dostepu"))

    def test_targets_have_projects_and_sites_but_not_the_password(self) -> None:
        status, _, content = self.zapytanie("GET", "/api/preview-browser/targets", naglowki=self.headers)
        self.assertEqual(status, 200)
        data = json.loads(content)
        self.assertEqual(data["credentials"], {"previews": True})
        self.assertEqual({s["host"] for s in data["sites"]}, {"test.example.pl", "www.example.pl", "previews.example.pl"})
        self.assertEqual(data["frame"]["prefix"], p.FRAME_PREFIX)
        self.assertNotIn(PASSWORD.encode(), content)

    def test_ticket_for_an_allowed_host_and_refusals_for_others(self) -> None:
        data = self.ticket("https://test.example.pl/a/b?x=1")
        self.assertTrue(data["frame_path"].startswith(p.FRAME_PREFIX + data["ticket"] + "/a/b?x=1"))
        self.assertEqual((data["host"], data["auth"], data["credentials"]), ("test.example.pl", "none", False))
        self.assertEqual(self.ticket("https://previews.example.pl/")["credentials"], True)
        for url, code in (("https://obcy.example.org/", "cel-niedozwolony"), ("https://127.0.0.1/", "adres-niepoprawny"), ("http://169.254.169.254/", "adres-niepoprawny"),
                          ("file:///etc/passwd", "adres-niepoprawny"), ("", "adres-niepoprawny"), ("https://u:p@test.example.pl/", "adres-niepoprawny"), ("https://test.example.pl:8443/", "adres-niepoprawny")):
            with self.subTest(url=url):
                status, _, data = self.json("POST", "/api/preview-browser/ticket", {"url": url}, self.headers)
                self.assertEqual(data["kod"], code)
                self.assertIn(status, (400, 409))
        status, _, data = self.json("POST", "/api/preview-browser/ticket", {"url": 5}, self.headers)
        self.assertEqual((status, data["kod"]), (400, "adres-niepoprawny"))

    def test_frame_removes_frame_blocking_and_rewrites_addresses(self) -> None:
        data = self.ticket()
        status, headers, content = self.zapytanie("GET", data["frame_path"] + "strona?q=1")
        self.assertEqual(status, 200)
        self.assertNotIn("x-frame-options", headers)
        self.assertNotIn("set-cookie", headers)
        self.assertTrue(headers["content-security-policy"].startswith("sandbox allow-scripts"))
        self.assertNotIn("allow-same-origin", headers["content-security-policy"])
        self.assertEqual(headers["access-control-allow-origin"], "*")
        self.assertIn((p.FRAME_PREFIX + data["ticket"] + "/x").encode(), content)
        self.assertEqual(self.requests[-1]["target"], "/strona?q=1")

    def test_frame_needs_no_session_header_but_needs_a_ticket(self) -> None:
        data = self.ticket()
        self.assertEqual(self.zapytanie("GET", data["frame_path"])[0], 200)
        for bad in (p.FRAME_PREFIX + "zly/", p.FRAME_PREFIX + data["ticket"][:-3] + "AAA/", p.FRAME_PREFIX):
            with self.subTest(bad=bad[-20:]):
                status, headers, content = self.zapytanie("GET", bad)
                self.assertIn(status, (410, 404), content)
                self.assertTrue(headers.get("content-security-policy", "").startswith("sandbox") or status == 404)
        self.assertEqual(len(self.requests), 1)

    def test_frame_refuses_other_methods(self) -> None:
        data = self.ticket()
        status, headers, _ = self.zapytanie("POST", data["frame_path"], {"a": 1})
        self.assertEqual(status, 405)
        self.assertIn("text/html", headers["content-type"])
        self.assertEqual(self.requests, [])

    def test_frame_does_not_change_the_host(self) -> None:
        data = self.ticket()
        prefix = p.FRAME_PREFIX + data["ticket"]
        for path in ("//obcy.example.org/x", "/../../etc/passwd", "/%2e%2e/x", "/@obcy.example.org/", "/http://127.0.0.1/"):
            with self.subTest(path=path):
                self.zapytanie("GET", prefix + path)
        self.assertTrue(all(request["host"] == "test.example.pl" for request in self.requests))

    def test_redirect_outside_the_list_is_an_error_page(self) -> None:
        self.answer = FakeAnswer(302, [("Content-Type", "text/html"), ("Location", "http://169.254.169.254/latest/meta-data/")], b"")
        status, headers, content = self.zapytanie("GET", self.ticket()["frame_path"])
        self.assertEqual(status, 409)
        self.assertNotIn("location", headers)
        self.assertNotIn(b"169.254.169.254", content)

    def test_redirect_to_the_same_host_returns_through_the_proxy(self) -> None:
        data = self.ticket()
        self.answer = FakeAnswer(301, [("Content-Type", "text/html"), ("Location", "https://test.example.pl/nowy")], b"")
        status, headers, _ = self.zapytanie("GET", data["frame_path"])
        self.assertEqual((status, headers["location"]), (301, p.FRAME_PREFIX + data["ticket"] + "/nowy"))

    def test_internal_proxy_resources(self) -> None:
        data = self.ticket()
        prefix = p.FRAME_PREFIX + data["ticket"] + "/"
        status, headers, content = self.zapytanie("GET", prefix + "__dpb/sync.js")
        self.assertEqual(status, 200)
        self.assertIn("text/javascript", headers["content-type"])
        self.assertIn(prefix.encode(), content)
        status, headers, _ = self.zapytanie("GET", prefix + "__dpb/ping")
        self.assertEqual((status, headers["access-control-expose-headers"]), (200, "X-Frame-Options, Content-Security-Policy"))
        self.assertEqual(self.requests, [], "zasoby proxy nie idą do serwera docelowego")

    def test_probe_reports_status_time_and_removed_headers(self) -> None:
        status, _, data = self.json("POST", "/api/preview-browser/probe", {"url": "https://test.example.pl/x"}, self.headers)
        self.assertEqual((status, data["ok"], data["status"], data["host"]), (200, True, 200, "test.example.pl"))
        self.assertEqual(data["removed_headers"], ["x-frame-options"])
        self.assertIsInstance(data["elapsed_ms"], int)
        self.assertEqual(data["type"], "text/html")
        status, _, data = self.json("POST", "/api/preview-browser/probe", {"url": "https://obcy.example.org/"}, self.headers)
        self.assertEqual((status, data["kod"]), (409, "cel-niedozwolony"))

    def test_credentials_for_previews_are_added_but_do_not_leak(self) -> None:
        self.answer = FakeAnswer(200, [("Content-Type", "text/html")], b"<html><head></head><body>podglad</body></html>")
        data = self.ticket("https://previews.example.pl/danaco-grupa/")
        status, headers, content = self.zapytanie("GET", data["frame_path"])
        self.assertEqual(status, 200)
        self.assertTrue(self.requests[-1]["headers"]["Authorization"].startswith("Basic "))
        status, _, probe = self.zapytanie("POST", "/api/preview-browser/probe", {"url": "https://previews.example.pl/"}, self.headers)
        everything = content + probe + json.dumps(data).encode() + repr(headers).encode()
        self.assertNotIn(PASSWORD.encode(), everything)
        self.assertNotIn(b"Basic ", everything)
        self.assertFalse(any(PASSWORD in text or "Basic " in text or data["ticket"] in text for _, text in self.wpisy), self.wpisy)

    def test_journal_entries_have_host_and_result_but_no_ticket_or_path(self) -> None:
        data = self.ticket("https://test.example.pl/tajna/sciezka?token=abc")
        entry = " ".join(text for _, text in self.wpisy)
        self.assertIn("preview-browser-ticket", entry)
        self.assertIn("host=test.example.pl", entry)
        for forbidden in (data["ticket"], "tajna", "token=abc"):
            self.assertNotIn(forbidden, entry)

    def test_screenshot_builds_a_proxy_address_and_returns_the_image(self) -> None:
        peer = Sasiad("danaco-nexus", ("http://10.77.0.2:9180",), "danaco-nexus", "danaco-diagnostic-remote")
        shot = screenshots.Screenshot(png(400, 800), 400, 800, 1234)
        with mock.patch.object(screenshots, "peer_with_browser", return_value=peer), mock.patch.object(screenshots, "diagnostic_base_url", return_value="http://10.77.0.1:9180"), \
                mock.patch.object(screenshots, "take_screenshot", return_value=shot) as take:
            status, _, data = self.json("POST", "/api/preview-browser/screenshot", {"url": "https://test.example.pl/x", "width": 400}, self.headers)
        self.assertEqual((status, data["ok"], data["width"], data["height"]), (200, True, 400, 800))
        self.assertTrue(data["image"].startswith("data:image/png;base64,"))
        self.assertEqual(data["probe"]["status"], 200)
        address = take.call_args.args[1]
        self.assertTrue(address.startswith("http://10.77.0.1:9180" + p.FRAME_PREFIX) and address.endswith("/x"))
        self.assertNotIn("test.example.pl", address)
        ticket = address[len("http://10.77.0.1:9180" + p.FRAME_PREFIX):].split("/")[0]
        self.assertEqual(self.state.proxy.host_from_ticket(ticket), "test.example.pl")

    def test_screenshot_refuses_bad_width_and_missing_peer(self) -> None:
        for width in (500, 0, "400", None, True, 99999):
            with self.subTest(width=width):
                status, _, data = self.json("POST", "/api/preview-browser/screenshot", {"url": "https://test.example.pl/", "width": width}, self.headers)
                self.assertEqual((status, data["kod"]), (400, "dane-niepoprawne"))
        status, _, data = self.json("POST", "/api/preview-browser/screenshot", {"url": "https://test.example.pl/", "width": 1366}, self.headers)
        self.assertEqual((status, data["kod"]), (503, "brak-agenta"))

    def test_screenshot_passes_browser_errors_from_nexus(self) -> None:
        peer = Sasiad("danaco-nexus", (), "danaco-nexus", "danaco-diagnostic-remote")
        with mock.patch.object(screenshots, "peer_with_browser", return_value=peer), mock.patch.object(screenshots, "diagnostic_base_url", return_value="http://10.77.0.1:9180"), \
                mock.patch.object(screenshots, "take_screenshot", side_effect=screenshots.ScreenshotError("limit-czasu", "Zrzut strony przekroczył limit czasu.")):
            status, _, data = self.json("POST", "/api/preview-browser/screenshot", {"url": "https://test.example.pl/", "width": 1366}, self.headers)
        self.assertEqual((status, data["kod"]), (504, "limit-czasu"))


class TestCredentials(unittest.TestCase):
    def test_reading_the_login_password_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "password"
            empty = lambda: t.Targets([], [], [], 0.0)  # noqa: E731
            state = r.State(empty, {"previews": file})
            self.assertIsNone(state.credentials("previews"), "brak pliku")
            self.assertIsNone(state.credentials("inne"))
            file.write_text("login:ha:slo\n", encoding="utf-8")
            self.assertEqual(r.State(empty, {"previews": file}).credentials("previews"), ("login", "ha:slo"))
            for bad in ("", "bez-dwukropka", ":haslo", "login:", "a:b\nc:d"):
                file.write_text(bad, encoding="utf-8")
                self.assertIsNone(r.State(empty, {"previews": file}).credentials("previews"), bad)

    def test_value_is_remembered_briefly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "password"
            file.write_text("a:b", encoding="utf-8")
            state = r.State(lambda: t.Targets([], [], [], 0.0), {"previews": file})
            self.assertEqual(state.credentials("previews"), ("a", "b"))
            file.write_text("c:d", encoding="utf-8")
            self.assertEqual(state.credentials("previews"), ("a", "b"))
            with mock.patch.object(r.time, "monotonic", return_value=r.time.monotonic() + r.CREDENTIALS_TTL_S + 1):
                self.assertEqual(state.credentials("previews"), ("c", "d"))


if __name__ == "__main__":
    unittest.main()
