# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import gzip
import json
import struct
import unittest
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import caddy_logs as d

from .visits_help import CADDYFILE, CHROME, POCZATEK, dopisz, linia, spakuj
from .base import PrzypadekZKatalogiem


class TestParsowania(unittest.TestCase):
    def test_wpis_json(self) -> None:
        wpis = d.parsuj_wiersz(linia(POCZATEK + 0.25, ip="1.2.3.4", host="Example.PL:443", uri="/a?b=1", status=404, odsylacz="https://google.com/", jezyk="en"))
        self.assertIsNotNone(wpis)
        self.assertEqual((wpis.t, wpis.ip, wpis.host, wpis.metoda, wpis.uri, wpis.status), (POCZATEK + 0.25, "1.2.3.4", "example.pl", "GET", "/a?b=1", 404))
        self.assertEqual((wpis.agent, wpis.odsylacz, wpis.jezyk, wpis.typ_tresci, wpis.rozmiar), (CHROME, "https://google.com/", "en", "text/html; charset=utf-8", 1234))

    def test_adres_klienta_ma_pierwszenstwo_przed_adresem_polaczenia(self) -> None:
        surowe = json.loads(linia(POCZATEK))
        surowe["request"]["remote_ip"] = "10.0.0.1"
        surowe["request"]["client_ip"] = "203.0.113.5"
        self.assertEqual(d.parsuj_wiersz(json.dumps(surowe).encode()).ip, "203.0.113.5")
        del surowe["request"]["client_ip"]
        self.assertEqual(d.parsuj_wiersz(json.dumps(surowe).encode()).ip, "10.0.0.1")

    def test_format_konsolowy(self) -> None:
        zadanie = json.dumps({"request": {"remote_ip": "1.2.3.4", "client_ip": "1.2.3.4", "method": "GET", "host": "test.example.pl", "uri": "/", "headers": {}}, "status": 401})
        wpis = d.parsuj_wiersz(f"2026/10/05 01:08:06.015\t\x1b[34mINFO\x1b[0m\thttp.log.access.log2\thandled request\t{zadanie}\n".encode())
        self.assertIsNotNone(wpis)
        self.assertEqual((wpis.host, wpis.status, wpis.ip), ("test.example.pl", 401, "1.2.3.4"))
        self.assertAlmostEqual(wpis.t, datetime(2026, 10, 5, 1, 8, 6, 15000).timestamp(), places=3)

    def test_wiersze_niebedace_wpisami(self) -> None:
        for wiersz in (b"", b"to nie json", b"{}", b"[]", b'{"request": {}}', b'{"ts": 1, "status": 200, "request": {"host": "a.pl", "uri": "/"}}',
                       b'{"ts": "x", "status": 200, "request": {"remote_ip": "1.1.1.1", "host": "a.pl", "uri": "/"}}', b"a\tb\tc\td\tnie json", b'{"ts": 1, "status": true, "request": {}}'):
            with self.subTest(wiersz=wiersz):
                self.assertIsNone(d.parsuj_wiersz(wiersz))

    def test_wpis_bez_agenta_i_naglowkow(self) -> None:
        wpis = d.parsuj_wiersz(linia(POCZATEK, agent="", typ=""))
        self.assertEqual((wpis.agent, wpis.typ_tresci, wpis.odsylacz), ("", "", ""))


