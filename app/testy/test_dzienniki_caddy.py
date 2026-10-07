import gzip
import json
import unittest
from datetime import datetime

from danaco_diagnostic import dzienniki_caddy as d

from .odwiedziny_pomoc import CADDYFILE, CHROME, POCZATEK, dopisz, linia, spakuj
from .podstawa import PrzypadekZKatalogiem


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


if __name__ == "__main__":
    unittest.main()
