# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import random
import string
import unittest
from unittest import mock

from danaco_diagnostic import agents
from danaco_diagnostic import caddy_logs as dzienniki
from danaco_diagnostic import visits_collection as zbieranie_modul
from danaco_diagnostic.visits_collection import czy_dowod_przegladarki, sciezka_zadania

from .visits_help import POCZATEK, PodstawaOdwiedzin, czlowiek, dopisz, linia, wpis_z_poczatku_doby

SMIECI = ["%C2%B2", "²", "١٢٣", "-5", "1e3", "0x10", "", " 12", "12 ", "9" * 40, "NaN", "%00", "😀", "1.5", "+7", "٣"]


def pomiar(t: float, uri_zapytania: str, **pola):
    return linia(t, uri="/_o?" + uri_zapytania, metoda="POST", status=204, typ="", **pola)


class TestOdpornosciNaSmieci(PodstawaOdwiedzin):
    def test_cyfry_spoza_ascii_w_pomiarze_nie_zatrzymuja_zbierania(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), pomiar(POCZATEK + 1, "v=1&e=k&i=abc&c=%C2%B2"), pomiar(POCZATEK + 2, "v=1&e=k&i=abd&c=%D9%A1%D9%A2"), linia(POCZATEK + 3, uri="/cennik"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        wynik = zbieracz.cykl()
        self.assertEqual((wynik.odslony, wynik.bledne_wpisy), (2, 0))
        pozycja = baza.polaczenie.execute("SELECT pozycja, rozmiar FROM pliki_dziennikow").fetchone()
        self.assertEqual(pozycja["pozycja"], self.dziennik.stat().st_size)
        self.assertEqual(zbieracz.cykl().wiersze, 0)

    def test_losowe_smieci_w_pomiarze_i_w_wierszach_dziennika(self) -> None:
        los = random.Random(20261008)
        linie = [linia(POCZATEK), *czlowiek(POCZATEK, ip="91.201.1.5")]
        for i in range(600):
            czesci = []
            for nazwa in ("v", "e", "i", "c", "s", "p"):
                if los.random() < 0.85:
                    wartosc = los.choice(SMIECI) if los.random() < 0.6 else "".join(los.choice(string.printable) for _ in range(los.randint(0, 12)))
                    czesci.append(f"{nazwa}={wartosc}")
            if los.random() < 0.5:
                czesci = [c.replace("v=" + c[2:], "v=1") if c.startswith("v=") else c for c in czesci]
            linie.append(pomiar(POCZATEK + 1 + i % 50, "&".join(czesci), ip=los.choice(["91.201.1.1", "91.201.1.5"])))
        surowe = [bytes(los.randrange(256) for _ in range(los.randint(1, 80))) + b"\n" for _ in range(100)]
        surowe += [b'{"request": 5}\n', b'{"request": {"headers": 1}}\n', b"\x00\x01\n", b"{\n"]
        dopisz(self.dziennik, *linie, *surowe)
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        wynik = zbieracz.cykl()
        self.assertGreater(wynik.wiersze, 700)
        self.assertEqual(baza.polaczenie.execute("SELECT pozycja FROM pliki_dziennikow").fetchone()[0], self.dziennik.stat().st_size)
        self.assertEqual(zbieracz.cykl().wiersze, 0)

    def test_wyjatek_przy_obrobce_jednego_wpisu_pomija_wpis_a_nie_porcje(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, ip="91.201.1.1"), linia(POCZATEK + 1, ip="91.201.1.2", uri="/zly"), linia(POCZATEK + 2, ip="91.201.1.3"))
        baza = self.baza()
        prawdziwa = zbieranie_modul.sciezka_zadania

        def z_bledem(uri: str) -> str:
            if uri == "/zly":
                raise ValueError("niepoprawny wpis")
            return prawdziwa(uri)

        with mock.patch.object(zbieranie_modul, "sciezka_zadania", side_effect=z_bledem):
            wynik = self.zbieracz(baza).cykl()
        self.assertEqual((wynik.bledne_wpisy, wynik.odslony), (1, 2))
        self.assertEqual(sorted(w["ip"] for w in baza.polaczenie.execute("SELECT ip FROM wizyty")), ["91.201.1.1", "91.201.1.3"])

    def test_blad_bazy_nadal_wycofuje_porcje(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK))
        baza = self.baza()
        with mock.patch.object(zbieranie_modul.Zbieracz, "_zapisz_zmiany", side_effect=OSError("dysk")), self.assertRaises(OSError):
            self.zbieracz(baza).cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 0)