class TestKonfiguracji(PrzypadekZKatalogiem):
    def test_witryny_pomijaja_fragmenty_pomocnicze(self) -> None:
        self.assertEqual(d.witryny_z_tekstu(CADDYFILE), {"example.pl", "www.example.pl", "panel.example.pl", "test.example.pl"})

    def test_adresy_ze_schematem_i_portem_oraz_pomijane(self) -> None:
        tekst = "http://mail.example.pl, https://www.example.pl:443 {\n}\n*.example.pl {\n}\n:80 {\n}\n127.0.0.1:8080 {\n}\nlocalhost {\n}\n"
        self.assertEqual(d.witryny_z_tekstu(tekst), {"mail.example.pl", "www.example.pl"})

    def test_klamry_w_ciagach_i_zmiennych_nie_psuja_zagniezdzenia(self) -> None:
        tekst = 'a.example.pl {\n\trespond `{"x": "{"}` 200\n\t@m header_regexp Cookie "{$X:^$}"\n\thandle @m {\n\t\trespond "}"\n\t}\n}\nb.example.pl {\n}\n'
        self.assertEqual(d.witryny_z_tekstu(tekst), {"a.example.pl", "b.example.pl"})

    def test_import_ze_znakiem_wieloznacznym_pomija_kopie_zapasowe(self) -> None:
        katalog = self.katalog / "witryny"
        katalog.mkdir()
        (katalog / "a.caddy").write_text("a.example.pl {\n}\n", encoding="utf-8")
        (katalog / "b.caddy.przed-audytu").write_text("b.example.pl {\n}\n", encoding="utf-8")
        glowny = self.katalog / "Caddyfile"
        glowny.write_text(f"{{\n\temail x@example.pl\n}}\nimport {katalog}/*.caddy\nimport nazwa-fragmentu\n", encoding="utf-8")
        self.assertEqual(d.witryny_z_konfiguracji([glowny, self.katalog / "brak"]), {"a.example.pl"})


class TestPlikow(PrzypadekZKatalogiem):
    def test_znajdowanie_dziennikow_dostepu(self) -> None:
        for sciezka in ("proj/produkcja/caddy/a.access.log", "proj/test/caddy/b.access-2026-10-01T10-00-00.123-size.log.gz", "proj/produkcja/caddy/c.access-przed-2026-10-05T01-09.log",
                        "caddy/caddy.log", "proj/produkcja/caddy/x.access.log.bak", "proj/produkcja/inne/y.access.log", "a/b/c/d/e/f/g/caddy/gleboko.access.log"):
            plik = self.katalog / sciezka
            plik.parent.mkdir(parents=True, exist_ok=True)
            plik.write_bytes(b"x")
        znalezione = sorted(str(p.relative_to(self.katalog)) for p in d.znajdz_pliki([self.katalog]))
        self.assertEqual(znalezione, [
            "proj/produkcja/caddy/a.access.log", "proj/produkcja/caddy/c.access-przed-2026-10-05T01-09.log",
            "proj/test/caddy/b.access-2026-10-01T10-00-00.123-size.log.gz",
        ])

    def test_odcisk_wymaga_pelnego_pierwszego_wiersza(self) -> None:
        plik = self.katalog / "a.access.log"
        plik.write_bytes(linia(POCZATEK)[:-30])
        self.assertIsNone(d.odcisk_pliku(plik))
        dopisz(plik, linia(POCZATEK)[-30:])
        odcisk, t = d.odcisk_pliku(plik)
        self.assertEqual(t, POCZATEK)
        # Ten sam plik po rotacji i spakowaniu ma ten sam odcisk, a treść po rozpakowaniu ma ten sam rozmiar.
        dopisz(plik, linia(POCZATEK + 5))
        przemianowany = plik.rename(self.katalog / "a.access-2026-10-03T01-00-00.000.log")
        rozmiar = d.rozmiar_tresci(przemianowany)
        spakowany = spakuj(przemianowany)
        self.assertEqual(d.odcisk_pliku(spakowany)[0], odcisk)
        self.assertEqual(d.rozmiar_tresci(spakowany), rozmiar)

    def test_czytanie_od_pozycji_z_niepelnym_wierszem_na_koncu(self) -> None:
        plik = self.katalog / "a.access.log"
        pierwszy, drugi = linia(POCZATEK), linia(POCZATEK + 1)
        plik.write_bytes(pierwszy + drugi[:50])
        wiersze, pozycja = d.czytaj_wiersze(plik, 0, 1 << 20)
        self.assertEqual((wiersze, pozycja), ([pierwszy.rstrip(b"\n")], len(pierwszy)))
        dopisz(plik, drugi[50:])
        wiersze, pozycja = d.czytaj_wiersze(plik, pozycja, 1 << 20)
        self.assertEqual((wiersze, pozycja), ([drugi.rstrip(b"\n")], len(pierwszy) + len(drugi)))
        self.assertEqual(d.czytaj_wiersze(plik, pozycja, 1 << 20), ([], pozycja))

    def test_czytanie_porcjami_nie_gubi_wierszy(self) -> None:
        plik = self.katalog / "a.access.log"
        linie = [linia(POCZATEK + i, uri=f"/s{i}") for i in range(200)]
        dopisz(plik, *linie)
        odczytane: list[bytes] = []
        pozycja = 0
        while True:
            wiersze, nowa = d.czytaj_wiersze(plik, pozycja, 5000)
            if nowa == pozycja:
                break
            odczytane += wiersze
            pozycja = nowa
        self.assertEqual(odczytane, [x.rstrip(b"\n") for x in linie])

    def test_czytanie_spakowanego_od_pozycji_i_uciete_archiwum(self) -> None:
        plik = self.katalog / "a.access.log"
        linie = [linia(POCZATEK + i, uri=f"/s{i}") for i in range(50)]
        dopisz(plik, *linie)
        polowa = len(b"".join(linie[:20]))
        spakowany = spakuj(plik)
        wiersze, pozycja = d.czytaj_wiersze(spakowany, polowa, 1 << 20)
        self.assertEqual(len(wiersze), 30)
        self.assertEqual(wiersze[0], linie[20].rstrip(b"\n"))
        uciety = self.katalog / "b.access.log.gz"
        uciety.write_bytes(gzip.compress(b"".join(linie))[:-40])
        wiersze, _ = d.czytaj_wiersze(uciety, 0, 1 << 20)
        self.assertGreater(len(wiersze), 0)


