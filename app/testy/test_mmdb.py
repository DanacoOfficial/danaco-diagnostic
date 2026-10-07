import gzip
import http.server
import json
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from danaco_diagnostic import geolokalizacja
from danaco_diagnostic.geolokalizacja import AktualizacjaGeolokalizacji, Geolokalizacja, miesiac, poprzedni_miesiac
from danaco_diagnostic.mmdb import BazaMmdb, BladBazy

from . import mmdb_probny
from .podstawa import FalszywyZegar, PrzypadekZKatalogiem

REKORDY_MIASTA = {
    "8.8.8.0/24": {"city": {"names": {"en": "Mountain View"}}, "country": {"iso_code": "US", "names": {"en": "United States"}}, "location": {"latitude": 37.4, "longitude": -122.1}},
    "5.39.0.0/16": {"city": {"names": {"en": "Roubaix"}}, "country": {"iso_code": "FR", "names": {"en": "France"}}},
    "2001:41d0::/32": {"city": {"names": {"en": "Roubaix"}}, "country": {"iso_code": "FR", "names": {"en": "France"}}},
    "91.200.0.0/14": {"city": {"names": {"en": "Warsaw"}}, "country": {"iso_code": "PL", "names": {"en": "Poland"}}, "ciag": "x" * 300},
}
REKORDY_ASN = {
    "8.8.8.0/24": {"autonomous_system_number": 15169, "autonomous_system_organization": "Google LLC"},
    "5.39.0.0/16": {"autonomous_system_number": 16276, "autonomous_system_organization": "OVH SAS"},
    "2001:41d0::/32": {"autonomous_system_number": 16276, "autonomous_system_organization": "OVH SAS"},
}


class TestCzytnikaMmdb(PrzypadekZKatalogiem):
    def zapisz(self, nazwa: str = "baza.mmdb", **opcje) -> Path:
        sciezka = self.katalog / nazwa
        sciezka.write_bytes(mmdb_probny.zbuduj(REKORDY_MIASTA, **opcje))
        return sciezka

    def test_wyszukiwanie_ipv4_i_ipv6_dla_wszystkich_rozmiarow_rekordu(self) -> None:
        for rozmiar in (24, 28, 32):
            for wskazniki in (True, False):
                with self.subTest(rozmiar=rozmiar, wskazniki=wskazniki):
                    baza = BazaMmdb(self.zapisz(rozmiar_rekordu=rozmiar, wskazniki=wskazniki))
                    try:
                        self.assertEqual(baza.szukaj("8.8.8.8")["country"]["iso_code"], "US")
                        self.assertEqual(baza.szukaj("5.39.69.152")["city"]["names"]["en"], "Roubaix")
                        self.assertEqual(baza.szukaj("2001:41d0:8:8798::")["country"]["iso_code"], "FR")
                        self.assertEqual(baza.szukaj("91.201.5.5")["ciag"], "x" * 300)
                        self.assertEqual(baza.szukaj("8.8.8.8")["location"]["latitude"], 37.4)
                        self.assertIsNone(baza.szukaj("1.2.3.4"))
                        self.assertIsNone(baza.szukaj("2a00::1"))
                        self.assertIsNone(baza.szukaj("nie-adres"))
                        self.assertEqual(baza.szukaj("::ffff:8.8.8.8")["country"]["iso_code"], "US")
                    finally:
                        baza.zamknij()

    def test_metadane(self) -> None:
        baza = BazaMmdb(self.zapisz(typ="DBIP-City-Lite"))
        try:
            self.assertEqual((baza.typ, baza.rozmiar_rekordu, baza.wersja_ip), ("DBIP-City-Lite", 24, 6))
        finally:
            baza.zamknij()

    def test_baza_ipv4(self) -> None:
        sciezka = self.katalog / "v4.mmdb"
        sciezka.write_bytes(mmdb_probny.zbuduj({"8.8.8.0/24": {"a": "b"}}, wersja_ip=4))
        baza = BazaMmdb(sciezka)
        try:
            self.assertEqual(baza.szukaj("8.8.8.8"), {"a": "b"})
            self.assertIsNone(baza.szukaj("2001::1"))
        finally:
            baza.zamknij()

    def test_uszkodzone_pliki_sa_odrzucane(self) -> None:
        pusty = self.katalog / "pusty.mmdb"
        pusty.write_bytes(b"")
        with self.assertRaises(BladBazy):
            BazaMmdb(pusty)
        obcy = self.katalog / "obcy.mmdb"
        obcy.write_bytes(b"to nie jest baza" * 100)
        with self.assertRaises(BladBazy):
            BazaMmdb(obcy)
        poprawna = self.zapisz().read_bytes()
        ucieta = self.katalog / "ucieta.mmdb"
        ucieta.write_bytes(poprawna[: poprawna.index(mmdb_probny.ZNACZNIK) + 5])
        with self.assertRaises(BladBazy):
            BazaMmdb(ucieta)