class TestMigracjiWersji(PodstawaOdwiedzin):
    def test_zmiana_wersji_zbierania_odbudowuje_baze_z_dziennikow_i_zostawia_search_console(self) -> None:
        dopisz(self.dziennik, wpis_z_poczatku_doby(), *czlowiek(POCZATEK, ip="91.201.1.1", uri="/s/abcdefghijklmno"), *czlowiek(POCZATEK + 5, ip="91.201.1.2"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        polaczenie = baza.polaczenie
        polaczenie.execute("UPDATE odslony SET sciezka = '/s/abcdefghijklmno'")
        polaczenie.execute("UPDATE wizyty SET wejscie = '/s/abcdefghijklmno'")
        polaczenie.execute("INSERT INTO wizyty (witryna, poczatek, koniec, ip, agent_id) VALUES ('example.pl', 1, 1, '203.0.113.200', 1)")
        polaczenie.execute("INSERT INTO gsc (dzien, wlasciwosc, wymiar, wartosc, klikniecia, wyswietlenia, pozycja_razy_wyswietlenia) VALUES ('2026-10-01', 'sc-domain:a.pl', 'zapytanie', 'x', 1, 2, 3.0)")
        polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        polaczenie.commit()
        self.zbieracz(baza).cykl()
        self.assertEqual({w["wejscie"] for w in polaczenie.execute("SELECT wejscie FROM wizyty")}, {"/", "/s/:id"})
        self.assertEqual(polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 2)
        self.assertEqual(polaczenie.execute("SELECT COUNT(*) FROM odslony WHERE sciezka LIKE '/s/abc%'").fetchone()[0], 0)
        self.assertEqual(polaczenie.execute("SELECT COUNT(*) FROM wizyty WHERE ip = '203.0.113.200'").fetchone()[0], 0)
        self.assertEqual(polaczenie.execute("SELECT COUNT(*) FROM gsc").fetchone()[0], 1)
        self.assertEqual(polaczenie.execute("SELECT wartosc FROM meta WHERE klucz = 'wersja_zbierania'").fetchone()[0], zbieranie_modul.WERSJA_ZBIERANIA)
        self.assertIsNotNone(polaczenie.execute("SELECT 1 FROM agregaty WHERE wymiar = 'razem'").fetchone())

    def test_ta_sama_wersja_nie_odbudowuje_bazy(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.cykl()
        baza.polaczenie.execute("INSERT INTO wizyty (witryna, poczatek, koniec, ip, agent_id) VALUES ('example.pl', ?, ?, '203.0.113.200', 1)", (POCZATEK, POCZATEK))
        baza.polaczenie.commit()
        self.zbieracz(baza).cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty WHERE ip = '203.0.113.200'").fetchone()[0], 1)


class TestWiarygodnosciPomiaru(PodstawaOdwiedzin):
    def wizyta(self, baza):
        return baza.polaczenie.execute("SELECT * FROM wizyty ORDER BY id").fetchone()

    def test_pomiar_dlugo_po_koncu_wizyty_jest_odrzucany(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), pomiar(POCZATEK + 2000, "v=1&e=k&i=aaa&c=5000"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual((self.wizyta(baza)["pomiar_n"], self.wizyta(baza)["zasoby"]), (0, 0))

    def test_liczba_pomiarow_nie_przekracza_liczby_odslon_plus_trzy(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), *[pomiar(POCZATEK + 1 + i, f"v=1&e=k&i=id{i}&c=1000") for i in range(10)])
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual(self.wizyta(baza)["pomiar_n"], 4)

    def test_suma_pomiaru_nie_przekracza_czasu_wizyty_z_przerwa(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), linia(POCZATEK + 10, uri="/cennik"), pomiar(POCZATEK + 1700, "v=1&e=k&i=aaa&c=1700000"), pomiar(POCZATEK + 1790, "v=1&e=k&i=bbb&c=500000"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual((self.wizyta(baza)["pomiar_n"], self.wizyta(baza)["pomiar_ms"]), (1, 1_700_000))

    def test_wejscie_z_zerowym_czasem_i_zla_wersja_nie_sa_dowodem_przegladarki(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), pomiar(POCZATEK + 1, "v=1&e=w&i=aaa&c=0"), pomiar(POCZATEK + 2, "v=9&e=k&i=bbb&c=5000"), pomiar(POCZATEK + 3, "v=1&e=k&i=ccc&c=-1"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyta = self.wizyta(baza)
        self.assertEqual((wizyta["zasoby"], wizyta["rodzaj_robota"]), (0, "prawdopodobny automat"))


class TestDowodowPrzegladarki(PodstawaOdwiedzin):
    def rodzaj(self, *wpisy: bytes) -> str | None:
        dopisz(self.dziennik, *wpisy)
        baza = self.baza()
        self.zbieracz(baza).cykl()
        return baza.polaczenie.execute("SELECT rodzaj_robota FROM wizyty ORDER BY id").fetchone()[0]

    def test_obraz_font_manifest_i_odpowiedz_304_to_dowod_przegladarki(self) -> None:
        przypadki = {
            "obraz": linia(POCZATEK + 1, uri="/logo.png", typ="image/png"), "font": linia(POCZATEK + 1, uri="/f.woff2", typ="font/woff2"),
            "manifest": linia(POCZATEK + 1, uri="/manifest.webmanifest", typ="application/manifest+json"),
            "obraz 304": linia(POCZATEK + 1, uri="/a.jpg", status=304, typ=""), "skrypt 304": linia(POCZATEK + 1, uri="/_next/static/a.js", status=304, typ=""),
        }
        for nazwa, wpis in przypadki.items():
            with self.subTest(nazwa=nazwa):
                self.setUp()
                self.assertIsNone(self.rodzaj(linia(POCZATEK), wpis))

    def test_dokument_z_odpowiedzia_304_albo_naglowkami_sec_fetch_to_tylko_slaby_dowod(self) -> None:
        niepewny = agents.RODZAJ_NIEPEWNY
        self.assertEqual(self.rodzaj(linia(POCZATEK, status=304, typ="")), niepewny)
        self.setUp()
        self.assertEqual(self.rodzaj(linia(POCZATEK), linia(POCZATEK + 1, uri="/obraz", status=304, typ="")), niepewny)
        self.setUp()
        self.assertEqual(self.rodzaj(self.z_naglowkami_nawigacji(linia(POCZATEK))), niepewny)
        self.setUp()
        self.assertIsNone(self.rodzaj(self.z_naglowkami_nawigacji(linia(POCZATEK)), linia(POCZATEK + 1, uri="/styl.css", typ="text/css")))

    def z_naglowkami_nawigacji(self, wiersz: bytes) -> bytes:
        wpis = json.loads(wiersz)
        wpis["request"]["headers"]["Sec-Fetch-Dest"] = ["document"]
        wpis["request"]["headers"]["Sec-Fetch-Mode"] = ["navigate"]
        return json.dumps(wpis).encode() + b"\n"

    def test_skrypt_bez_dowodu_zostaje_automatem(self) -> None:
        self.assertEqual(self.rodzaj(linia(POCZATEK), linia(POCZATEK + 1, uri="/api/x", typ="application/json"), linia(POCZATEK + 2, uri="/a.zip", typ="application/zip")), "prawdopodobny automat")

    def test_funkcja_dowodu(self) -> None:
        for sciezka, typ in (("/a.css", ""), ("/a.JPG", ""), ("/x", "image/svg+xml"), ("/f.woff", "")):
            self.assertTrue(czy_dowod_przegladarki(sciezka, typ), (sciezka, typ))
        for sciezka, typ in (("/a.zip", ""), ("/x", "text/html"), ("/x", "application/json")):
            self.assertFalse(czy_dowod_przegladarki(sciezka, typ), (sciezka, typ))

    def test_parser_czyta_naglowki_sec_fetch(self) -> None:
        wpis = json.loads(linia(POCZATEK))
        wpis["request"]["headers"]["Sec-Fetch-Dest"] = ["Document"]
        wpis["request"]["headers"]["Sec-Fetch-Mode"] = ["navigate"]
        self.assertEqual(dzienniki.parsuj_wiersz(json.dumps(wpis).encode()).sec_fetch, "document|navigate")
        self.assertEqual(dzienniki.parsuj_wiersz(linia(POCZATEK)).sec_fetch, "|")


class TestSkanerowPoSciezce(PodstawaOdwiedzin):
    def test_skaner_zwracajacy_200_z_odpowiedzi_zastepczej_jest_skanerem(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, ip="198.51.100.7", uri="/.aws/credentials"), linia(POCZATEK + 1, ip="198.51.100.7", uri="/.env"),
               *czlowiek(POCZATEK + 2, ip="91.201.1.1"), *czlowiek(POCZATEK + 3, ip="91.201.1.1", uri="/cennik"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyty = {w["ip"]: (w["rodzaj_robota"], w["skaner"]) for w in baza.polaczenie.execute("SELECT ip, rodzaj_robota, skaner FROM wizyty")}
        self.assertEqual(wizyty, {"198.51.100.7": ("skaner", 1), "91.201.1.1": (None, 0)})


class TestMaskowaniaTokenow(unittest.TestCase):
    def test_tokeny_udostepnien_nextcloud_zawsze_maskowane(self) -> None:
        przypadki = {
            "/s/aB3dE5gH7jK9mN1": "/s/:id", "/s/abcdefghijklmno": "/s/:id", "/index.php/s/abcdefghijklmno": "/index.php/s/:id",
            "/public.php/dav/files/abcdefghijklmno/plik.pdf": "/public.php/dav/files/:id/plik.pdf", "/nextcloud/index.php/s/abcdefghijklmno": "/nextcloud/index.php/s/:id",
            "/sklep/s/kategoria": "/sklep/s/kategoria", "/public.php/dav/plik": "/public.php/dav/plik",
        }
        for wejscie, oczekiwane in przypadki.items():
            self.assertEqual(sciezka_zadania(wejscie), oczekiwane, wejscie)

    def test_mieszany_token_od_12_znakow_i_jwt_tylko_z_prefiksem(self) -> None:
        przypadki = {
            "/p/Ab3dE5gH7jK9": "/p/:id", "/p/Ab3dE5gH7jK": "/p/Ab3dE5gH7jK", "/komornik.radomsko.trawinski": "/komornik.radomsko.trawinski",
            "/wypisz/eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U": "/wypisz/:id",
            "/a/jan.kowalski.nazwisko": "/a/jan.kowalski.nazwisko",
        }
        for wejscie, oczekiwane in przypadki.items():
            self.assertEqual(sciezka_zadania(wejscie), oczekiwane, wejscie)


if __name__ == "__main__":
    unittest.main()
