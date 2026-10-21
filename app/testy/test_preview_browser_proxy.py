"""Proxy podglądu strony „Przeglądarka”: bilety, lista dozwolonych hostów, SSRF (DNS, adresy niepubliczne, przekierowania), nagłówki
(usunięcie blokady ramki tylko w odpowiedzi proxy, brak ciasteczek), basic-auth dokładany po stronie serwera bez ujawnienia, przepisywanie
adresów, limity rozmiaru i czasu."""

import gzip
import socket
import unittest
from dataclasses import dataclass
from typing import Any

from danaco_diagnostic import preview_browser_proxy as p

KLUCZ = b"k" * 32


@dataclass
class Witryna:
    host: str
    uwierzytelnienie: str = "brak"
    poswiadczenie: str | None = None


class FalszywaOdpowiedz:
    def __init__(self, status: int, naglowki: list[tuple[str, str]], tresc: bytes) -> None:
        self.status = status
        self._naglowki = naglowki
        self._tresc = tresc
        self._poz = 0

    def getheaders(self) -> list[tuple[str, str]]:
        return self._naglowki

    def read(self, n: int = -1) -> bytes:
        kawalek = self._tresc[self._poz:self._poz + n] if n >= 0 else self._tresc[self._poz:]
        self._poz += len(kawalek)
        return kawalek


class FalszywePolaczenie:
    def __init__(self, rejestr: list[dict[str, Any]], odpowiedz: FalszywaOdpowiedz | Exception, host: str, ip: str) -> None:
        self.rejestr, self.odpowiedz, self.host, self.ip = rejestr, odpowiedz, host, ip

    def request(self, metoda: str, cel: str, headers: dict[str, str]) -> None:
        self.rejestr.append({"metoda": metoda, "cel": cel, "naglowki": dict(headers), "host": self.host, "ip": self.ip})

    def getresponse(self) -> FalszywaOdpowiedz:
        if isinstance(self.odpowiedz, Exception):
            raise self.odpowiedz
        return self.odpowiedz

    def close(self) -> None:
        return


def dns(mapa: dict[str, list[str]]):
    def rozwiaz(host: str, port: int, type: int = 0):  # noqa: A002 — nazwa jak w socket.getaddrinfo
        if host not in mapa:
            raise socket.gaierror(-2, "nieznany")
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in mapa[host]]
    return rozwiaz


class PodstawaProxy(unittest.TestCase):
    HASLO = "tajne-haslo-proxy-9231"

    def setUp(self) -> None:
        self.czas = [1_000_000.0]
        self.zadania: list[dict[str, Any]] = []
        self.odpowiedz: FalszywaOdpowiedz | Exception = FalszywaOdpowiedz(200, [("Content-Type", "text/plain")], b"ok")
        self.mapa_dns = {"test.example.pl": ["93.184.216.10"], "previews.example.pl": ["93.184.216.11"], "prod.example.pl": ["93.184.216.12"]}
        self.witryny = {"test.example.pl": Witryna("test.example.pl"), "prod.example.pl": Witryna("prod.example.pl"),
                        "previews.example.pl": Witryna("previews.example.pl", "basic", "previews"), "bez-hasla.example.pl": Witryna("bez-hasla.example.pl", "basic", None)}
        self.mapa_dns["bez-hasla.example.pl"] = ["93.184.216.13"]
        self.proxy = p.Proxy(lambda: self.witryny, lambda nazwa: ("danaco-official", self.HASLO) if nazwa == "previews" else None, KLUCZ,
                             rozwiaz=dns(self.mapa_dns), polacz=lambda host, ip, limit: FalszywePolaczenie(self.zadania, self.odpowiedz, host, ip), zegar=lambda: self.czas[0])

    def bilet(self, host: str = "test.example.pl") -> str:
        return self.proxy.wystaw(host)[0]