class SledzonyPlik:
    """Otwarty plik dziennika z zapisem przeskoków (`seek`): przeskok w archiwum `.gz` oznacza rozpakowywanie od początku."""

    def __init__(self, plik: Any) -> None:
        self._plik = plik
        self.przeskoki: list[int] = []

    def seek(self, pozycja: int, *reszta: Any) -> int:
        self.przeskoki.append(pozycja)
        return self._plik.seek(pozycja, *reszta)

    def __getattr__(self, nazwa: str) -> Any:
        return getattr(self._plik, nazwa)


class TestCzytnikaWierszy(PrzypadekZKatalogiem):
    def pliki(self, tresc: bytes) -> list[Path]:
        """Ta sama treść jako zwykły plik i jako archiwum `.gz`."""
        zwykly = self.katalog / "a.access.log"
        zwykly.write_bytes(tresc)
        spakowany = self.katalog / "b.access.log.gz"
        spakowany.write_bytes(gzip.compress(tresc))
        return [zwykly, spakowany]

    def sledz_otwarcia(self) -> list[SledzonyPlik]:
        otwarte: list[SledzonyPlik] = []
        prawdziwa = d._otworz

        def otworz(sciezka: Path) -> SledzonyPlik:
            otwarte.append(SledzonyPlik(prawdziwa(sciezka)))
            return otwarte[-1]

        zalozenie = mock.patch.object(d, "_otworz", otworz)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        return otwarte

    def test_kolejne_porcje_to_jeden_strumien_bez_przewijania(self) -> None:
        linie = [linia(POCZATEK + i, uri=f"/s{i}") for i in range(200)]
        otwarte = self.sledz_otwarcia()
        for sciezka in self.pliki(b"".join(linie)):
            with self.subTest(plik=sciezka.name):
                otwarte.clear()
                odczytane: list[bytes] = []
                pozycja = 0
                with d.CzytnikWierszy(sciezka) as czytnik:
                    while True:
                        wiersze, nowa = czytnik.czytaj(pozycja, 5000)
                        if nowa == pozycja:
                            break
                        odczytane += wiersze
                        pozycja = nowa
                self.assertEqual(odczytane, [x.rstrip(b"\n") for x in linie])
                self.assertEqual(pozycja, len(b"".join(linie)))
                self.assertEqual(len(otwarte), 1)
                self.assertEqual(otwarte[0].przeskoki, [])

    def test_przeskok_na_inna_pozycje_przewija_i_zapomina_niedokonczony_wiersz(self) -> None:
        linie = [linia(POCZATEK + i, uri=f"/s{i}") for i in range(10)]
        poczatek_piatego = len(b"".join(linie[:5]))
        tresc = b"".join(linie) + linia(POCZATEK + 10)[:40]
        otwarte = self.sledz_otwarcia()
        for sciezka in self.pliki(tresc):
            with self.subTest(plik=sciezka.name):
                otwarte.clear()
                with d.CzytnikWierszy(sciezka) as czytnik:
                    wiersze, pozycja = czytnik.czytaj(0, 1 << 20)
                    self.assertEqual((wiersze, pozycja), ([x.rstrip(b"\n") for x in linie], len(b"".join(linie))))
                    # Do tej pory niedokończony wiersz czeka w czytniku; powrót na początek nie może się nim zanieczyścić.
                    self.assertEqual(czytnik.czytaj(0, 1 << 20), (wiersze, pozycja))
                    wiersze, pozycja = czytnik.czytaj(poczatek_piatego, 1 << 20)
                    self.assertEqual(wiersze, [x.rstrip(b"\n") for x in linie[5:]])
                    self.assertEqual(pozycja, len(b"".join(linie)))
                self.assertEqual(otwarte[0].przeskoki, [0, poczatek_piatego])

    def test_wiersz_dluzszy_niz_dopuszczalny_jest_pomijany_a_odczyt_idzie_dalej(self) -> None:
        poprawny = linia(POCZATEK)
        tresc = b"x" * 3000 + b"\n" + poprawny
        self.assertLess(len(poprawny), 1000)
        for sciezka in self.pliki(tresc):
            with self.subTest(plik=sciezka.name), mock.patch.object(d, "MAKS_DLUGOSC_WIERSZA_B", 1000):
                odczytane: list[bytes] = []
                pozycja = 0
                with d.CzytnikWierszy(sciezka) as czytnik:
                    for _ in range(10):
                        wiersze, nowa = czytnik.czytaj(pozycja, 1500)
                        if nowa == pozycja:
                            break
                        self.assertGreater(nowa, pozycja)
                        odczytane += wiersze
                        pozycja = nowa
                self.assertEqual(pozycja, len(tresc))
                self.assertEqual([x for x in odczytane if x], [poprawny.rstrip(b"\n")])

    def test_niedokonczony_wiersz_czeka_na_reszte_takze_bez_zadnego_konca_wiersza(self) -> None:
        pierwszy, drugi = linia(POCZATEK), linia(POCZATEK + 1)
        plik = self.katalog / "a.access.log"
        plik.write_bytes(pierwszy + drugi[:40])
        with d.CzytnikWierszy(plik) as czytnik:
            self.assertEqual(czytnik.czytaj(0, 1 << 20), ([pierwszy.rstrip(b"\n")], len(pierwszy)))
            self.assertEqual(czytnik.czytaj(len(pierwszy), 1 << 20), ([], len(pierwszy)))
            dopisz(plik, drugi[40:])
            self.assertEqual(czytnik.czytaj(len(pierwszy), 1 << 20), ([drugi.rstrip(b"\n")], len(pierwszy) + len(drugi)))
        krotki = self.katalog / "c.access.log"
        krotki.write_bytes(b"abc")
        with d.CzytnikWierszy(krotki) as czytnik:
            self.assertEqual(czytnik.czytaj(0, 1 << 20), ([], 0))
            dopisz(krotki, b"def\n")
            self.assertEqual(czytnik.czytaj(0, 1 << 20), ([b"abcdef"], 7))

    def test_uciete_archiwum_daje_poczatek_i_nie_rzuca_wyjatku_przy_kolejnym_odczycie(self) -> None:
        linie = [linia(POCZATEK + i, uri=f"/s{i}") for i in range(50)]
        uciety = self.katalog / "a.access.log.gz"
        uciety.write_bytes(gzip.compress(b"".join(linie))[:-40])
        with d.CzytnikWierszy(uciety) as czytnik:
            wiersze, pozycja = czytnik.czytaj(0, 1 << 20)
            self.assertGreater(len(wiersze), 0)
            self.assertEqual(wiersze, [x.rstrip(b"\n") for x in linie[:len(wiersze)]])
            self.assertEqual(czytnik.czytaj(pozycja, 1 << 20), ([], pozycja))