class TestGeolokalizacji(PrzypadekZKatalogiem):
    def przygotuj(self) -> Path:
        katalog = self.katalog / "geo"
        katalog.mkdir()
        (katalog / geolokalizacja.PLIKI["miasto"]).write_bytes(mmdb_probny.zbuduj(REKORDY_MIASTA, typ="DBIP-City-Lite"))
        (katalog / geolokalizacja.PLIKI["asn"]).write_bytes(mmdb_probny.zbuduj(REKORDY_ASN, typ="DBIP-ASN-Lite (compat=GeoLite2-ASN)"))
        return katalog

    def test_kraj_miasto_i_dostawca(self) -> None:
        geo = Geolokalizacja(self.przygotuj())
        try:
            self.assertTrue(geo.dostepna)
            self.assertEqual(geo.szukaj("5.39.69.152"), geolokalizacja.Lokalizacja("FR", "Roubaix", 16276, "OVH SAS"))
            self.assertEqual(geo.szukaj("2001:41d0:8:8798::").kraj, "FR")
            self.assertEqual(geo.szukaj("91.201.5.5"), geolokalizacja.Lokalizacja("PL", "Warsaw", None, ""))
            self.assertEqual(geo.szukaj("1.2.3.4"), geolokalizacja.Lokalizacja("", "", None, ""))
        finally:
            geo.zamknij()

    def test_uszkodzony_fragment_bazy_nie_przerywa_wyszukiwania(self) -> None:
        geo = Geolokalizacja(self.przygotuj())
        try:
            with mock.patch.object(geo._bazy["miasto"], "szukaj", side_effect=BladBazy("Drzewo wyszukiwania bazy jest uszkodzone.")), \
                    mock.patch.object(geolokalizacja.dziennik, "blad_zrodla") as blad_zrodla:
                self.assertIsNone(geo.szukaj("5.39.69.152"))
            blad_zrodla.assert_called_once()
        finally:
            geo.zamknij()

    def test_bez_baz(self) -> None:
        geo = Geolokalizacja(self.katalog / "brak")
        self.assertFalse(geo.dostepna)
        self.assertIsNone(geo.szukaj("8.8.8.8"))

    def test_przeladowanie_po_podmianie_pliku(self) -> None:
        katalog = self.przygotuj()
        geo = Geolokalizacja(katalog)
        try:
            self.assertEqual(geo.szukaj("5.39.69.152").miasto, "Roubaix")
            nowe = dict(REKORDY_MIASTA)
            nowe["5.39.0.0/16"] = {"city": {"names": {"en": "Paris"}}, "country": {"iso_code": "FR"}}
            (katalog / "nowy.mmdb").write_bytes(mmdb_probny.zbuduj(nowe, typ="DBIP-City-Lite"))
            (katalog / "nowy.mmdb").replace(katalog / geolokalizacja.PLIKI["miasto"])
            geo.otworz()
            self.assertEqual(geo.szukaj("5.39.69.152").miasto, "Paris")
        finally:
            geo.zamknij()

    def test_miesiace(self) -> None:
        self.assertEqual(miesiac(1791000000), "2026-10")
        self.assertEqual(poprzedni_miesiac("2026-10"), "2026-09")
        self.assertEqual(poprzedni_miesiac("2026-01"), "2025-12")


