"""Trasy `/api/przegladarka/*` przez prawdziwy serwer HTTP usługi: sesja i rola, bilet, ramka z proxy (nagłówki, przepisywanie, odmowy), sonda, zrzut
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
from danaco_diagnostic import preview_browser_screenshot as zrzuty
from danaco_diagnostic import preview_browser_targets as t
from danaco_diagnostic.ustawienia import Sasiad

from .test_preview_browser_proxy import FalszywaOdpowiedz, FalszywePolaczenie, Witryna, dns
from .test_serwer import PodstawaSerwera

HASLO = "sekretne-haslo-podgladow-77421"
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


def png(szerokosc: int = 400, wysokosc: int = 800) -> bytes:
    def kawalek(typ: bytes, dane: bytes) -> bytes:
        return struct.pack(">I", len(dane)) + typ + dane + struct.pack(">I", zlib.crc32(typ + dane))
    return b"\x89PNG\r\n\x1a\n" + kawalek(b"IHDR", struct.pack(">IIBBBBB", szerokosc, wysokosc, 8, 2, 0, 0, 0)) + kawalek(b"IEND", b"")


class PodstawaPrzegladarki(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        katalog = Path(self.tmp.name)
        (katalog / "Caddyfile").write_text(CADDY, encoding="utf-8")
        (katalog / "haslo").write_text("danaco-official:" + HASLO + "\n", encoding="utf-8")
        for modul in ("danaco_diagnostic.preview_browser_routes.dziennik",):
            zalozenie = mock.patch(modul, mock.Mock(akcja=lambda poziom, **pola: self.wpisy.append((0, " ".join(f"{k}={v}" for k, v in pola.items())))))
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        self.mapa_dns = {"test.example.pl": ["93.184.216.10"], "www.example.pl": ["93.184.216.11"], "previews.example.pl": ["93.184.216.12"]}
        self.zadania: list[dict] = []
        self.odpowiedz = FalszywaOdpowiedz(200, [("Content-Type", "text/html"), ("X-Frame-Options", "DENY"), ("Set-Cookie", "a=b")], b'<html><head></head><body><a href="/x">x</a></body></html>')
        cele = lambda: t.zbierz_cele(serwer="danaco-server", pliki_caddy=[katalog / "Caddyfile"], korzen_projektow=katalog / "projekty", katalog_podgladow=katalog / "p", drugi_serwer=None)  # noqa: E731
        stan = r.Stan(cele, {"previews": katalog / "haslo"}, rozwiaz=dns(self.mapa_dns), polacz=lambda host, ip, limit: FalszywePolaczenie(self.zadania, self.odpowiedz, host, ip))
        zalozenie = mock.patch.object(r, "_stan", stan)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.stan = stan
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def bilet(self, adres: str = "https://test.example.pl/") -> dict:
        status, _, dane = self.json("POST", "/api/przegladarka/bilet", {"adres": adres}, self.naglowki)
        self.assertEqual((status, dane.get("ok")), (200, True), dane)
        return dane


class TestTrasPrzegladarki(PodstawaPrzegladarki):
    def test_kazda_trasa_wymaga_sesji(self) -> None:
        status, _, dane = self.json("GET", "/api/przegladarka/cele", naglowki={"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        for sciezka in ("bilet", "sonda", "zrzut"):
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("POST", "/api/przegladarka/" + sciezka, {"adres": "https://test.example.pl/"}, {"Origin": "null"})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.assertEqual(self.zadania, [])

    def test_konto_probne_nie_ma_dostepu(self) -> None:
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.uw.wydaj_konto_probne()}
        status, _, dane = self.json("GET", "/api/przegladarka/cele", naglowki=naglowki)
        self.assertEqual((status, dane["kod"]), (403, "brak-dostepu"))
        status, _, dane = self.json("POST", "/api/przegladarka/bilet", {"adres": "https://test.example.pl/"}, naglowki)
        self.assertEqual((status, dane["kod"]), (403, "brak-dostepu"))

    def test_cele_zawieraja_projekty_i_witryny_ale_nie_haslo(self) -> None:
        status, _, tresc = self.zapytanie("GET", "/api/przegladarka/cele", naglowki=self.naglowki)
        self.assertEqual(status, 200)
        dane = json.loads(tresc)
        self.assertEqual(dane["poswiadczenia"], {"previews": True})
        self.assertEqual({w["host"] for w in dane["witryny"]}, {"test.example.pl", "www.example.pl", "previews.example.pl"})
        self.assertEqual(dane["ramka"]["prefiks"], p.PREFIKS_RAMKI)
        self.assertNotIn(HASLO.encode(), tresc)

    def test_bilet_dla_hosta_z_listy_i_odmowy_dla_innych(self) -> None:
        dane = self.bilet("https://test.example.pl/a/b?x=1")
        self.assertTrue(dane["adres_ramki"].startswith(p.PREFIKS_RAMKI + dane["bilet"] + "/a/b?x=1"))
        self.assertEqual((dane["host"], dane["uwierzytelnienie"], dane["poswiadczenia"]), ("test.example.pl", "brak", False))
        self.assertEqual(self.bilet("https://previews.example.pl/")["poswiadczenia"], True)
        for adres, kod in (("https://obcy.example.org/", "cel-niedozwolony"), ("https://127.0.0.1/", "adres-niepoprawny"), ("http://169.254.169.254/", "adres-niepoprawny"),
                           ("file:///etc/passwd", "adres-niepoprawny"), ("", "adres-niepoprawny"), ("https://u:p@test.example.pl/", "adres-niepoprawny"), ("https://test.example.pl:8443/", "adres-niepoprawny")):
            with self.subTest(adres=adres):
                status, _, dane = self.json("POST", "/api/przegladarka/bilet", {"adres": adres}, self.naglowki)
                self.assertEqual(dane["kod"], kod)
                self.assertIn(status, (400, 409))
        status, _, dane = self.json("POST", "/api/przegladarka/bilet", {"adres": 5}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "adres-niepoprawny"))

    def test_ramka_zdejmuje_blokade_ramki_i_przepisuje_adresy(self) -> None:
        dane = self.bilet()
        status, naglowki, tresc = self.zapytanie("GET", dane["adres_ramki"] + "strona?q=1")
        self.assertEqual(status, 200)
        self.assertNotIn("x-frame-options", naglowki)
        self.assertNotIn("set-cookie", naglowki)
        self.assertTrue(naglowki["content-security-policy"].startswith("sandbox allow-scripts"))
        self.assertNotIn("allow-same-origin", naglowki["content-security-policy"])
        self.assertEqual(naglowki["access-control-allow-origin"], "*")
        self.assertIn((p.PREFIKS_RAMKI + dane["bilet"] + "/x").encode(), tresc)
        self.assertEqual(self.zadania[-1]["cel"], "/strona?q=1")

    def test_ramka_nie_wymaga_naglowka_sesji_ale_wymaga_biletu(self) -> None:
        dane = self.bilet()
        self.assertEqual(self.zapytanie("GET", dane["adres_ramki"])[0], 200)
        for zly in (p.PREFIKS_RAMKI + "zly/", p.PREFIKS_RAMKI + dane["bilet"][:-3] + "AAA/", p.PREFIKS_RAMKI):
            with self.subTest(zly=zly[-20:]):
                status, naglowki, tresc = self.zapytanie("GET", zly)
                self.assertIn(status, (410, 404), tresc)
                self.assertTrue(naglowki.get("content-security-policy", "").startswith("sandbox") or status == 404)
        self.assertEqual(len(self.zadania), 1)

    def test_ramka_odrzuca_inne_metody(self) -> None:
        dane = self.bilet()
        status, naglowki, tresc = self.zapytanie("POST", dane["adres_ramki"], {"a": 1})
        self.assertEqual(status, 405)
        self.assertIn("text/html", naglowki["content-type"])
        self.assertEqual(self.zadania, [])

    def test_ramka_nie_pozwala_zmienic_hosta_ani_wyjsc_poza_liste(self) -> None:
        dane = self.bilet()
        prefiks = p.PREFIKS_RAMKI + dane["bilet"]
        for sciezka in ("//obcy.example.org/x", "/../../etc/passwd", "/%2e%2e/x", "/@obcy.example.org/", "/http://127.0.0.1/"):
            with self.subTest(sciezka=sciezka):
                self.zapytanie("GET", prefiks + sciezka)
        self.assertTrue(all(z["host"] == "test.example.pl" for z in self.zadania))

    def test_przekierowanie_poza_liste_to_strona_bledu(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(302, [("Content-Type", "text/html"), ("Location", "http://169.254.169.254/latest/meta-data/")], b"")
        status, naglowki, tresc = self.zapytanie("GET", self.bilet()["adres_ramki"])
        self.assertEqual(status, 409)
        self.assertNotIn("location", naglowki)
        self.assertNotIn(b"169.254.169.254", tresc)

    def test_przekierowanie_na_ten_sam_host_wraca_przez_proxy(self) -> None:
        dane = self.bilet()
        self.odpowiedz = FalszywaOdpowiedz(301, [("Content-Type", "text/html"), ("Location", "https://test.example.pl/nowy")], b"")
        status, naglowki, _ = self.zapytanie("GET", dane["adres_ramki"])
        self.assertEqual((status, naglowki["location"]), (301, p.PREFIKS_RAMKI + dane["bilet"] + "/nowy"))

    def test_zasoby_wewnetrzne_proxy(self) -> None:
        dane = self.bilet()
        prefiks = p.PREFIKS_RAMKI + dane["bilet"] + "/"
        status, naglowki, tresc = self.zapytanie("GET", prefiks + "__dpb/sync.js")
        self.assertEqual(status, 200)
        self.assertIn("text/javascript", naglowki["content-type"])
        self.assertIn(prefiks.encode(), tresc)
        status, naglowki, _ = self.zapytanie("GET", prefiks + "__dpb/ping")
        self.assertEqual((status, naglowki["access-control-expose-headers"]), (200, "X-Frame-Options, Content-Security-Policy"))
        self.assertEqual(self.zadania, [], "zasoby proxy nie idą do serwera docelowego")

    def test_sonda_podaje_kod_czas_i_zdjete_naglowki(self) -> None:
        status, _, dane = self.json("POST", "/api/przegladarka/sonda", {"adres": "https://test.example.pl/x"}, self.naglowki)
        self.assertEqual((status, dane["ok"], dane["kod"], dane["host"]), (200, True, 200, "test.example.pl"))
        self.assertEqual(dane["usuniete_naglowki"], ["x-frame-options"])
        self.assertIsInstance(dane["czas_ms"], int)
        self.assertEqual(dane["typ"], "text/html")
        status, _, dane = self.json("POST", "/api/przegladarka/sonda", {"adres": "https://obcy.example.org/"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (409, "cel-niedozwolony"))

    def test_poswiadczenia_dla_podgladow_sa_dokladane_ale_nie_wyciekaja(self) -> None:
        self.odpowiedz = FalszywaOdpowiedz(200, [("Content-Type", "text/html")], b"<html><head></head><body>podglad</body></html>")
        dane = self.bilet("https://previews.example.pl/danaco-grupa/")
        status, naglowki, tresc = self.zapytanie("GET", dane["adres_ramki"])
        self.assertEqual(status, 200)
        self.assertTrue(self.zadania[-1]["naglowki"]["Authorization"].startswith("Basic "))
        status, _, sonda = self.zapytanie("POST", "/api/przegladarka/sonda", {"adres": "https://previews.example.pl/"}, self.naglowki)
        cale = tresc + sonda + json.dumps(dane).encode() + repr(naglowki).encode()
        self.assertNotIn(HASLO.encode(), cale)
        self.assertNotIn(b"Basic ", cale)
        self.assertFalse(any(HASLO in tekst or "Basic " in tekst or dane["bilet"] in tekst for _, tekst in self.wpisy), self.wpisy)

    def test_wpisy_dziennika_maja_host_i_wynik_bez_biletu_i_sciezki(self) -> None:
        dane = self.bilet("https://test.example.pl/tajna/sciezka?token=abc")
        wpis = " ".join(t for _, t in self.wpisy)
        self.assertIn("przegladarka-bilet", wpis)
        self.assertIn("host=test.example.pl", wpis)
        for zakazane in (dane["bilet"], "tajna", "token=abc"):
            self.assertNotIn(zakazane, wpis)

    def test_zrzut_buduje_adres_przez_proxy_i_zwraca_obraz(self) -> None:
        sasiad = Sasiad("danaco-nexus", ("http://10.77.0.2:9180",), "danaco-nexus", "danaco-diagnostic-remote")
        zrzut = zrzuty.Zrzut(png(400, 800), 400, 800, 1234)
        with mock.patch.object(zrzuty, "sasiad_z_przegladarka", return_value=sasiad), mock.patch.object(zrzuty, "adres_bazowy_diagnostic", return_value="http://10.77.0.1:9180"), \
                mock.patch.object(zrzuty, "zrob_zrzut", return_value=zrzut) as zrob:
            status, _, dane = self.json("POST", "/api/przegladarka/zrzut", {"adres": "https://test.example.pl/x", "szerokosc": 400}, self.naglowki)
        self.assertEqual((status, dane["ok"], dane["szerokosc"], dane["wysokosc"]), (200, True, 400, 800))
        self.assertTrue(dane["obraz"].startswith("data:image/png;base64,"))
        self.assertEqual(dane["sonda"]["kod"], 200)
        adres = zrob.call_args.args[1]
        self.assertTrue(adres.startswith("http://10.77.0.1:9180" + p.PREFIKS_RAMKI) and adres.endswith("/x"))
        self.assertNotIn("test.example.pl", adres)
        bilet = adres[len("http://10.77.0.1:9180" + p.PREFIKS_RAMKI):].split("/")[0]
        self.assertEqual(self.stan.proxy.host_z_biletu(bilet), "test.example.pl")

    def test_zrzut_odrzuca_zla_szerokosc_i_brak_sasiada(self) -> None:
        for szerokosc in (500, 0, "400", None, True, 99999):
            with self.subTest(szerokosc=szerokosc):
                status, _, dane = self.json("POST", "/api/przegladarka/zrzut", {"adres": "https://test.example.pl/", "szerokosc": szerokosc}, self.naglowki)
                self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))
        status, _, dane = self.json("POST", "/api/przegladarka/zrzut", {"adres": "https://test.example.pl/", "szerokosc": 1366}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (503, "brak-agenta"))

    def test_zrzut_przenosi_bledy_przegladarki_na_nexusie(self) -> None:
        sasiad = Sasiad("danaco-nexus", (), "danaco-nexus", "danaco-diagnostic-remote")
        with mock.patch.object(zrzuty, "sasiad_z_przegladarka", return_value=sasiad), mock.patch.object(zrzuty, "adres_bazowy_diagnostic", return_value="http://10.77.0.1:9180"), \
                mock.patch.object(zrzuty, "zrob_zrzut", side_effect=zrzuty.BladZrzutu("limit-czasu", "Zrzut strony przekroczył limit czasu.")):
            status, _, dane = self.json("POST", "/api/przegladarka/zrzut", {"adres": "https://test.example.pl/", "szerokosc": 1366}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (504, "limit-czasu"))


class TestPoswiadczen(unittest.TestCase):
    def test_odczyt_pliku_login_haslo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plik = Path(tmp) / "haslo"
            stan = r.Stan(lambda: t.Cele([], [], [], 0.0), {"previews": plik})
            self.assertIsNone(stan.poswiadczenia("previews"), "brak pliku")
            self.assertIsNone(stan.poswiadczenia("inne"))
            plik.write_text("login:ha:slo\n", encoding="utf-8")
            stan2 = r.Stan(lambda: t.Cele([], [], [], 0.0), {"previews": plik})
            self.assertEqual(stan2.poswiadczenia("previews"), ("login", "ha:slo"))
            for zla in ("", "bez-dwukropka", ":haslo", "login:", "a:b\nc:d"):
                plik.write_text(zla, encoding="utf-8")
                self.assertIsNone(r.Stan(lambda: t.Cele([], [], [], 0.0), {"previews": plik}).poswiadczenia("previews"), zla)

    def test_wartosc_jest_pamietana_krotko(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plik = Path(tmp) / "haslo"
            plik.write_text("a:b", encoding="utf-8")
            stan = r.Stan(lambda: t.Cele([], [], [], 0.0), {"previews": plik})
            self.assertEqual(stan.poswiadczenia("previews"), ("a", "b"))
            plik.write_text("c:d", encoding="utf-8")
            self.assertEqual(stan.poswiadczenia("previews"), ("a", "b"))
            with mock.patch.object(r.time, "monotonic", return_value=r.time.monotonic() + r.WAZNOSC_POSWIADCZEN_S + 1):
                self.assertEqual(stan.poswiadczenia("previews"), ("c", "d"))


if __name__ == "__main__":
    unittest.main()
