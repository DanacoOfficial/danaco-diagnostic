import errno
import gzip
import http.server
import json
import os
import threading
import types
import unittest
import urllib.error
import urllib.request
import zlib
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import geolokalizacja
from danaco_diagnostic.geolokalizacja import AktualizacjaGeolokalizacji, BladPobierania, Geolokalizacja, miesiac, pobierz_baze, poprzedni_miesiac
from danaco_diagnostic.mmdb import BazaMmdb, BladBazy, Dekoder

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

    def test_klucz_mapy_inny_niz_tekst_to_blad_bazy_a_nie_wyjatek_typu(self) -> None:
        # Mapa (0xE0) albo tablica (0x00 0x04) jako klucz mapy: dawniej `TypeError: unhashable type` wychodził poza `BladBazy`.
        for bajty in (bytes([0xE1, 0xE0, 0xA0]), bytes([0xE1, 0x00, 0x04, 0xA0])):
            with self.subTest(bajty=bajty.hex()), self.assertRaises(BladBazy):
                Dekoder(bajty, 0).dekoduj(0)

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
        threading.Thread(target=self.serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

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

    def test_nieprzewidziany_blad_sprawdzania_pobranej_bazy_jest_zapisany_jako_blad_pobierania(self) -> None:
        # Dawniej wyjątek spoza `BladBazy` (np. `TypeError` z dekodera) wychodził z `aktualizuj()` bez zapisu stanu, więc wątek pobierał
        # oba pliki (setki MB) co obieg pętli; teraz każdy błąd sprawdzania to `BladPobierania` z przerwą `PRZERWA_PO_BLEDZIE_S`.
        serwer = self.serwer(**{"dbip-city-lite-2026-10.mmdb.gz": self.miasto, "dbip-asn-lite-2026-10.mmdb.gz": self.asn})
        aktualizacja = self.aktualizacja(serwer)
        with mock.patch.object(geolokalizacja, "BazaMmdb", side_effect=TypeError("unhashable type: 'dict'")):
            self.assertFalse(aktualizacja.aktualizuj())
        self.assertIn("nie przeszła sprawdzenia", aktualizacja.stan()["blad"])
        self.assertFalse(aktualizacja.potrzebna(), "po błędzie sprawdzania następna próba dopiero po przerwie")
        self.assertEqual(sorted(p.name for p in self.katalog_geo.iterdir()), ["geo-stan.json"])
        self.zegar.przesun(geolokalizacja.PRZERWA_PO_BLEDZIE_S)
        self.assertTrue(aktualizacja.potrzebna())

    def test_nieudana_podmiana_drugiego_pliku_przywraca_pierwszy_i_zapisuje_blad(self) -> None:
        # Bez przywrócenia zostawałyby bazy z różnych miesięcy (miasto nowe, dostawcy stare) przy stanie z jednym miesiącem.
        inne_miasto = gzip.compress(mmdb_probny.zbuduj({"8.8.8.0/24": {"country": {"iso_code": "US"}}, "1.1.1.0/24": {"country": {"iso_code": "AU"}}}, typ="DBIP-City-Lite"))
        serwer = self.serwer(**{"dbip-city-lite-2026-10.mmdb.gz": self.miasto, "dbip-asn-lite-2026-10.mmdb.gz": self.asn,
                                "dbip-city-lite-2026-11.mmdb.gz": inne_miasto, "dbip-asn-lite-2026-11.mmdb.gz": self.asn})
        aktualizacja = self.aktualizacja(serwer)
        self.assertTrue(aktualizacja.aktualizuj())
        miasto_przed = (self.katalog_geo / "dbip-city-lite.mmdb").read_bytes()
        asn_przed = (self.katalog_geo / "dbip-asn-lite.mmdb").read_bytes()
        self.assertNotEqual(gzip.decompress(inne_miasto), miasto_przed)
        self.zegar.przesun(40 * 86400)
        prawdziwe = os.replace

        def podmiana(zrodlo, cel):
            if str(zrodlo).endswith(".nowy") and str(cel).endswith("dbip-asn-lite.mmdb"):
                raise OSError(errno.EIO, "dysk odmówił zapisu")
            return prawdziwe(zrodlo, cel)

        with mock.patch.object(geolokalizacja.os, "replace", podmiana):
            self.assertFalse(aktualizacja.aktualizuj())
        self.assertEqual((self.katalog_geo / "dbip-city-lite.mmdb").read_bytes(), miasto_przed)
        self.assertEqual((self.katalog_geo / "dbip-asn-lite.mmdb").read_bytes(), asn_przed)
        self.assertIn("podmienić", aktualizacja.stan()["blad"])
        self.assertEqual(aktualizacja.stan()["miesiac"], "2026-10")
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


class FalszywaOdpowiedz:
    """Odpowiedź HTTP podawana kawałkami po najwyżej `rozmiar` bajtów; każdy odczyt przesuwa zegar o `krok_s`."""

    def __init__(self, tresc: bytes, rozmiar: int = 1 << 20, zegar: FalszywyZegar | None = None, krok_s: float = 0.0) -> None:
        self._tresc = tresc
        self._polozenie = 0
        self._rozmiar = rozmiar
        self._zegar = zegar
        self._krok_s = krok_s
        self.odczyty = 0

    def __enter__(self) -> "FalszywaOdpowiedz":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read1(self, ile: int = -1) -> bytes:
        self.odczyty += 1
        if self._zegar is not None:
            self._zegar.przesun(self._krok_s)
        kawalek = self._tresc[self._polozenie:self._polozenie + min(ile, self._rozmiar)]
        self._polozenie += len(kawalek)
        return kawalek


class RejestrujacyRozpakowywacz:
    """Prawdziwy dekompresor gzip, który zapamiętuje rozmiar wyniku każdego wywołania `decompress`."""

    def __init__(self) -> None:
        self._obiekt = zlib.decompressobj(16 + zlib.MAX_WBITS)
        self.rozmiary: list[int] = []

    def decompress(self, dane: bytes, maks: int = 0) -> bytes:
        wynik = self._obiekt.decompress(dane, maks)
        self.rozmiary.append(len(wynik))
        return wynik

    def __getattr__(self, nazwa: str) -> Any:
        return getattr(self._obiekt, nazwa)


class TestPobieraniaBazy(PrzypadekZKatalogiem):
    def pobierz(self, odpowiedz: FalszywaOdpowiedz, **argumenty: Any) -> Path:
        cel = self.katalog / "baza.mmdb.nowy"
        pobierz_baze("https://download.example/baza.mmdb.gz", cel, lambda adres, timeout: odpowiedz, **argumenty)
        return cel

    def test_limit_calego_pobrania_jest_sprawdzany_po_kazdym_odczycie(self) -> None:
        zegar = FalszywyZegar(0.0)
        odpowiedz = FalszywaOdpowiedz(gzip.compress(b"a" * 10_000), rozmiar=1, zegar=zegar, krok_s=20.0)
        with self.assertRaisesRegex(BladPobierania, "dłużej niż dopuszczalne 100 s"):
            self.pobierz(odpowiedz, limit_s=100, zegar=zegar)
        # Serwer podający po bajcie na 20 s przekracza 100 s przy szóstym odczycie; bez sprawdzania po odczycie pobranie trwałoby godzinami.
        self.assertEqual(odpowiedz.odczyty, 6)

    def test_pobranie_w_limicie_czasu_konczy_sie_powodzeniem(self) -> None:
        zegar = FalszywyZegar(0.0)
        odpowiedz = FalszywaOdpowiedz(gzip.compress(b"a" * 10_000), rozmiar=1, zegar=zegar, krok_s=1.0)
        cel = self.pobierz(odpowiedz, limit_s=1000, zegar=zegar)
        self.assertEqual(cel.read_bytes(), b"a" * 10_000)

    def test_aktualizacja_z_wolnym_serwerem_zapisuje_blad_i_nie_zostawia_plikow(self) -> None:
        zegar_pobierania = FalszywyZegar(0.0)
        tresc = gzip.compress(mmdb_probny.zbuduj({"8.8.8.0/24": {"country": {"iso_code": "US"}}}, typ="DBIP-City-Lite"))

        def otworz(adres: str, timeout: float) -> FalszywaOdpowiedz:
            return FalszywaOdpowiedz(tresc, rozmiar=1, zegar=zegar_pobierania, krok_s=60.0)

        katalog_geo = self.katalog / "geo"
        aktualizacja = AktualizacjaGeolokalizacji(katalog_geo, otworz, FalszywyZegar(1791000000.0), limit_pobierania_s=300, zegar_pobierania=zegar_pobierania)
        self.assertFalse(aktualizacja.aktualizuj())
        self.assertIn("dłużej niż dopuszczalne 300 s", aktualizacja.stan()["blad"])
        self.assertEqual(sorted(p.name for p in katalog_geo.iterdir()), ["geo-stan.json"])

    def test_rozpakowanie_porcji_jest_ograniczone_a_tresc_zachowana(self) -> None:
        oryginal = b"0123456789abcdef" * 4096
        rozpakowywacze: list[RejestrujacyRozpakowywacz] = []

        def nowy_rozpakowywacz(*_: Any) -> RejestrujacyRozpakowywacz:
            rozpakowywacze.append(RejestrujacyRozpakowywacz())
            return rozpakowywacze[-1]

        zalozony_zlib = types.SimpleNamespace(decompressobj=nowy_rozpakowywacz, MAX_WBITS=zlib.MAX_WBITS, error=zlib.error)
        with mock.patch.object(geolokalizacja, "zlib", zalozony_zlib), mock.patch.object(geolokalizacja, "KAWALEK_B", 1024):
            cel = self.pobierz(FalszywaOdpowiedz(gzip.compress(oryginal)))
        self.assertEqual(cel.read_bytes(), oryginal)
        self.assertEqual(len(rozpakowywacze), 1)
        # Skromne archiwum rozpakowuje się do 64 KiB, ale jedno wywołanie nie zwraca więcej niż 1 KiB.
        self.assertLessEqual(max(rozpakowywacze[0].rozmiary), 1024)
        self.assertGreaterEqual(len(rozpakowywacze[0].rozmiary), 64)

    def test_rozpakowany_plik_wiekszy_niz_dopuszczalny_przerywa_pobieranie_wczesnie(self) -> None:
        bomba = gzip.compress(b"\0" * 5_000_000)
        with mock.patch.object(geolokalizacja, "KAWALEK_B", 1024), mock.patch.object(geolokalizacja, "MAKS_ROZPAKOWANE_B", 10_000):
            with self.assertRaisesRegex(BladPobierania, "Rozpakowany plik jest większy niż dopuszczalny"):
                self.pobierz(FalszywaOdpowiedz(bomba))
        # Rozpakowanie jest przerwane po przekroczeniu limitu, a nie dopiero po wytworzeniu całych 5 MB.
        self.assertLessEqual((self.katalog / "baza.mmdb.nowy").stat().st_size, 10_000)

    def test_pobrany_plik_wiekszy_niz_dopuszczalny(self) -> None:
        with mock.patch.object(geolokalizacja, "MAKS_POBRANE_B", 100):
            with self.assertRaisesRegex(BladPobierania, "Pobierany plik jest większy niż dopuszczalny"):
                self.pobierz(FalszywaOdpowiedz(gzip.compress(os.urandom(500)), rozmiar=50))

    def test_uciete_archiwum_to_blad_pobierania(self) -> None:
        with self.assertRaisesRegex(BladPobierania, "ucięty"):
            self.pobierz(FalszywaOdpowiedz(gzip.compress(os.urandom(500))[:-20]))


if __name__ == "__main__":
    unittest.main()