class TestRozmiaruTresci(PrzypadekZKatalogiem):
    def test_zwykly_plik_ma_rozmiar_pliku(self) -> None:
        plik = self.katalog / "a.access.log"
        dopisz(plik, linia(POCZATEK), linia(POCZATEK + 1))
        self.assertEqual(d.rozmiar_tresci(plik), plik.stat().st_size)

    def test_spakowany_jest_liczony_po_rozpakowaniu_porcjami(self) -> None:
        tresc = b"".join(linia(POCZATEK + i, uri=f"/s{i}") for i in range(100))
        archiwum = self.katalog / "a.access.log.gz"
        archiwum.write_bytes(gzip.compress(tresc))
        with mock.patch.object(d, "KAWALEK_ODCZYTU_B", 1000):
            self.assertEqual(d.rozmiar_tresci(archiwum), len(tresc))

    def test_spakowany_z_wieloma_czlonami_nie_zalezy_od_pola_isize(self) -> None:
        pierwszy = b"".join(linia(POCZATEK + i) for i in range(20))
        drugi = b"".join(linia(POCZATEK + 100 + i) for i in range(5))
        archiwum = self.katalog / "a.access.log.gz"
        archiwum.write_bytes(gzip.compress(pierwszy) + gzip.compress(drugi))
        self.assertEqual(struct.unpack("<I", archiwum.read_bytes()[-4:])[0], len(drugi))
        self.assertEqual(d.rozmiar_tresci(archiwum), len(pierwszy) + len(drugi))

    def test_archiwum_urwane_w_trakcie_pakowania_daje_liczbe_bajtow_do_miejsca_urwania(self) -> None:
        tresc = b"".join(linia(POCZATEK + i, uri=f"/s{i}") for i in range(100))
        uciete = gzip.compress(tresc)[:-30]
        archiwum = self.katalog / "a.access.log.gz"
        archiwum.write_bytes(uciete)
        oczekiwane = len(zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(uciete))
        self.assertGreater(oczekiwane, 0)
        self.assertLessEqual(oczekiwane, len(tresc))
        # Porcja mniejsza niż rozpakowana treść: odczyt `read` gubiłby ostatnią, niepełną porcję.
        with mock.patch.object(d, "KAWALEK_ODCZYTU_B", 1000):
            self.assertEqual(d.rozmiar_tresci(archiwum), oczekiwane)

    def test_puste_archiwum_nie_ma_tresci_a_uszkodzone_jest_bledem_odczytu(self) -> None:
        puste = self.katalog / "a.access.log.gz"
        puste.write_bytes(b"")
        self.assertEqual(d.rozmiar_tresci(puste), 0)
        uszkodzone = self.katalog / "b.access.log.gz"
        uszkodzone.write_bytes(b"to nie jest archiwum gzip")
        with self.assertRaises(OSError):
            d.rozmiar_tresci(uszkodzone)


if __name__ == "__main__":
    unittest.main()
