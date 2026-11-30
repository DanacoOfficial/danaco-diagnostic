# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Proxy podglądu strony „Przeglądarka”: bilety, lista dozwolonych hostów, SSRF (DNS, adresy niepubliczne, przekierowania), nagłówki
(usunięcie blokady ramki tylko w odpowiedzi proxy, brak ciasteczek), basic-auth dokładany po stronie serwera bez ujawnienia, przepisywanie
adresów, limity rozmiaru i czasu."""

import gzip
import socket
import unittest
from dataclasses import dataclass
from typing import Any
from unittest import mock

from danaco_diagnostic import preview_browser_proxy as p

KEY = b"k" * 32


@dataclass
class FakeSite:
    host: str
    auth: str = "none"
    credential: str | None = None


class FakeAnswer:
    def __init__(self, status: int, headers: list[tuple[str, str]], body: bytes) -> None:
        self.status = status
        self._headers = headers
        self._body = body
        self._position = 0

    def getheaders(self) -> list[tuple[str, str]]:
        return self._headers

    def read(self, size: int = -1) -> bytes:
        chunk = self._body[self._position:self._position + size] if size >= 0 else self._body[self._position:]
        self._position += len(chunk)
        return chunk


class FakeConnection:
    def __init__(self, log: list[dict[str, Any]], answer: FakeAnswer | Exception, host: str, ip: str) -> None:
        self.log, self.answer, self.host, self.ip = log, answer, host, ip

    def request(self, method: str, target: str, headers: dict[str, str]) -> None:
        self.log.append({"method": method, "target": target, "headers": dict(headers), "host": self.host, "ip": self.ip})

    def getresponse(self) -> FakeAnswer:
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def close(self) -> None:
        return


def fake_dns(mapping: dict[str, list[str]]):
    def resolve(host: str, port: int, type: int = 0):  # noqa: A002 — nazwa jak w socket.getaddrinfo
        if host not in mapping:
            raise socket.gaierror(-2, "nieznany")
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in mapping[host]]
    return resolve


class ProxyBase(unittest.TestCase):
    PASSWORD = "tajne-haslo-proxy-9231"

    def setUp(self) -> None:
        self.now = [1_000_000.0]
        self.requests: list[dict[str, Any]] = []
        self.answer: FakeAnswer | Exception = FakeAnswer(200, [("Content-Type", "text/plain")], b"ok")
        self.dns = {"test.example.pl": ["93.184.216.10"], "previews.example.pl": ["93.184.216.11"], "prod.example.pl": ["93.184.216.12"], "no-password.example.pl": ["93.184.216.13"]}
        self.sites = {"test.example.pl": FakeSite("test.example.pl"), "prod.example.pl": FakeSite("prod.example.pl"),
                      "previews.example.pl": FakeSite("previews.example.pl", "basic", "previews"), "no-password.example.pl": FakeSite("no-password.example.pl", "basic", None)}
        self.proxy = p.Proxy(lambda: self.sites, lambda name: ("danaco-official", self.PASSWORD) if name == "previews" else None, KEY,
                             resolver=fake_dns(self.dns), connect=lambda host, ip, limit: FakeConnection(self.requests, self.answer, host, ip), clock=lambda: self.now[0])

    def ticket(self, host: str = "test.example.pl") -> str:
        return self.proxy.issue(host)[0]


class TestTickets(ProxyBase):
    def test_ticket_works_for_its_host_and_time(self) -> None:
        ticket = self.ticket()
        self.assertEqual(self.proxy.host_from_ticket(ticket), "test.example.pl")
        self.now[0] += p.TICKET_TTL_S + 1
        with self.assertRaises(p.ProxyError) as error:
            self.proxy.host_from_ticket(ticket)
        self.assertEqual((error.exception.code, error.exception.status), ("bilet-niewazny", 410))

    def test_forged_and_damaged_tickets_are_refused(self) -> None:
        ticket = self.ticket()
        payload, signature = ticket.split(".")
        foreign, _ = p.issue_ticket(b"x" * 32, "prod.example.pl", self.now[0])
        for bad in (payload + "." + signature[:-2] + "AA", foreign, payload, "", "a.b", ticket + "x", payload + "." + "A" * 43, "../../etc/passwd"):
            with self.subTest(bad=bad[:30]), self.assertRaises(p.ProxyError):
                self.proxy.host_from_ticket(bad)

    def test_swapping_the_payload_without_signature_fails(self) -> None:
        other, _ = p.issue_ticket(KEY, "prod.example.pl", self.now[0])
        signature = self.ticket().split(".")[1]
        with self.assertRaises(p.ProxyError):
            self.proxy.host_from_ticket(other.split(".")[0] + "." + signature)

    def test_host_outside_the_list_gets_no_ticket(self) -> None:
        for host in ("obcy.example.org", "localhost", "127.0.0.1", "metadata.google.internal"):
            with self.subTest(host=host), self.assertRaises(p.ProxyError) as error:
                self.proxy.issue(host)
            self.assertEqual((error.exception.code, error.exception.status), ("cel-niedozwolony", 409))

    def test_ticket_expires_when_host_leaves_the_list(self) -> None:
        ticket = self.ticket("prod.example.pl")
        del self.sites["prod.example.pl"]
        with self.assertRaises(p.ProxyError) as error:
            self.proxy.fetch(ticket, "/")
        self.assertEqual(error.exception.code, "cel-niedozwolony")
        self.assertEqual(self.requests, [])


class TestSsrf(ProxyBase):
    def test_non_public_addresses_are_refused(self) -> None:
        for ip in ("127.0.0.1", "10.77.0.2", "192.168.1.5", "172.16.0.9", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1", "::1", "fe80::1", "fd00::1", "::ffff:127.0.0.1", "::ffff:10.0.0.1"):  # noqa: S104
            with self.subTest(ip=ip):
                self.assertFalse(p.public_address(ip))
        for ip in ("93.184.216.34", "1.1.1.1", "2606:4700:4700::1111", "193.70.46.37"):
            with self.subTest(ip=ip):
                self.assertTrue(p.public_address(ip))
        self.assertFalse(p.public_address("203.0.113.10"), "zakresy dokumentacyjne nie są adresami internetu")
        self.assertFalse(p.public_address("nie-adres"))

    def test_dns_pointing_inside_blocks_the_fetch(self) -> None:
        self.dns["test.example.pl"] = ["10.77.0.2"]
        with self.assertRaises(p.ProxyError) as error:
            self.proxy.fetch(self.ticket(), "/")
        self.assertEqual(error.exception.code, "cel-niedozwolony")
        self.assertEqual(self.requests, [], "połączenie nie może być nawiązane")

    def test_one_internal_address_in_the_answer_is_enough_to_refuse(self) -> None:
        self.dns["test.example.pl"] = ["1.1.1.1", "127.0.0.1"]
        with self.assertRaises(p.ProxyError):
            self.proxy.fetch(self.ticket(), "/")
        self.assertEqual(self.requests, [])

    def test_connects_to_the_resolved_address_not_the_name(self) -> None:
        self.dns["test.example.pl"] = ["1.1.1.1"]
        self.proxy.fetch(self.ticket(), "/strona?x=1")
        self.assertEqual((self.requests[0]["ip"], self.requests[0]["host"], self.requests[0]["target"]), ("1.1.1.1", "test.example.pl", "/strona?x=1"))

    def test_missing_dns_is_a_server_error(self) -> None:
        del self.dns["test.example.pl"]
        with self.assertRaises(p.ProxyError) as error:
            self.proxy.fetch(self.ticket(), "/")
        self.assertEqual(error.exception.status, 502)

    def test_injected_paths_are_refused(self) -> None:
        ticket = self.ticket()
        for bad in ("/a b", "/a\r\nHost: evil", "/a\x00", "/a\\b", "bez-ukosnika", "/" + "a" * 2100):
            with self.subTest(bad=bad[:20]), self.assertRaises(p.ProxyError):
                self.proxy.fetch(ticket, bad)
        self.assertEqual(self.requests, [])

    def test_absolute_address_in_path_does_not_change_host(self) -> None:
        self.proxy.fetch(self.ticket(), "//obcy.example.org/x")
        self.assertEqual((self.requests[0]["host"], self.requests[0]["target"]), ("test.example.pl", "//obcy.example.org/x"))

    def test_read_only(self) -> None:
        for method in ("POST", "PUT", "DELETE", "PATCH", "CONNECT", "TRACE"):
            with self.subTest(method=method), self.assertRaises(p.ProxyError) as error:
                self.proxy.fetch(self.ticket(), "/", method)
            self.assertEqual(error.exception.status, 405)
        self.assertEqual(self.requests, [])


class TestRedirects(ProxyBase):
    def redirect_to(self, location: str, status: int = 302) -> None:
        self.answer = FakeAnswer(status, [("Content-Type", "text/html"), ("Location", location)], b"")

    def test_redirect_to_the_same_host_goes_through_the_proxy(self) -> None:
        self.redirect_to("https://test.example.pl/nowa?x=1")
        ticket = self.ticket()
        response = self.proxy.fetch(ticket, "/")
        self.assertEqual(response.redirect, p.ticket_prefix(ticket) + "nowa?x=1")
        self.assertIn(("location", response.redirect), response.headers)

    def test_relative_and_root_redirects(self) -> None:
        ticket = self.ticket()
        self.redirect_to("/logowanie")
        self.assertEqual(self.proxy.fetch(ticket, "/").redirect, p.ticket_prefix(ticket) + "logowanie")
        self.redirect_to("dalej.html")
        self.assertEqual(self.proxy.fetch(ticket, "/").redirect, "dalej.html")

    def test_redirect_to_another_allowed_host_gets_its_ticket(self) -> None:
        self.redirect_to("https://prod.example.pl/start")
        response = self.proxy.fetch(self.ticket(), "/")
        target_ticket = response.redirect.removeprefix(p.FRAME_PREFIX).split("/")[0]
        self.assertEqual(self.proxy.host_from_ticket(target_ticket), "prod.example.pl")
        self.assertTrue(response.redirect.endswith("/start"))

    def test_redirect_outside_the_list_is_blocked_and_header_removed(self) -> None:
        for location in ("https://obcy.example.org/x", "http://127.0.0.1:9180/api/stan", "http://169.254.169.254/latest/meta-data/", "//obcy.example.org/x", "ftp://test.example.pl/x", "javascript:alert(1)"):
            with self.subTest(location=location):
                self.redirect_to(location)
                response = self.proxy.fetch(self.ticket(), "/")
                self.assertTrue(response.redirect_blocked)
                self.assertNotIn("location", {n for n, _ in response.headers})

    def test_proxy_does_not_follow_redirects_by_itself(self) -> None:
        self.redirect_to("https://prod.example.pl/x")
        self.proxy.fetch(self.ticket(), "/")
        self.assertEqual(len(self.requests), 1)


class TestHeaders(ProxyBase):
    def test_removes_frame_blocking_and_keeps_the_rest_of_the_policy(self) -> None:
        self.answer = FakeAnswer(200, [
            ("Content-Type", "text/html; charset=utf-8"), ("X-Frame-Options", "DENY"),
            ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; report-uri https://raport.example.org/x; script-src 'self'"),
            ("Set-Cookie", "sesja=1; Path=/"), ("WWW-Authenticate", 'Basic realm="x"'), ("Strict-Transport-Security", "max-age=1"), ("Link", "<https://cdn.example.org/a.js>; rel=preload"),
        ], b"<html><head></head><body>x</body></html>")
        response = self.proxy.fetch(self.ticket(), "/")
        names = {n.lower(): v for n, v in p.browser_headers(response)}
        for forbidden in ("x-frame-options", "set-cookie", "www-authenticate", "strict-transport-security", "link"):
            self.assertNotIn(forbidden, names)
        csp = [v for n, v in p.browser_headers(response) if n == "Content-Security-Policy"]
        self.assertEqual(len(csp), 2)
        self.assertIn("default-src 'self'; script-src 'self'", csp)
        self.assertNotIn("frame-ancestors", " ".join(csp))
        self.assertNotIn("report-uri", " ".join(csp))
        self.assertTrue(any(v.startswith("sandbox") and "allow-same-origin" not in v for v in csp))
        self.assertEqual(sorted(response.removed_headers), ["content-security-policy: frame-ancestors", "x-frame-options"])

    def test_fixed_response_headers(self) -> None:
        names = dict(p.browser_headers(self.proxy.fetch(self.ticket(), "/")))
        self.assertEqual((names["Referrer-Policy"], names["Cache-Control"], names["X-Content-Type-Options"]), ("no-referrer", "no-store", "nosniff"))

    def test_nothing_from_the_client_reaches_the_target(self) -> None:
        self.proxy.fetch(self.ticket(), "/", "GET", {"Accept": "text/html", "Accept-Language": "pl", "Cookie": "sesja=sekret", "Authorization": "Bearer sekret", "Referer": "https://diagnostyka/", "X-Forwarded-For": "1.2.3.4"})
        sent = {k.lower(): v for k, v in self.requests[0]["headers"].items()}
        self.assertEqual(set(sent), {"user-agent", "accept", "accept-encoding", "connection", "accept-language"})
        self.assertEqual(sent["accept-encoding"], "identity")

    def test_binary_responses_pass_unchanged(self) -> None:
        self.answer = FakeAnswer(200, [("Content-Type", "image/png")], b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
        response = self.proxy.fetch(self.ticket(), "/a.png")
        self.assertEqual((response.status, response.content_type, response.body[:4]), (200, "image/png", b"\x89PNG"))


class TestBasicAuth(ProxyBase):
    def test_adds_credentials_only_for_the_site_that_needs_them(self) -> None:
        self.proxy.fetch(self.ticket("previews.example.pl"), "/")
        self.assertTrue(self.requests[0]["headers"]["Authorization"].startswith("Basic "))
        for host in ("test.example.pl", "prod.example.pl", "no-password.example.pl"):
            with self.subTest(host=host):
                self.requests.clear()
                self.proxy.fetch(self.ticket(host), "/")
                self.assertNotIn("Authorization", self.requests[0]["headers"])

    def test_password_never_returns_to_the_browser_or_errors(self) -> None:
        self.answer = FakeAnswer(401, [("Content-Type", "text/html"), ("WWW-Authenticate", 'Basic realm="Podglądy"'), ("Set-Cookie", "a=b")], b"<html><head></head><body>Brak dostepu</body></html>")
        response = self.proxy.fetch(self.ticket("previews.example.pl"), "/")
        full = repr(response) + repr(p.browser_headers(response))
        self.assertEqual(response.status, 401)
        self.assertTrue(response.auth_used)
        self.assertNotIn(self.PASSWORD, full)
        self.assertNotIn("Authorization", full)
        self.assertNotIn("www-authenticate", {n.lower() for n, _ in p.browser_headers(response)})
        self.answer = OSError(self.PASSWORD)
        with self.assertRaises(p.ProxyError) as error:
            self.proxy.fetch(self.ticket("previews.example.pl"), "/")
        self.assertNotIn(self.PASSWORD, error.exception.message)

    def test_missing_credentials_mean_no_header_not_an_error(self) -> None:
        proxy = p.Proxy(lambda: self.sites, lambda name: None, KEY, resolver=fake_dns(self.dns), connect=lambda h, ip, limit: FakeConnection(self.requests, self.answer, h, ip), clock=lambda: self.now[0])
        response = proxy.fetch(proxy.issue("previews.example.pl")[0], "/")
        self.assertFalse(response.auth_used)
        self.assertNotIn("Authorization", self.requests[0]["headers"])

    def test_redirect_to_another_host_does_not_carry_credentials(self) -> None:
        self.answer = FakeAnswer(302, [("Location", "https://prod.example.pl/")], b"")
        self.proxy.fetch(self.ticket("previews.example.pl"), "/")
        self.assertEqual(len(self.requests), 1)


class TestRewriting(ProxyBase):
    def setUp(self) -> None:
        super().setUp()
        self.ticket_value = self.ticket()
        self.prefix = p.ticket_prefix(self.ticket_value)

    def page(self, content: str, content_type: str = "text/html; charset=utf-8") -> str:
        self.answer = FakeAnswer(200, [("Content-Type", content_type)], content.encode("utf-8"))
        return self.proxy.fetch(self.ticket_value, "/").body.decode("utf-8")

    def test_root_and_absolute_addresses_of_the_same_host_go_through_the_proxy(self) -> None:
        result = self.page('<html><head><link href="/css/a.css" rel="stylesheet"></head><body><img src="https://test.example.pl/img/a.png?x=1&amp;y=2" srcset="/a.png 1x, /b.png 2x">'
                           '<a href="//test.example.pl/inny">a</a><a href="wzgledny.html">b</a><a href="https://obcy.example.org/x">c</a><form action="/szukaj"></form></body></html>')
        self.assertIn(f'href="{self.prefix}css/a.css"', result)
        self.assertIn(f'src="{self.prefix}img/a.png?x=1&amp;y=2"', result)
        self.assertIn(f'srcset="{self.prefix}a.png 1x, {self.prefix}b.png 2x"', result)
        self.assertIn(f'href="{self.prefix}inny"', result)
        self.assertIn('href="wzgledny.html"', result)
        self.assertIn('href="https://obcy.example.org/x"', result)
        self.assertIn(f'action="{self.prefix}szukaj"', result)

    def test_injects_the_sync_script_as_a_separate_file(self) -> None:
        result = self.page("<!doctype html><html><head><title>t</title></head><body></body></html>")
        self.assertIn(f'<head><script src="{self.prefix}__dpb/sync.js"></script><title>', result)
        without_head = self.page("<html><body>x</body></html>")
        self.assertIn("__dpb/sync.js", without_head)
        self.assertNotIn("<script>", without_head)

    def test_css_urls_imports_meta_refresh_and_base(self) -> None:
        css = self.page("a{background:url(/img/a.png)} b{background:url('https://test.example.pl/x.png')} @import '/inny.css'; c{background:url(data:image/png;base64,AAAA)} d{background:url(https://cdn.example.org/y.png)}", "text/css")
        self.assertIn(f"url({self.prefix}img/a.png)", css)
        self.assertIn(f"url('{self.prefix}x.png')", css)
        self.assertIn(f"@import '{self.prefix}inny.css'", css)
        self.assertIn("url(data:image/png;base64,AAAA)", css)
        self.assertIn("url(https://cdn.example.org/y.png)", css)
        result = self.page('<html><head><meta http-equiv="refresh" content="0; url=/dalej"><base href="/baza/"></head></html>')
        self.assertIn(f'url={self.prefix}dalej"', result)
        self.assertIn(f'<base href="{self.prefix}baza/">', result)

    def test_character_encodings_are_kept(self) -> None:
        self.answer = FakeAnswer(200, [("Content-Type", "text/html; charset=iso-8859-2")], '<html><head></head><body><a href="/ż">żółć</a></body></html>'.encode("iso-8859-2"))
        response = self.proxy.fetch(self.ticket_value, "/")
        self.assertIn("żółć", response.body.decode("iso-8859-2"))

    def test_compressed_html_is_unpacked_and_rewritten(self) -> None:
        self.answer = FakeAnswer(200, [("Content-Type", "text/html"), ("Content-Encoding", "gzip")], gzip.compress(b'<html><head></head><body><a href="/x">x</a></body></html>'))
        response = self.proxy.fetch(self.ticket_value, "/")
        self.assertIn(self.prefix.encode() + b"x", response.body)
        self.assertNotIn("content-encoding", {n for n, _ in response.headers})

    def test_sync_script_has_the_prefix_and_talks_only_to_the_parent(self) -> None:
        script = p.sync_script(self.prefix)
        self.assertIn(self.prefix, script)
        self.assertIn("e.source!==p", script)
        self.assertNotIn("fetch(", script)
        self.assertNotIn("XMLHttpRequest", script)


class TestLimits(ProxyBase):
    def test_too_large_response_is_refused(self) -> None:
        self.answer = FakeAnswer(200, [("Content-Type", "application/octet-stream")], b"x" * (p.SIZE_LIMIT_B + 1))
        with self.assertRaises(p.ProxyError) as error:
            self.proxy.fetch(self.ticket(), "/duzy.bin")
        self.assertEqual(error.exception.code, "za-duzy")

    def test_html_has_a_smaller_limit_because_it_is_rewritten(self) -> None:
        self.answer = FakeAnswer(200, [("Content-Type", "text/html")], b"x" * (p.REWRITE_SIZE_LIMIT_B + 1))
        with self.assertRaises(p.ProxyError) as error:
            self.proxy.fetch(self.ticket(), "/")
        self.assertEqual(error.exception.code, "za-duzy")

    def test_decompression_bomb_is_refused(self) -> None:
        self.answer = FakeAnswer(200, [("Content-Type", "text/html"), ("Content-Encoding", "gzip")], gzip.compress(b"a" * (p.REWRITE_SIZE_LIMIT_B * 4)))
        with self.assertRaises(p.ProxyError) as error:
            self.proxy.fetch(self.ticket(), "/")
        self.assertEqual(error.exception.code, "za-duzy")

    def test_total_time_limit(self) -> None:
        clock = iter([0.0, p.TOTAL_TIMEOUT_S + 1, p.TOTAL_TIMEOUT_S + 2, p.TOTAL_TIMEOUT_S + 3])
        self.answer = FakeAnswer(200, [("Content-Type", "text/plain")], b"x" * 200_000)
        with mock.patch.object(p.time, "monotonic", side_effect=lambda: next(clock)), self.assertRaises(p.ProxyError) as error:
            self.proxy.fetch(self.ticket(), "/")
        self.assertEqual((error.exception.code, error.exception.status), ("limit-czasu", 504))

    def test_connection_error_is_502_without_address_details(self) -> None:
        self.answer = ConnectionRefusedError("polaczenie odrzucone 93.184.216.10:443")
        with self.assertRaises(p.ProxyError) as error:
            self.proxy.fetch(self.ticket(), "/")
        self.assertEqual(error.exception.status, 502)
        self.assertNotIn("93.184", error.exception.message)

    def test_parallel_fetch_limit(self) -> None:
        for _ in range(p.MAX_PARALLEL):
            self.assertTrue(self.proxy._limit.acquire(blocking=False))
        with self.assertRaises(p.ProxyError) as error:
            self.proxy.fetch(self.ticket(), "/")
        self.assertEqual(error.exception.status, 429)

    def test_refresh_parameter_does_not_reach_the_target(self) -> None:
        self.proxy.fetch(self.ticket(), "/a?_dpb=12&x=1&_dpb=3")
        self.assertEqual(self.requests[0]["target"], "/a?x=1")


class TestErrorPage(unittest.TestCase):
    def test_text_is_escaped(self) -> None:
        content = p.error_page(502, "<script>x</script>", "a <b>b</b> & c").decode("utf-8")
        self.assertNotIn("<script>x", content)
        self.assertIn("&lt;script&gt;", content)


if __name__ == "__main__":
    unittest.main()