class SerwerBaz:
    """Lokalny serwer HTTP podający pliki `.mmdb.gz` dla adresów w kształcie DB-IP; pozwala zasymulować błędy."""

    def __init__(self, tresci: dict[str, bytes | int]) -> None:
        self.tresci = tresci
        self.zadania: list[str] = []
        self.agenci: list[str | None] = []
        serwer = self

        class Obsluga(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                serwer.zadania.append(self.path)
                serwer.agenci.append(self.headers.get("User-Agent"))
                tresc = serwer.tresci.get(self.path.rsplit("/", 1)[-1])
                if tresc is None or isinstance(tresc, int):
                    self.send_response(tresc or 404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(tresc)))
                self.end_headers()
                self.wfile.write(tresc)

            def log_message(self, *_) -> None:
                return

        self.serwer = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Obsluga)
        self.port = self.serwer.server_address[1]
        threading.Thread(target=self.serwer.serve_forever, daemon=True).start()

    def zamknij(self) -> None:
        self.serwer.shutdown()
        self.serwer.server_close()


class TestAktualizacjiGeolokalizacji(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.zegar = FalszywyZegar(1791000000.0)  # 2026-10-03
        self.miasto = gzip.compress(mmdb_probny.zbuduj({"8.8.8.0/24": {"country": {"iso_code": "US"}}}, typ="DBIP-City-Lite"))
        self.asn = gzip.compress(mmdb_probny.zbuduj({"8.8.8.0/24": {"autonomous_system_number": 15169}}, typ="DBIP-ASN-Lite"))
        self.katalog_geo = self.katalog / "geo"

    def aktualizacja(self, serwer: SerwerBaz) -> AktualizacjaGeolokalizacji:
        podmiana = {
            "https://download.db-ip.com/free/": f"http://127.0.0.1:{serwer.port}/free/",
        }

        def otworz(adres: str, timeout: float):
            for z, na in podmiana.items():
                adres = adres.replace(z, na)
            return geolokalizacja.otworz_adres(adres, timeout)

        return AktualizacjaGeolokalizacji(self.katalog_geo, otworz, self.zegar)

    def serwer(self, **tresci) -> SerwerBaz:
        serwer = SerwerBaz(tresci)
        self.addCleanup(serwer.zamknij)
        return serwer

    def test_pierwsze_pobranie_i_brak_ponowienia_w_tym_samym_miesiacu(self) -> None:
        serwer = self.serwer(**{"dbip-city-lite-2026-10.mmdb.gz": self.miasto, "dbip-asn-lite-2026-10.mmdb.gz": self.asn})
        aktualizacja = self.aktualizacja(serwer)
        self.assertTrue(aktualizacja.potrzebna())
        self.assertTrue(aktualizacja.aktualizuj())
        self.assertEqual(aktualizacja.stan()["miesiac"], "2026-10")
        self.assertFalse(aktualizacja.potrzebna())
        self.assertFalse(aktualizacja.aktualizuj())
        self.assertEqual(len(serwer.zadania), 2)
        self.assertEqual(serwer.agenci, [geolokalizacja.NAGLOWEK_PROGRAMU] * 2)
        geo = Geolokalizacja(self.katalog_geo)
        try:
            self.assertEqual(geo.szukaj("8.8.8.8").kraj, "US")
        finally:
            geo.zamknij()
        self.assertEqual(sorted(p.name for p in self.katalog_geo.iterdir()), ["dbip-asn-lite.mmdb", "dbip-city-lite.mmdb", "geo-stan.json"])

    def test_nowy_miesiac_pobiera_ponownie(self) -> None:
        serwer = self.serwer(**{"dbip-city-lite-2026-10.mmdb.gz": self.miasto, "dbip-asn-lite-2026-10.mmdb.gz": self.asn,
                                "dbip-city-lite-2026-11.mmdb.gz": self.miasto, "dbip-asn-lite-2026-11.mmdb.gz": self.asn})
        aktualizacja = self.aktualizacja(serwer)
        self.assertTrue(aktualizacja.aktualizuj())
        self.zegar.przesun(40 * 86400)
        self.assertTrue(aktualizacja.potrzebna())
        self.assertTrue(aktualizacja.aktualizuj())
        self.assertEqual(aktualizacja.stan()["miesiac"], "2026-11")

    def test_brak_pliku_nowego_miesiaca_zostawia_poprzednia_baze(self) -> None:
        serwer = self.serwer(**{"dbip-city-lite-2026-10.mmdb.gz": self.miasto, "dbip-asn-lite-2026-10.mmdb.gz": self.asn})
        aktualizacja = self.aktualizacja(serwer)
        self.assertTrue(aktualizacja.aktualizuj())
        przed = (self.katalog_geo / "dbip-city-lite.mmdb").read_bytes()
        self.zegar.przesun(40 * 86400)
        self.assertFalse(aktualizacja.aktualizuj())
        self.assertEqual((self.katalog_geo / "dbip-city-lite.mmdb").read_bytes(), przed)
        stan = aktualizacja.stan()
        self.assertEqual(stan["miesiac"], "2026-10")
        self.assertIn("404", stan["blad"])
        self.assertFalse(aktualizacja.potrzebna())
        self.zegar.przesun(7 * 3600)
        self.assertTrue(aktualizacja.potrzebna())

    def test_uszkodzony_plik_nie_zastepuje_bazy(self) -> None:
        serwer = self.serwer(**{"dbip-city-lite-2026-10.mmdb.gz": self.miasto, "dbip-asn-lite-2026-10.mmdb.gz": self.asn,
                                "dbip-city-lite-2026-11.mmdb.gz": self.miasto[:-30], "dbip-asn-lite-2026-11.mmdb.gz": self.asn})
        aktualizacja = self.aktualizacja(serwer)
        self.assertTrue(aktualizacja.aktualizuj())
        przed = (self.katalog_geo / "dbip-city-lite.mmdb").read_bytes()
        self.zegar.przesun(40 * 86400)
        self.assertFalse(aktualizacja.aktualizuj())
        self.assertEqual((self.katalog_geo / "dbip-city-lite.mmdb").read_bytes(), przed)
        self.assertEqual(sorted(p.name for p in self.katalog_geo.iterdir()), ["dbip-asn-lite.mmdb", "dbip-city-lite.mmdb", "geo-stan.json"])

    def test_zla_baza_kontrolna_i_zly_typ(self) -> None:
        inny_kraj = gzip.compress(mmdb_probny.zbuduj({"8.8.8.0/24": {"country": {"iso_code": "DE"}}}, typ="DBIP-City-Lite"))
        zly_typ = gzip.compress(mmdb_probny.zbuduj({"8.8.8.0/24": {"country": {"iso_code": "US"}}}, typ="Inna-Baza"))
        for tresc in (inny_kraj, zly_typ):
            with self.subTest():
                serwer = self.serwer(**{"dbip-city-lite-2026-10.mmdb.gz": tresc, "dbip-asn-lite-2026-10.mmdb.gz": self.asn})
                aktualizacja = self.aktualizacja(serwer)
                self.assertFalse(aktualizacja.aktualizuj())
                self.assertIsNotNone(aktualizacja.stan()["blad"])
                self.assertFalse((self.katalog_geo / "dbip-city-lite.mmdb").exists())

    def test_bez_baz_probuje_poprzedni_miesiac(self) -> None:
        serwer = self.serwer(**{"dbip-city-lite-2026-09.mmdb.gz": self.miasto, "dbip-asn-lite-2026-09.mmdb.gz": self.asn})
        aktualizacja = self.aktualizacja(serwer)
        self.assertTrue(aktualizacja.aktualizuj())
        self.assertEqual(aktualizacja.stan()["miesiac"], "2026-09")

    def test_blad_polaczenia(self) -> None:
        def otworz(adres: str, timeout: float):
            raise urllib.error.URLError("brak sieci")
        aktualizacja = AktualizacjaGeolokalizacji(self.katalog_geo, otworz, self.zegar)
        self.assertFalse(aktualizacja.aktualizuj())
        self.assertIn("brak sieci", json.dumps(aktualizacja.stan()))


if __name__ == "__main__":
    unittest.main()