class TestBilety(PodstawaProxy):
    def test_bilet_dziala_tylko_dla_swojego_hosta_i_czasu(self) -> None:
        bilet = self.bilet()
        self.assertEqual(self.proxy.host_z_biletu(bilet), "test.example.pl")
        self.czas[0] += p.WAZNOSC_BILETU_S + 1
        with self.assertRaises(p.BladProxy) as blad:
            self.proxy.host_z_biletu(bilet)
        self.assertEqual((blad.exception.kod, blad.exception.status), ("bilet-niewazny", 410))

    def test_podrobiony_i_uszkodzony_bilet_jest_odrzucany(self) -> None:
        bilet = self.bilet()
        ladunek, podpis = bilet.split(".")
        obcy, _ = p.wystaw_bilet(b"x" * 32, "prod.example.pl", self.czas[0])
        for zly in (ladunek + "." + podpis[:-2] + "AA", obcy, ladunek, "", "a.b", bilet + "x", ladunek + "." + "A" * 43, "../../etc/passwd"):
            with self.subTest(zly=zly[:30]), self.assertRaises(p.BladProxy):
                self.proxy.host_z_biletu(zly)

    def test_podmiana_ladunku_bez_podpisu_nie_przechodzi(self) -> None:
        inny, _ = p.wystaw_bilet(KLUCZ, "prod.example.pl", self.czas[0])
        ladunek_innego = inny.split(".")[0]
        podpis = self.bilet().split(".")[1]
        with self.assertRaises(p.BladProxy):
            self.proxy.host_z_biletu(ladunek_innego + "." + podpis)

    def test_host_spoza_listy_nie_dostaje_biletu(self) -> None:
        for host in ("obcy.example.org", "localhost", "127.0.0.1", "metadata.google.internal"):
            with self.subTest(host=host), self.assertRaises(p.BladProxy) as blad:
                self.proxy.wystaw(host)
            self.assertEqual((blad.exception.kod, blad.exception.status), ("cel-niedozwolony", 409))

    def test_bilet_traci_wazność_gdy_host_zniknie_z_listy(self) -> None:
        bilet = self.bilet("prod.example.pl")
        del self.witryny["prod.example.pl"]
        with self.assertRaises(p.BladProxy) as blad:
            self.proxy.pobierz(bilet, "/")
        self.assertEqual(blad.exception.kod, "cel-niedozwolony")
        self.assertEqual(self.zadania, [])


class TestSsrf(PodstawaProxy):
    def test_adresy_niepubliczne_sa_odrzucane(self) -> None:
        for ip in ("127.0.0.1", "10.77.0.2", "192.168.1.5", "172.16.0.9", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1", "::1", "fe80::1", "fd00::1", "::ffff:127.0.0.1", "::ffff:10.0.0.1"):  # noqa: S104
            with self.subTest(ip=ip):
                self.assertFalse(p.adres_publiczny(ip))
        for ip in ("93.184.216.34", "1.1.1.1", "2606:4700:4700::1111", "193.70.46.37"):
            with self.subTest(ip=ip):
                self.assertTrue(p.adres_publiczny(ip))
        self.assertFalse(p.adres_publiczny("203.0.113.10"), "zakresy dokumentacyjne nie są adresami internetu")
        self.assertFalse(p.adres_publiczny("nie-adres"))

    def test_dns_wskazujacy_wewnetrzny_adres_blokuje_pobranie(self) -> None:
        self.mapa_dns["test.example.pl"] = ["10.77.0.2"]
        with self.assertRaises(p.BladProxy) as blad:
            self.proxy.pobierz(self.bilet(), "/")
        self.assertEqual(blad.exception.kod, "cel-niedozwolony")
        self.assertEqual(self.zadania, [], "połączenie nie może być nawiązane")

    def test_jeden_wewnetrzny_adres_w_odpowiedzi_dns_wystarcza_do_odmowy(self) -> None:
        self.mapa_dns["test.example.pl"] = ["1.1.1.1", "127.0.0.1"]
        with self.assertRaises(p.BladProxy):
            self.proxy.pobierz(self.bilet(), "/")
        self.assertEqual(self.zadania, [])

    def test_laczy_sie_z_adresem_z_dns_a_nie_z_nazwa(self) -> None:
        self.mapa_dns["test.example.pl"] = ["1.1.1.1"]
        self.proxy.pobierz(self.bilet(), "/strona?x=1")
        self.assertEqual((self.zadania[0]["ip"], self.zadania[0]["host"], self.zadania[0]["cel"]), ("1.1.1.1", "test.example.pl", "/strona?x=1"))

    def test_brak_dns_to_blad_serwera(self) -> None:
        del self.mapa_dns["test.example.pl"]
        with self.assertRaises(p.BladProxy) as blad:
            self.proxy.pobierz(self.bilet(), "/")
        self.assertEqual(blad.exception.status, 502)

    def test_sciezki_z_wstrzyknieciem_sa_odrzucane(self) -> None:
        bilet = self.bilet()
        for zla in ("/a b", "/a\r\nHost: evil", "/a\x00", "/a\\b", "bez-ukosnika", "/" + "a" * 2100):
            with self.subTest(zla=zla[:20]), self.assertRaises(p.BladProxy):
                self.proxy.pobierz(bilet, zla)
        self.assertEqual(self.zadania, [])

    def test_adres_bezwzgledny_w_sciezce_nie_zmienia_hosta(self) -> None:
        self.proxy.pobierz(self.bilet(), "//obcy.example.org/x")
        self.assertEqual((self.zadania[0]["host"], self.zadania[0]["cel"]), ("test.example.pl", "//obcy.example.org/x"))

    def test_tylko_odczyt(self) -> None:
        for metoda in ("POST", "PUT", "DELETE", "PATCH", "CONNECT", "TRACE"):
            with self.subTest(metoda=metoda), self.assertRaises(p.BladProxy) as blad:
                self.proxy.pobierz(self.bilet(), "/", metoda)
            self.assertEqual(blad.exception.status, 405)
        self.assertEqual(self.zadania, [])


class TestPrzekierowania(PodstawaProxy):
    def odpowiedz_z_location(self, lokalizacja: str, status: int = 302) -> None:
        self.odpowiedz = FalszywaOdpowiedz(status, [("Content-Type", "text/html"), ("Location", lokalizacja)], b"")

    def test_przekierowanie_na_ten_sam_host_idzie_przez_proxy(self) -> None:
        self.odpowiedz_z_location("https://test.example.pl/nowa?x=1")
        bilet = self.bilet()
        odp = self.proxy.pobierz(bilet, "/")
        self.assertEqual(odp.przekierowanie, p.prefiks_biletu(bilet) + "nowa?x=1")
        self.assertIn(("location", odp.przekierowanie), odp.naglowki)

    def test_przekierowanie_wzgledne_i_od_korzenia(self) -> None:
        bilet = self.bilet()
        self.odpowiedz_z_location("/logowanie")
        self.assertEqual(self.proxy.pobierz(bilet, "/").przekierowanie, p.prefiks_biletu(bilet) + "logowanie")
        self.odpowiedz_z_location("dalej.html")
        self.assertEqual(self.proxy.pobierz(bilet, "/").przekierowanie, "dalej.html")

    def test_przekierowanie_na_inny_dozwolony_host_dostaje_jego_bilet(self) -> None:
        self.odpowiedz_z_location("https://prod.example.pl/start")
        odp = self.proxy.pobierz(self.bilet(), "/")
        bilet_docelowy = odp.przekierowanie.removeprefix(p.PREFIKS_RAMKI).split("/")[0]
        self.assertEqual(self.proxy.host_z_biletu(bilet_docelowy), "prod.example.pl")
        self.assertTrue(odp.przekierowanie.endswith("/start"))

    def test_przekierowanie_poza_liste_jest_zablokowane_a_naglowek_usuniety(self) -> None:
        for lokalizacja in ("https://obcy.example.org/x", "http://127.0.0.1:9180/api/stan", "http://169.254.169.254/latest/meta-data/", "//obcy.example.org/x", "ftp://test.example.pl/x", "javascript:alert(1)"):
            with self.subTest(lokalizacja=lokalizacja):
                self.odpowiedz_z_location(lokalizacja)
                odp = self.proxy.pobierz(self.bilet(), "/")
                self.assertTrue(odp.przekierowanie_zablokowane)
                self.assertNotIn("location", {n for n, _ in odp.naglowki})

    def test_proxy_nie_podaza_za_przekierowaniem_samo(self) -> None:
        self.odpowiedz_z_location("https://prod.example.pl/x")
        self.proxy.pobierz(self.bilet(), "/")
        self.assertEqual(len(self.zadania), 1)


class TestNaglowki(PodstawaProxy):
    def test_usuwa_blokade_ramki_i_zachowuje_reszte_polityki(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(200, [
            ("Content-Type", "text/html; charset=utf-8"), ("X-Frame-Options", "DENY"),
            ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; report-uri https://raport.example.org/x; script-src 'self'"),
            ("Set-Cookie", "sesja=1; Path=/"), ("WWW-Authenticate", 'Basic realm="x"'), ("Strict-Transport-Security", "max-age=1"), ("Link", "<https://cdn.example.org/a.js>; rel=preload"),
        ], b"<html><head></head><body>x</body></html>")
        odp = self.proxy.pobierz(self.bilet(), "/")
        nazwy = {n.lower(): w for n, w in p.naglowki_odpowiedzi_dla_przegladarki(odp)}
        for niedozwolony in ("x-frame-options", "set-cookie", "www-authenticate", "strict-transport-security", "link"):
            self.assertNotIn(niedozwolony, nazwy)
        csp = [w for n, w in p.naglowki_odpowiedzi_dla_przegladarki(odp) if n == "Content-Security-Policy"]
        self.assertEqual(len(csp), 2)
        self.assertIn("default-src 'self'; script-src 'self'", csp)
        self.assertNotIn("frame-ancestors", " ".join(csp))
        self.assertNotIn("report-uri", " ".join(csp))
        self.assertTrue(any(w.startswith("sandbox") and "allow-same-origin" not in w for w in csp))
        self.assertEqual(sorted(odp.usuniete_naglowki), ["content-security-policy: frame-ancestors", "x-frame-options"])

    def test_nagłówki_stale_odpowiedzi(self) -> None:
        nazwy = dict(p.naglowki_odpowiedzi_dla_przegladarki(self.proxy.pobierz(self.bilet(), "/")))
        self.assertEqual((nazwy["Referrer-Policy"], nazwy["Cache-Control"], nazwy["X-Content-Type-Options"]), ("no-referrer", "no-store", "nosniff"))

    def test_do_serwera_docelowego_nie_ida_ciasteczka_ani_dane_klienta(self) -> None:
        self.proxy.pobierz(self.bilet(), "/", "GET", {"Accept": "text/html", "Accept-Language": "pl", "Cookie": "sesja=sekret", "Authorization": "Bearer sekret", "Referer": "https://diagnostyka/", "X-Forwarded-For": "1.2.3.4"})
        wyslane = {k.lower(): v for k, v in self.zadania[0]["naglowki"].items()}
        self.assertEqual(set(wyslane), {"user-agent", "accept", "accept-encoding", "connection", "accept-language"})
        self.assertEqual(wyslane["accept-encoding"], "identity")

    def test_odpowiedz_z_typem_binarnym_przechodzi_bez_zmian(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(200, [("Content-Type", "image/png")], b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
        odp = self.proxy.pobierz(self.bilet(), "/a.png")
        self.assertEqual((odp.status, odp.typ, odp.tresc[:4]), (200, "image/png", b"\x89PNG"))


class TestBasicAuth(PodstawaProxy):
    def test_dokleja_poswiadczenia_tylko_dla_witryny_ktorej_ich_potrzebuje(self) -> None:
        self.proxy.pobierz(self.bilet("previews.example.pl"), "/")
        self.assertTrue(self.zadania[0]["naglowki"]["Authorization"].startswith("Basic "))
        for host in ("test.example.pl", "prod.example.pl", "bez-hasla.example.pl"):
            with self.subTest(host=host):
                self.zadania.clear()
                self.proxy.pobierz(self.bilet(host), "/")
                self.assertNotIn("Authorization", self.zadania[0]["naglowki"])

    def test_haslo_nie_wraca_do_przegladarki_ani_do_bledow(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(401, [("Content-Type", "text/html"), ("WWW-Authenticate", 'Basic realm="Podglądy"'), ("Set-Cookie", "a=b")], b"<html><head></head><body>Brak dostepu</body></html>")
        odp = self.proxy.pobierz(self.bilet("previews.example.pl"), "/")
        pelne = repr(odp) + repr(p.naglowki_odpowiedzi_dla_przegladarki(odp))
        self.assertEqual(odp.status, 401)
        self.assertTrue(odp.uwierzytelnienie_uzyte)
        self.assertNotIn(self.HASLO, pelne)
        self.assertNotIn("Authorization", pelne)
        self.assertNotIn("www-authenticate", {n.lower() for n, _ in p.naglowki_odpowiedzi_dla_przegladarki(odp)})
        self.odpowiedz = OSError(self.HASLO)
        with self.assertRaises(p.BladProxy) as blad:
            self.proxy.pobierz(self.bilet("previews.example.pl"), "/")
        self.assertNotIn(self.HASLO, blad.exception.komunikat)

    def test_brak_poswiadczen_to_brak_naglowka_a_nie_blad(self) -> None:
        proxy = p.Proxy(lambda: self.witryny, lambda nazwa: None, KLUCZ, rozwiaz=dns(self.mapa_dns), polacz=lambda h, ip, l: FalszywePolaczenie(self.zadania, self.odpowiedz, h, ip), zegar=lambda: self.czas[0])
        odp = proxy.pobierz(proxy.wystaw("previews.example.pl")[0], "/")
        self.assertFalse(odp.uwierzytelnienie_uzyte)
        self.assertNotIn("Authorization", self.zadania[0]["naglowki"])

    def test_przekierowanie_na_inny_host_nie_przenosi_poswiadczen(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(302, [("Location", "https://prod.example.pl/")], b"")
        self.proxy.pobierz(self.bilet("previews.example.pl"), "/")
        self.assertEqual(len(self.zadania), 1)


class TestPrzepisywanie(PodstawaProxy):
    def setUp(self) -> None:
        super().setUp()
        self.bilet_t = self.bilet()
        self.prefiks = p.prefiks_biletu(self.bilet_t)

    def html(self, tresc: str, typ: str = "text/html; charset=utf-8") -> str:
        self.odpowiedz = FalszywaOdpowiedz(200, [("Content-Type", typ)], tresc.encode("utf-8"))
        return self.proxy.pobierz(self.bilet_t, "/").tresc.decode("utf-8")

    def test_adresy_od_korzenia_i_bezwzgledne_na_ten_host_ida_przez_proxy(self) -> None:
        wynik = self.html('<html><head><link href="/css/a.css" rel="stylesheet"></head><body><img src="https://test.example.pl/img/a.png?x=1&amp;y=2" srcset="/a.png 1x, /b.png 2x">'
                          '<a href="//test.example.pl/inny">a</a><a href="wzgledny.html">b</a><a href="https://obcy.example.org/x">c</a><form action="/szukaj"></form></body></html>')
        self.assertIn(f'href="{self.prefiks}css/a.css"', wynik)
        self.assertIn(f'src="{self.prefiks}img/a.png?x=1&amp;y=2"', wynik)
        self.assertIn(f'srcset="{self.prefiks}a.png 1x, {self.prefiks}b.png 2x"', wynik)
        self.assertIn(f'href="{self.prefiks}inny"', wynik)
        self.assertIn('href="wzgledny.html"', wynik)
        self.assertIn('href="https://obcy.example.org/x"', wynik)
        self.assertIn(f'action="{self.prefiks}szukaj"', wynik)

    def test_wstrzykuje_skrypt_synchronizacji_jako_osobny_plik(self) -> None:
        wynik = self.html("<!doctype html><html><head><title>t</title></head><body></body></html>")
        self.assertIn(f'<head><script src="{self.prefiks}__dpb/sync.js"></script><title>', wynik)
        bez_glowy = self.html("<html><body>x</body></html>")
        self.assertIn("__dpb/sync.js", bez_glowy)
        self.assertNotIn("<script>", bez_glowy)

    def test_css_url_i_import_oraz_odswiezanie_meta_i_base(self) -> None:
        css = self.html("a{background:url(/img/a.png)} b{background:url('https://test.example.pl/x.png')} @import '/inny.css'; c{background:url(data:image/png;base64,AAAA)} d{background:url(https://cdn.example.org/y.png)}", "text/css")
        self.assertIn(f"url({self.prefiks}img/a.png)", css)
        self.assertIn(f"url('{self.prefiks}x.png')", css)
        self.assertIn(f"@import '{self.prefiks}inny.css'", css)
        self.assertIn("url(data:image/png;base64,AAAA)", css)
        self.assertIn("url(https://cdn.example.org/y.png)", css)
        wynik = self.html('<html><head><meta http-equiv="refresh" content="0; url=/dalej"><base href="/baza/"></head></html>')
        self.assertIn(f'url={self.prefiks}dalej"', wynik)
        self.assertIn(f'<base href="{self.prefiks}baza/">', wynik)

    def test_kodowania_znakow_sa_zachowane(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(200, [("Content-Type", "text/html; charset=iso-8859-2")], '<html><head></head><body><a href="/ż">żółć</a></body></html>'.encode("iso-8859-2"))
        odp = self.proxy.pobierz(self.bilet_t, "/")
        self.assertIn("żółć", odp.tresc.decode("iso-8859-2"))

    def test_skompresowana_tresc_html_jest_rozpakowana_i_przepisana(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(200, [("Content-Type", "text/html"), ("Content-Encoding", "gzip")], gzip.compress(b'<html><head></head><body><a href="/x">x</a></body></html>'))
        odp = self.proxy.pobierz(self.bilet_t, "/")
        self.assertIn(self.prefiks.encode() + b"x", odp.tresc)
        self.assertNotIn("content-encoding", {n for n, _ in odp.naglowki})

    def test_skrypt_synchronizacji_zawiera_prefiks_i_tylko_okno_nadrzedne(self) -> None:
        skrypt = p.skrypt_synchronizacji(self.prefiks)
        self.assertIn(self.prefiks, skrypt)
        self.assertIn("e.source!==p", skrypt)
        self.assertNotIn("fetch(", skrypt)
        self.assertNotIn("XMLHttpRequest", skrypt)


class TestLimity(PodstawaProxy):
    def test_zbyt_duza_odpowiedz_jest_odrzucona(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(200, [("Content-Type", "application/octet-stream")], b"x" * (p.LIMIT_ROZMIARU_B + 1))
        with self.assertRaises(p.BladProxy) as blad:
            self.proxy.pobierz(self.bilet(), "/duzy.bin")
        self.assertEqual(blad.exception.kod, "za-duzy")

    def test_html_ma_mniejszy_limit_bo_jest_przepisywany(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(200, [("Content-Type", "text/html")], b"x" * (p.LIMIT_ROZMIARU_PRZEPISYWANEGO_B + 1))
        with self.assertRaises(p.BladProxy) as blad:
            self.proxy.pobierz(self.bilet(), "/")
        self.assertEqual(blad.exception.kod, "za-duzy")

    def test_bomba_dekompresyjna_jest_odrzucona(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(200, [("Content-Type", "text/html"), ("Content-Encoding", "gzip")], gzip.compress(b"a" * (p.LIMIT_ROZMIARU_PRZEPISYWANEGO_B * 4)))
        with self.assertRaises(p.BladProxy) as blad:
            self.proxy.pobierz(self.bilet(), "/")
        self.assertEqual(blad.exception.kod, "za-duzy")

    def test_limit_czasu_calkowitego(self) -> None:
        zegar = iter([0.0, p.LIMIT_CALKOWITY_S + 1, p.LIMIT_CALKOWITY_S + 2, p.LIMIT_CALKOWITY_S + 3])
        self.odpowiedz = FalszywaOdpowiedz(200, [("Content-Type", "text/plain")], b"x" * 200_000)
        from unittest import mock
        with mock.patch.object(p.time, "monotonic", side_effect=lambda: next(zegar)), self.assertRaises(p.BladProxy) as blad:
            self.proxy.pobierz(self.bilet(), "/")
        self.assertEqual((blad.exception.kod, blad.exception.status), ("limit-czasu", 504))

    def test_blad_polaczenia_to_502_bez_szczegolow_adresu(self) -> None:
        self.odpowiedz = ConnectionRefusedError("polaczenie odrzucone 93.184.216.10:443")
        with self.assertRaises(p.BladProxy) as blad:
            self.proxy.pobierz(self.bilet(), "/")
        self.assertEqual(blad.exception.status, 502)
        self.assertNotIn("93.184", blad.exception.komunikat)

    def test_limit_rownoleglych_pobran(self) -> None:
        for _ in range(p.MAKS_ROWNOLEGLYCH):
            self.assertTrue(self.proxy._limit.acquire(blocking=False))
        with self.assertRaises(p.BladProxy) as blad:
            self.proxy.pobierz(self.bilet(), "/")
        self.assertEqual(blad.exception.status, 429)

    def test_parametr_odswiezenia_nie_dociera_do_serwera_docelowego(self) -> None:
        self.proxy.pobierz(self.bilet(), "/a?_dpb=12&x=1&_dpb=3")
        self.assertEqual(self.zadania[0]["cel"], "/a?x=1")


class TestStronaBledu(unittest.TestCase):
    def test_tekst_jest_zabezpieczony_przed_wstrzyknieciem(self) -> None:
        tresc = p.strona_bledu(502, "<script>x</script>", "a <b>b</b> & c").decode("utf-8")
        self.assertNotIn("<script>x", tresc)
        self.assertIn("&lt;script&gt;", tresc)


if __name__ == "__main__":
    unittest.main()
