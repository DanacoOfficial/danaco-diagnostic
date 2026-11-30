# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import contextlib
import io
import json
import subprocess
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.parse import urlencode

from danaco_diagnostic import __main__ as glowny
from danaco_diagnostic import sales_nbp
from danaco_diagnostic.sales import Sales, ocena_swiezosci, sprawdz_zadanie_workera, transport_workera
from danaco_diagnostic.sales_stripe import BladStripe
from danaco_diagnostic.sales_cache import SalesCache
from danaco_diagnostic.settings import STRIPE_KEY_DEFAULT, BladUstawien, SalesEkancelariaSettings, z_slownika
from danaco_diagnostic.authentication import BladAkcji

from .base import ustawienia_probne
from .sales_helpers import (
    KLUCZ_OGRANICZONY_PRODUKCYJNY,
    KLUCZ_OGRANICZONY_TESTOWY,
    KLUCZ_PELNY_PRODUKCYJNY,
    TERAZ,
    MockStripe,
    transport_nbp,
    zapisz_klucz,
)
from .test_server import PodstawaSerwera


class Zegar:
    def __init__(self, start: float = TERAZ) -> None:
        self.teraz = start

    def __call__(self) -> float:
        return self.teraz


class PodstawaSprzedazy(unittest.TestCase):
    def setUp(self) -> None:
        self.katalog = Path(tempfile.mkdtemp(prefix="sales-usluga-"))
        self.addCleanup(shutil.rmtree, self.katalog, ignore_errors=True)
        self.klucz = zapisz_klucz(self.katalog / "sekrety", KLUCZ_OGRANICZONY_TESTOWY)
        self.zegar = Zegar()
        self.stripe = MockStripe()
        self.zapytania_nbp: list[str] = []

    def ustawienia(self, nazwa: str = "a", **sales: Any):
        pola = {"stripe": {"key_file": str(self.klucz)}} | sales
        return ustawienia_probne(self.katalog / nazwa, sales=pola)

    def usluga(self, ust=None, **kwargs: Any) -> Sales:
        ust = ust or self.ustawienia()
        return Sales(lambda: ust, zegar=self.zegar, transport_stripe=self.stripe, transport_nbp=transport_nbp(self.zapytania_nbp), **kwargs)


class TestUstawienia(unittest.TestCase):
    def test_domyslne_wartosci_dzialaja_bez_sekcji_w_pliku(self) -> None:
        ust = z_slownika({"wyjscie": "/tmp/x"})
        self.assertEqual((ust.sales.server, ust.sales.history_days, ust.sales.ttl_s, ust.sales.ekancelaria), ("danaco-nexus", 70, 150, SalesEkancelariaSettings()))
        self.assertTrue(ust.sales.stripe.allow_full_key)
        self.assertEqual(ust.sales.stripe.key_file, STRIPE_KEY_DEFAULT)
        self.assertTrue(str(STRIPE_KEY_DEFAULT).endswith("danaco-nexus-1.0/nexus-home/production/secrets/stripe-key"))
        self.assertEqual((ust.sales.ekancelaria.server, ust.sales.ekancelaria.enabled, str(ust.sales.ekancelaria.secret_file)), ("danaco-server", True, "/etc/danaco/secrets/e-kancelaria-app/worker-secret"))
        self.assertEqual([p.id for p in ust.sales.platforms], ["e-kancelaria", "lex", "nexus"])

    def test_wlasne_platformy_i_ekancelaria(self) -> None:
        ust = z_slownika({"wyjscie": "/tmp/x", "sales": {
            "ekancelaria": {"url": "https://api.e-kancelaria.app/", "secret_file": "/tmp/sekret"},
            "platforms": [{"id": "nowa", "name": "Nowa", "hosts": ["nowa.pl"], "markers": {"app": "nowa"}, "words": ["Nowa"]}],
        }})
        self.assertEqual(ust.sales.ekancelaria.url, "https://api.e-kancelaria.app")
        self.assertEqual(ust.sales.platforms[0].slowa, ("nowa",))

    def test_niepoprawne_ustawienia_sa_odrzucane(self) -> None:
        for sales in ({"unknown": 1}, {"stripe": {"key": "x"}}, {"enabled": "tak"}, {"server": "X"}, {"platforms": []}, {"platforms": [{"id": "inne"}]},
                         {"platforms": [{"id": "a"}, {"id": "a"}]}, {"history_days": 10}, {"stripe": {"key_file": "wzgledna"}}, {"stripe": {"allow_full_key": "tak"}}):
            with self.subTest(sales=sales), self.assertRaises(BladUstawien):
                z_slownika({"wyjscie": "/tmp/x", "sales": sales})


class TestOdczyt(PodstawaSprzedazy):
    def test_przeglad_na_serwerze_z_kluczem(self) -> None:
        wynik = self.usluga().lokalnie("overview", {"okres": "7"})
        self.assertTrue(wynik["ok"])
        self.assertEqual(wynik["tryb"], "test")
        self.assertEqual(wynik["okresy"]["7"]["biezace"]["transakcje"], 5)
        self.assertEqual(wynik["swiezosc"]["stan"], "current")
        self.assertEqual(wynik["swiezosc"]["pobrano"], TERAZ)
        self.assertEqual(wynik["waluta"], "PLN")

    def test_klucz_nie_trafia_do_odpowiedzi_ani_do_pamieci_podrecznej(self) -> None:
        usluga = self.usluga()
        wynik = usluga.lokalnie("overview", {"okres": "30"})
        self.assertNotIn(KLUCZ_OGRANICZONY_TESTOWY, json.dumps(wynik))
        plik = self.katalog / "a" / "wyjscie" / "data" / "sales" / "pamiec.json"
        self.assertTrue(plik.exists())
        self.assertNotIn(KLUCZ_OGRANICZONY_TESTOWY, plik.read_text(encoding="utf-8"))
        self.assertEqual(plik.stat().st_mode & 0o777, 0o600)
        for kto in ("kowalski", "example.com", "anna.nowak"):
            self.assertNotIn(kto, plik.read_text(encoding="utf-8"))

    def test_druga_prosba_w_czasie_waznosci_nie_pyta_stripe(self) -> None:
        usluga = self.usluga()
        usluga.lokalnie("overview", {"okres": "7"})
        zapytan = len(self.stripe.zapytania)
        self.zegar.teraz += 100
        usluga.lokalnie("transactions", {"okres": "7"})
        usluga.lokalnie("subscriptions", {"okres": "7"})
        self.assertEqual(len(self.stripe.zapytania), zapytan)

    def test_po_uplywie_waznosci_odczyt_jest_ponawiany(self) -> None:
        usluga = self.usluga()
        usluga.lokalnie("overview", {"okres": "7"})
        zapytan = len(self.stripe.zapytania)
        self.zegar.teraz += 151
        wynik = usluga.lokalnie("overview", {"okres": "7"})
        self.assertGreater(len(self.stripe.zapytania), zapytan)
        self.assertEqual(wynik["swiezosc"]["pobrano"], TERAZ + 151)

    def test_ponowny_odczyt_nie_pobiera_kursow_ponownie_gdy_sa_w_pamieci(self) -> None:
        usluga = self.usluga()
        usluga.lokalnie("overview", {"okres": "7"})
        pierwsze = len(self.zapytania_nbp)
        self.assertGreaterEqual(pierwsze, 1)
        self.zegar.teraz += 200
        usluga.lokalnie("overview", {"okres": "7"})
        self.assertEqual(len(self.zapytania_nbp), pierwsze)

    def test_wymuszone_odswiezenie_ma_odstep(self) -> None:
        usluga = self.usluga()
        usluga.lokalnie("overview", {"okres": "7"})
        zapytan = len(self.stripe.zapytania)
        self.zegar.teraz += 5
        usluga.lokalnie("overview", {"okres": "7", "wymus": "1"})
        self.assertEqual(len(self.stripe.zapytania), zapytan)
        self.zegar.teraz += 20
        usluga.lokalnie("overview", {"okres": "7", "wymus": "1"})
        self.assertGreater(len(self.stripe.zapytania), zapytan)

    def test_awaria_stripe_pokazuje_ostatni_odczyt_jako_nieaktualny(self) -> None:
        usluga = self.usluga()
        usluga.lokalnie("overview", {"okres": "7"})
        self.stripe.awaria = (500, {"error": {"message": "boom"}})
        self.zegar.teraz += 400
        with mock.patch("danaco_diagnostic.sales_stripe.time.sleep"):
            wynik = usluga.lokalnie("overview", {"okres": "7"})
        self.assertEqual(wynik["swiezosc"]["stan"], "stale")
        self.assertIn("Stripe", wynik["blad_odswiezenia"])
        self.assertEqual(wynik["okresy"]["7"]["biezace"]["transakcje"], 5)

    def test_awaria_stripe_bez_pamieci_to_blad(self) -> None:
        self.stripe.awaria = (401, {"error": {"message": "Invalid API Key provided: " + KLUCZ_OGRANICZONY_TESTOWY}})
        with self.assertRaises(BladAkcji) as w:
            self.usluga().lokalnie("overview", {"okres": "7"})
        self.assertEqual(w.exception.kod, "stripe-denied")
        self.assertNotIn("rk_test", w.exception.komunikat)

    def test_pamiec_przezywa_restart_uslugi(self) -> None:
        self.usluga().lokalnie("overview", {"okres": "7"})
        self.stripe.awaria = (500, {})
        nowa = self.usluga()
        self.zegar.teraz += 60
        wynik = nowa.lokalnie("overview", {"okres": "7"})
        self.assertEqual(wynik["okresy"]["7"]["biezace"]["transakcje"], 5)
        self.assertEqual(wynik["swiezosc"]["stan"], "current")

    def test_brak_klucza_klucz_pelny_i_zly_klucz(self) -> None:
        self.klucz.unlink()
        with self.assertRaises(BladAkcji) as brak:
            self.usluga().lokalnie("overview", {})
        self.assertEqual(brak.exception.kod, "stripe-no-key")
        zapisz_klucz(self.katalog / "sekrety", KLUCZ_PELNY_PRODUKCYJNY)
        with self.assertRaises(BladAkcji) as pelny:
            self.usluga(self.ustawienia("bez-zgody", stripe={"key_file": str(self.klucz), "allow_full_key": False})).lokalnie("overview", {})
        self.assertEqual(pelny.exception.kod, "stripe-full-key")
        self.assertEqual(len(self.stripe.zapytania), 0)
        stan = self.usluga().lokalnie("state", {})
        self.assertEqual((stan["stan"], stan["klucz_ograniczony"], stan["tryb"]), ("ok", False, "live"))

    def test_tryb_produkcyjny_jest_rozpoznany(self) -> None:
        zapisz_klucz(self.katalog / "sekrety", KLUCZ_OGRANICZONY_PRODUKCYJNY)
        stan = self.usluga().lokalnie("state", {})
        self.assertEqual((stan["stan"], stan["tryb"], stan["klucz_ograniczony"]), ("ok", "live", True))

    def test_stan_bez_zapytan_do_stripe(self) -> None:
        stan = self.usluga().lokalnie("state", {})
        self.assertEqual(len(self.stripe.zapytania), 0)
        self.assertEqual((stan["stan"], stan["tryb"], stan["plik_klucza"]), ("ok", "test", "stripe-readonly-key"))
        self.assertNotIn("swiezosc", stan)

    def test_wylaczona_strona(self) -> None:
        with self.assertRaises(BladAkcji) as w:
            self.usluga(self.ustawienia(enabled=False)).lokalnie("overview", {})
        self.assertEqual(w.exception.kod, "sales-disabled")

    def test_nieznane_zestawienie_i_okres(self) -> None:
        usluga = self.usluga()
        for nazwa, parametry in (("nieznane", {}), ("overview", {"okres": "rok"}), ("subscriptions", {"okres": "wszystko"}), ("transactions", {"status": "x"})):
            with self.subTest(nazwa=nazwa), self.assertRaises(BladAkcji):
                usluga.lokalnie(nazwa, parametry)

    def test_obciete_listy_daja_ostrzezenie(self) -> None:
        self.stripe = MockStripe(rozmiar_strony=1)
        with mock.patch("danaco_diagnostic.sales.pobierz_dane", wraps=lambda klient, od: __import__("danaco_diagnostic.sales_stripe", fromlist=["x"]).pobierz_dane(klient, od, maks_stron=2)):
            wynik = self.usluga().lokalnie("overview", {"okres": "30"})
        self.assertTrue(any("obcięta" in o for o in wynik["ostrzezenia"]))

    def test_ostrzezenie_o_braku_kursu_nbp(self) -> None:
        def zepsuty(adres: str, limit: float) -> tuple[int, bytes]:
            return 0, b""

        ust = self.ustawienia()
        usluga = Sales(lambda: ust, zegar=self.zegar, transport_stripe=self.stripe, transport_nbp=zepsuty)
        wynik = usluga.lokalnie("overview", {"okres": "7"})
        self.assertTrue(any("NBP" in o for o in wynik["ostrzezenia"]))
        self.assertEqual(wynik["okresy"]["7"]["biezace"]["bez_kursu"], 1)


class TestPamiec(unittest.TestCase):
    def test_zapis_atomowy_i_odczyt(self) -> None:
        katalog = Path(tempfile.mkdtemp(prefix="sales-pamiec-"))
        self.addCleanup(shutil.rmtree, katalog, ignore_errors=True)
        pamiec = SalesCache(katalog / "d", lambda: 123.0)
        self.assertIsNone(pamiec.odczytaj())
        pamiec.zapisz({"oplaty": []}, "test", {"USD": {"2026-10-20": "3.9"}}, 100)
        nowa = SalesCache(katalog / "d", lambda: 999.0)
        wpis = nowa.odczytaj()
        self.assertEqual((wpis["pobrano"], wpis["tryb"], wpis["kursy"]["USD"]["2026-10-20"]), (123.0, "test", "3.9"))
        self.assertEqual(sorted(p.name for p in (katalog / "d").iterdir()), ["pamiec.json"])
        self.assertEqual((katalog / "d").stat().st_mode & 0o777, 0o700)

    def test_uszkodzony_plik_to_brak_pamieci(self) -> None:
        katalog = Path(tempfile.mkdtemp(prefix="sales-pamiec-"))
        self.addCleanup(shutil.rmtree, katalog, ignore_errors=True)
        (katalog / "pamiec.json").write_text("{nie json", encoding="utf-8")
        self.assertIsNone(SalesCache(katalog, lambda: 1.0).odczytaj())
        (katalog / "pamiec.json").write_text(json.dumps({"wersja": 99, "dane": {}, "pobrano": 1}), encoding="utf-8")
        self.assertIsNone(SalesCache(katalog, lambda: 1.0).odczytaj())

    def test_blad_zapisu_nie_przerywa_pracy(self) -> None:
        pamiec = SalesCache(Path("/proc/nie-ma/sales"), lambda: 5.0)
        wpis = pamiec.zapisz({"oplaty": []}, "live", {}, 1)
        self.assertEqual(pamiec.odczytaj(), wpis)

    def test_ocena_swiezosci(self) -> None:
        self.assertEqual(ocena_swiezosci(None, 100, 150)["stan"], "none")
        self.assertEqual(ocena_swiezosci(0, 100, 150)["stan"], "current")
        self.assertEqual(ocena_swiezosci(0, 151, 150)["stan"], "stale")


class TestNBP(unittest.TestCase):
    def test_kurs_z_ostatniego_dnia_z_notowaniem_przed_data(self) -> None:
        kursy = sales_nbp.KursyNBP(transport_nbp())
        kursy.przygotuj({"USD"}, date(2026, 10, 17), date(2026, 10, 21))
        # niedziela 18.10 → piątek 16.10; wtorek 20.10 → poniedziałek 19.10
        self.assertEqual(kursy.kurs("usd", date(2026, 10, 18)), (sales_nbp.Decimal("3.91"), "2026-10-16"))
        self.assertEqual(kursy.kurs("USD", date(2026, 10, 20))[1], "2026-10-19")
        self.assertEqual(kursy.kurs("PLN", date(2026, 10, 20))[0], 1)

    def test_przeliczenie_na_grosze_z_zaokragleniem(self) -> None:
        kursy = sales_nbp.KursyNBP(transport_nbp())
        kursy.przygotuj({"USD"}, date(2026, 10, 17), date(2026, 10, 21))
        self.assertEqual(kursy.na_zlote(2000, "USD", date(2026, 10, 18)), (7820, sales_nbp.Decimal("3.91")))
        self.assertEqual(kursy.na_zlote(1999, "usd", date(2026, 10, 18))[0], 7816)
        self.assertEqual(kursy.na_zlote(1234, "PLN", date(2026, 10, 18)), (1234, sales_nbp.Decimal(1)))

    def test_waluta_spoza_tabeli_a_i_brak_odpowiedzi(self) -> None:
        kursy = sales_nbp.KursyNBP(transport_nbp())
        kursy.przygotuj({"XYZ"}, date(2026, 10, 1), date(2026, 10, 21))
        self.assertIsNone(kursy.kurs("XYZ", date(2026, 10, 18)))
        self.assertEqual(kursy.na_zlote(100, "XYZ", date(2026, 10, 18)), (0, None))
        self.assertTrue(any("XYZ" in b for b in kursy.bledy))
        sieciowy = sales_nbp.KursyNBP(lambda a, limit: (0, b""))
        sieciowy.przygotuj({"EUR"}, date(2026, 10, 1), date(2026, 10, 21))
        self.assertIsNone(sieciowy.kurs("EUR", date(2026, 10, 18)))

    def test_zapytania_nie_powtarzaja_sie_dla_pokrytego_zakresu(self) -> None:
        zapytania: list[str] = []
        kursy = sales_nbp.KursyNBP(transport_nbp(zapytania))
        kursy.przygotuj({"USD", "EUR"}, date(2026, 10, 1), date(2026, 10, 21))
        kursy.przygotuj({"USD"}, date(2026, 10, 5), date(2026, 10, 20))
        self.assertEqual(len(zapytania), 2)
        self.assertTrue(all("/?format=json" in z for z in zapytania))

    def test_dlugi_zakres_jest_dzielony_na_porcje(self) -> None:
        zapytania: list[str] = []
        kursy = sales_nbp.KursyNBP(transport_nbp(zapytania))
        kursy.przygotuj({"USD"}, date(2025, 6, 1), date(2026, 10, 21))
        self.assertGreaterEqual(len(zapytania), 2)


class TestDwaSerwery(PodstawaSprzedazy):
    def ustawienia_zdalne(self):
        return ustawienia_probne(self.katalog / "web", serwer="danaco-server", serwer_akcji="danaco-server", sales={"stripe": {"key_file": str(self.klucz)}},
                                 sasiedzi=[{"serwer": "danaco-nexus", "adresy": [], "ssh": "danaco-nexus", "ssh_konto": "admin"}])

    def gotowy_wynik(self, **dodatki: Any):
        return subprocess.CompletedProcess([], 0, stdout=json.dumps({"ok": True, "okres": "7", "swiezosc": {"stan": "current", "pobrano": TERAZ}, **dodatki}).encode(), stderr=b"")

    def test_serwer_bez_klucza_pyta_serwer_nexus_przez_ssh(self) -> None:
        ust = self.ustawienia_zdalne()
        usluga = self.usluga(ust)
        with mock.patch("danaco_diagnostic.sales.subprocess.run", return_value=self.gotowy_wynik(okresy={})) as uruchom:
            wynik = usluga.wykonaj("overview", {"okres": "7", "wymus": "1"})
        self.assertTrue(wynik["ok"])
        polecenie = uruchom.call_args.args[0]
        self.assertEqual(polecenie[-1], "sudo -n /usr/local/sbin/danaco-diagnostic sales overview -")
        self.assertIn("danaco-nexus", polecenie)
        self.assertEqual(json.loads(uruchom.call_args.kwargs["input"]), {"okres": "7", "wymus": "1"})
        self.assertNotIn("7", polecenie[-1].replace("overview", ""))
        self.assertEqual(len(self.stripe.zapytania), 0, "serwer bez klucza nie rozmawia ze Stripe")

    def test_krotka_pamiec_powtorzen(self) -> None:
        usluga = self.usluga(self.ustawienia_zdalne())
        with mock.patch("danaco_diagnostic.sales.subprocess.run", return_value=self.gotowy_wynik()) as uruchom:
            usluga.wykonaj("overview", {"okres": "7"})
            usluga.wykonaj("overview", {"okres": "7"})
            usluga.wykonaj("overview", {"okres": "30"})
        self.assertEqual(uruchom.call_count, 2)

    def test_brak_serwera_pokazuje_ostatni_wynik_jako_nieaktualny(self) -> None:
        usluga = self.usluga(self.ustawienia_zdalne())
        with mock.patch("danaco_diagnostic.sales.subprocess.run", return_value=self.gotowy_wynik()):
            usluga.wykonaj("overview", {"okres": "7", "wymus": "1"})
        with mock.patch("danaco_diagnostic.sales.subprocess.run", side_effect=subprocess.TimeoutExpired("ssh", 90)):
            wynik = usluga.wykonaj("overview", {"okres": "7", "wymus": "1"})
        self.assertEqual((wynik["swiezosc"]["stan"], wynik["swiezosc"]["z_pamieci"]), ("stale", True))
        self.assertIn("nie odpowiedział", wynik["blad_odswiezenia"])

    def test_brak_serwera_bez_pamieci_to_blad(self) -> None:
        usluga = self.usluga(self.ustawienia_zdalne())
        with mock.patch("danaco_diagnostic.sales.subprocess.run", side_effect=subprocess.TimeoutExpired("ssh", 90)), self.assertRaises(BladAkcji) as w:
            usluga.wykonaj("overview", {})
        self.assertEqual(w.exception.kod, "serwer-niedostepny")

    def test_kody_bledow_klucza_przechodza_przez_ssh(self) -> None:
        usluga = self.usluga(self.ustawienia_zdalne())
        odpowiedz = subprocess.CompletedProcess([], 1, stdout=json.dumps({"ok": False, "kod": "stripe-no-key", "komunikat": "Brak klucza."}).encode(), stderr=b"")
        with mock.patch("danaco_diagnostic.sales.subprocess.run", return_value=odpowiedz), self.assertRaises(BladAkcji) as w:
            usluga.wykonaj("overview", {})
        self.assertEqual((w.exception.kod, w.exception.komunikat), ("stripe-no-key", "Brak klucza."))
        obca = subprocess.CompletedProcess([], 1, stdout=json.dumps({"ok": False, "kod": "cos-obcego", "komunikat": "x"}).encode(), stderr=b"")
        with mock.patch("danaco_diagnostic.sales.subprocess.run", return_value=obca), self.assertRaises(BladAkcji) as w:
            usluga.wykonaj("transactions", {})
        self.assertEqual(w.exception.kod, "serwer-niedostepny")

    def test_serwer_nexus_nie_jest_polaczony(self) -> None:
        ust = ustawienia_probne(self.katalog / "web2", serwer="danaco-server", sales={})
        with self.assertRaises(BladAkcji) as w:
            self.usluga(ust).wykonaj("overview", {})
        self.assertEqual(w.exception.kod, "serwer-nieznany")

    def uruchom_polecenie(self, plik: Path, zestawienie: str, parametry: str) -> tuple[int, Any]:
        wyjscie = io.StringIO()
        wejscie = mock.Mock(buffer=io.BytesIO((parametry + "\n").encode("utf-8")))
        with contextlib.redirect_stdout(wyjscie), mock.patch.object(glowny.sys, "stdin", wejscie):
            kod = glowny.main(["--ustawienia", str(plik), "sales", zestawienie, "-"])
        return kod, json.loads(wyjscie.getvalue())

    def test_polecenie_sales_na_serwerze_z_kluczem(self) -> None:
        plik = self.katalog / "ustawienia.json"
        plik.write_text(json.dumps({"serwer": "danaco-nexus", "wyjscie": str(self.katalog / "wyjscie"), "sales": {"stripe": {"key_file": str(self.klucz)}}}), encoding="utf-8")
        with mock.patch("danaco_diagnostic.sales_nbp.transport_nbp", transport_nbp()):
            with mock.patch("danaco_diagnostic.sales.KlientStripe", wraps=lambda klucz, transport, wersja: __import__("danaco_diagnostic.sales_stripe", fromlist=["x"]).KlientStripe(klucz, self.stripe, wersja)):
                kod, wynik = self.uruchom_polecenie(plik, "state", "{}")
        self.assertEqual((kod, wynik["ok"], wynik["stan"], wynik["tryb"]), (0, True, "ok", "test"))

    def test_polecenie_zwraca_blad_jako_json_z_kodem_1(self) -> None:
        plik = self.katalog / "ustawienia.json"
        plik.write_text(json.dumps({"serwer": "danaco-nexus", "wyjscie": str(self.katalog / "wyjscie"), "sales": {"stripe": {"key_file": str(self.katalog / "nie-ma")}}}), encoding="utf-8")
        kod, wynik = self.uruchom_polecenie(plik, "overview", "{}")
        self.assertEqual((kod, wynik["ok"], wynik["kod"]), (1, False, "stripe-no-key"))
        kod, wynik = self.uruchom_polecenie(plik, "overview", "[1]")
        self.assertEqual((kod, wynik["kod"]), (1, "zle-zadanie"))


class TestZrodlaIKonwersja(PodstawaSprzedazy):
    def test_wykaz_zrodel_z_decyzjami(self) -> None:
        wynik = self.usluga().wykonaj("sources", {})
        zrodla = {z["id"]: z for z in wynik["zrodla"]}
        self.assertEqual(set(zrodla), {"stripe", "ekancelaria-statystyki", "baza-nexus-home", "baza-lex", "ksef"})
        self.assertEqual((zrodla["stripe"]["stan"], zrodla["stripe"]["tryb"], zrodla["stripe"]["klucz_ograniczony"]), ("ok", "test", True))
        self.assertEqual(zrodla["ekancelaria-statystyki"]["stan"], "server-unavailable")
        for nazwa in ("baza-nexus-home", "baza-lex", "ksef"):
            self.assertIn("decyzja", zrodla[nazwa])
        self.assertNotIn(KLUCZ_OGRANICZONY_TESTOWY, json.dumps(wynik))
        self.assertEqual({p["id"] for p in wynik["platformy"]}, {"e-kancelaria", "lex", "nexus"})

    def test_brak_klucza_jest_opisany_jako_decyzja_a_nie_blad(self) -> None:
        self.klucz.unlink()
        zrodla = {z["id"]: z for z in self.usluga().wykonaj("sources", {})["zrodla"]}
        self.assertEqual(zrodla["stripe"]["stan"], "stripe-no-key")
        self.assertIn("danaco-config", zrodla["stripe"]["decyzja"])
        self.assertIn("klucz jest pełny", zrodla["stripe"]["decyzja"].lower().replace("klucz jest pełny", "klucz jest pełny"))

    def test_statystyki_ekancelarii_gdy_ustawione(self) -> None:
        sekret = self.katalog / "sekrety" / "worker-secret"
        sekret.write_text("sekret-testowy\n", encoding="utf-8")
        zadania: list[tuple[str, dict[str, str]]] = []

        def transport(adres: str, naglowki: dict[str, str], limit: float) -> tuple[int, bytes]:
            zadania.append((adres, naglowki))
            return 200, json.dumps({"spraw": 12, "oplaconych": 7, "oczekujacych": 3, "zwroconych": 1, "doWyjasnienia": 0, "porzucone": 4, "ostatnie": [{"id": "abc"}]}).encode()

        ust = self.ustawienia(ekancelaria={"url": "https://api.e-kancelaria.app", "secret_file": str(sekret), "server": "danaco-nexus"})
        usluga = Sales(lambda: ust, zegar=self.zegar, transport_stripe=self.stripe, transport_nbp=transport_nbp(), transport_ekancelarii=transport)
        zrodla = {z["id"]: z for z in usluga.wykonaj("sources", {})["zrodla"]}
        self.assertEqual(zrodla["ekancelaria-statystyki"]["stan"], "ok")
        self.assertEqual(zrodla["ekancelaria-statystyki"]["liczby"], {"spraw": 12, "oplaconych": 7, "oczekujacych": 3, "zwroconych": 1, "doWyjasnienia": 0, "porzucone": 4})
        self.assertEqual(zadania[0][0], "https://api.e-kancelaria.app/internal/statystyki")
        self.assertEqual(zadania[0][1]["X-Worker-Secret"], "sekret-testowy")
        self.assertNotIn("sekret-testowy", json.dumps(zrodla))

    def test_ekancelaria_brak_pliku_i_blad_workera(self) -> None:
        ust = self.ustawienia(ekancelaria={"secret_file": str(self.katalog / "brak"), "server": "danaco-nexus"})
        self.assertEqual(self.usluga(ust)._ekancelaria()["stan"], "no-access")
        sekret = self.katalog / "sekrety" / "worker-secret"
        sekret.write_text("x", encoding="utf-8")
        ust = self.ustawienia(ekancelaria={"secret_file": str(sekret), "server": "danaco-nexus"})
        usluga = Sales(lambda: ust, zegar=self.zegar, transport_ekancelarii=lambda a, n, limit: (503, b""))
        self.assertEqual(usluga._ekancelaria()["stan"], "error")

    def test_wylaczone_ekancelaria_i_brak_sekcji(self) -> None:
        for ekancelaria in ({"enabled": False, "server": "danaco-nexus"}, None):
            ust = self.ustawienia(ekancelaria=ekancelaria)
            self.assertEqual(self.usluga(ust)._ekancelaria()["stan"], "unset")

    def test_ekancelaria_na_innym_serwerze_idzie_przez_ssh_bez_sekretu(self) -> None:
        ust = ustawienia_probne(self.katalog / "web3", serwer="danaco-nexus", sales={"stripe": {"key_file": str(self.klucz)}, "ekancelaria": {"server": "danaco-server"}},
                                sasiedzi=[{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "admin"}])
        odpowiedz = subprocess.CompletedProcess([], 0, stdout=json.dumps({"ok": True, "serwer": "danaco-server", "id": "ekancelaria-statystyki", "stan": "ok", "liczby": {"spraw": 3}}).encode(), stderr=b"")
        with mock.patch("danaco_diagnostic.sales.subprocess.run", return_value=odpowiedz) as uruchom:
            wynik = self.usluga(ust)._ekancelaria()
        self.assertEqual((wynik["stan"], wynik["liczby"], "ok" in wynik), ("ok", {"spraw": 3}, False))
        self.assertEqual(uruchom.call_args.args[0][-1], "sudo -n /usr/local/sbin/danaco-diagnostic sales ekancelaria -")
        self.assertEqual(self.stripe.zapytania, [])

    def test_zapora_workera_przepuszcza_tylko_jedno_get(self) -> None:
        dobre = "https://api.e-kancelaria.app/internal/statystyki"
        sprawdz_zadanie_workera("GET", dobre)
        sprawdz_zadanie_workera("GET", "http://127.0.0.1:8787/internal/statystyki")
        zle = [("POST", dobre), ("DELETE", dobre), ("PUT", dobre), ("GET", dobre + "?x=1"), ("GET", dobre + "/"), ("GET", "https://api.e-kancelaria.app/internal/checkout/verify-case"),
               ("GET", "https://api.e-kancelaria.app/api/cases"), ("GET", "http://api.e-kancelaria.app/internal/statystyki"), ("GET", "https://u:p@api.e-kancelaria.app/internal/statystyki"),
               ("GET", "https://api.e-kancelaria.app/internal/statystyki#x"), ("GET", "https://api.e-kancelaria.app/internal/../internal/statystyki/x")]
        for metoda, adres in zle:
            with self.subTest(metoda=metoda, adres=adres), self.assertRaises(BladStripe) as w:
                sprawdz_zadanie_workera(metoda, adres)
            self.assertEqual(w.exception.kod, "stripe-forbidden")

    def test_domyslny_transport_workera_nie_wysyla_zakazanych_zadan(self) -> None:
        with mock.patch("danaco_diagnostic.sales._wyslij_get") as wysylka:
            with self.assertRaises(BladStripe):
                transport_workera("https://api.e-kancelaria.app/internal/checkout/verify-case", {"X-Worker-Secret": "x"}, 5.0)
            wysylka.return_value = (200, b"{}")
            transport_workera("https://api.e-kancelaria.app/internal/statystyki", {"X-Worker-Secret": "x"}, 5.0)
        self.assertEqual(wysylka.call_count, 1)

    def test_konwersja_odwiedziny_do_platnosci(self) -> None:
        odwiedziny = {"hierarchia": [
            {"host": "e-kancelaria.app", "wizyty": 40, "goscie": 30, "ma_dane": True}, {"host": "danaco-lex.pl", "wizyty": 10, "goscie": 9, "ma_dane": True},
            {"host": "danaco-nexus.pl", "wizyty": 0, "goscie": 0, "ma_dane": False},
        ]}
        zapytania: list[tuple[str, dict[str, Any]]] = []

        def zrodlo(nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
            zapytania.append((nazwa, parametry))
            return odwiedziny

        wynik = self.usluga(odwiedziny=zrodlo).wykonaj("conversion", {"okres": "30"})
        wiersze = {w["id"]: w for w in wynik["platformy"]}
        self.assertEqual(zapytania, [("przeglad", {"okres": "30", "grupa": "wszystkie"})])
        self.assertEqual((wiersze["e-kancelaria"]["odwiedziny"], wiersze["e-kancelaria"]["transakcje"], wiersze["e-kancelaria"]["nowe_zakupy"]), (40, 3, 3))
        self.assertEqual(wiersze["e-kancelaria"]["konwersja_proc"], 7.5)
        self.assertEqual(wiersze["lex"]["nowe_zakupy"], 2)
        self.assertEqual(wiersze["lex"]["konwersja_proc"], 20.0)
        self.assertTrue(wiersze["lex"]["malo_odwiedzin"])
        # Nexus: brak dziennika odwiedzin → konwersja pusta, a nie zero; odnowienie nie jest „nowym zakupem”.
        self.assertIsNone(wiersze["nexus"]["odwiedziny"])
        self.assertIsNone(wiersze["nexus"]["konwersja_proc"])
        self.assertEqual((wiersze["nexus"]["transakcje"], wiersze["nexus"]["odnowione"], wiersze["nexus"]["nowe_zakupy"]), (2, 1, 1))
        self.assertEqual(wynik["nieprzypisane"], None)

    def test_konwersja_bez_odwiedzin_pokazuje_tylko_sales(self) -> None:
        wynik = self.usluga().wykonaj("conversion", {"okres": "7"})
        self.assertTrue(any("odwiedzin" in u for u in wynik["uwagi"]))
        self.assertTrue(all(w["konwersja_proc"] is None and w["odwiedziny"] is None for w in wynik["platformy"]))
        self.assertEqual({w["id"]: w["transakcje"] for w in wynik["platformy"]}["nexus"], 2)

    def test_konwersja_miesiac_uzywa_wlasnego_zakresu_odwiedzin(self) -> None:
        zapytania: list[dict[str, Any]] = []
        self.usluga(odwiedziny=lambda n, p: zapytania.append(p) or {"hierarchia": []}).wykonaj("conversion", {"okres": "miesiac"})
        self.assertEqual(zapytania[0], {"okres": "wlasny", "od": "2026-10-01", "do": "2026-10-21", "grupa": "wszystkie"})

    def test_konwersja_blad_okresu(self) -> None:
        with self.assertRaises(BladAkcji):
            self.usluga().wykonaj("conversion", {"okres": "rok"})


class TestApiHttp(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.katalog_s = Path(tempfile.mkdtemp(prefix="sales-http-"))
        self.addCleanup(shutil.rmtree, self.katalog_s, ignore_errors=True)
        klucz = zapisz_klucz(self.katalog_s / "sekrety", KLUCZ_OGRANICZONY_TESTOWY)
        self.ust = ustawienia_probne(self.katalog_s / "u", sales={"stripe": {"key_file": str(klucz)}})
        self.stripe = MockStripe()
        self.usluga.sales = Sales(lambda: self.ust, zegar=lambda: TERAZ, transport_stripe=self.stripe, transport_nbp=transport_nbp())
        self.sesja = self.zaloguj()

    def api(self, trasa: str, parametry: dict[str, Any] | None = None, sesja: str | None = "domyslna") -> tuple[int, dict[str, Any]]:
        adres = f"/api/sales/{trasa}" + (f"?{urlencode(parametry)}" if parametry else "")
        token = self.sesja if sesja == "domyslna" else sesja
        naglowki = {"Origin": "null"} | ({"Authorization": "Bearer " + token} if token else {})
        status, _, dane = self.json("GET", adres, naglowki=naglowki)
        return status, dane

    def test_kazda_trasa_wymaga_sesji(self) -> None:
        for trasa in ("overview", "transactions", "subscriptions", "sources", "conversion"):
            with self.subTest(trasa=trasa):
                status, dane = self.api(trasa, sesja=None)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.assertEqual(len(self.stripe.zapytania), 0)

    def test_przeglad_transakcje_i_subskrypcje(self) -> None:
        status, dane = self.api("overview", {"okres": "30"})
        self.assertEqual((status, dane["ok"], dane["tryb"]), (200, True, "test"))
        self.assertEqual(dane["okresy"]["30"]["biezace"]["transakcje"], 7)
        status, dane = self.api("transactions", {"okres": "30", "sortuj": "-kwota_pln", "na_stronie": "10"})
        self.assertEqual((status, dane["razem"], dane["transakcje"][0]["id"]), (200, 8, "ch_wczoraj_lex"))
        status, dane = self.api("subscriptions", {"okres": "7"})
        self.assertEqual((status, len(dane["zdarzenia"]), dane["mrr"]["razem"]), (200, 4, 34800))

    def test_niepoprawne_parametry_to_400(self) -> None:
        for trasa, parametry in (("overview", {"okres": "rok"}), ("transactions", {"status": "x"}), ("transactions", {"na_stronie": "7"}), ("transactions", {"strona": "0"}),
                                 ("subscriptions", {"okres": "wszystko"}), ("conversion", {"okres": "rok"})):
            with self.subTest(trasa=trasa, parametry=parametry):
                status, dane = self.api(trasa, parametry)
                self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))

    def test_brak_klucza_to_503_z_kodem_dla_strony(self) -> None:
        (self.katalog_s / "sekrety" / "stripe-readonly-key").unlink()
        status, dane = self.api("overview", {"okres": "7"})
        self.assertEqual((status, dane["kod"]), (503, "stripe-no-key"))
        status, dane = self.api("sources")
        self.assertEqual((status, dane["zrodla"][0]["stan"]), (200, "stripe-no-key"))

    def test_klucz_pelny_to_409(self) -> None:
        zapisz_klucz(self.katalog_s / "sekrety", KLUCZ_PELNY_PRODUKCYJNY)
        self.ust = ustawienia_probne(self.katalog_s / "u", sales={"stripe": {"key_file": str(self.katalog_s / "sekrety" / "stripe-readonly-key"), "allow_full_key": False}})
        status, dane = self.api("overview", {})
        self.assertEqual((status, dane["kod"]), (409, "stripe-full-key"))
        self.assertNotIn("sk_live", json.dumps(dane))

    def test_klucz_pelny_domyslnie_dziala_a_zapora_trzyma(self) -> None:
        zapisz_klucz(self.katalog_s / "sekrety", KLUCZ_PELNY_PRODUKCYJNY)
        status, dane = self.api("overview", {"okres": "30"})
        self.assertEqual((status, dane["ok"], dane["tryb"]), (200, True, "mieszany"))  # klucz live, obiekty mocka z livemode=false
        self.assertNotIn("sk_live", json.dumps(dane))
        self.assertTrue(self.stripe.zapytania)
        self.assertTrue(all(sciezka in ("/v1/charges", "/v1/refunds", "/v1/subscriptions", "/v1/products") for sciezka, _, _ in self.stripe.zapytania))

    def test_odmowa_stripe_to_502_bez_klucza_w_tresci(self) -> None:
        self.stripe.odmowa_dla = {"/v1/charges"}
        status, dane = self.api("overview", {})
        self.assertEqual((status, dane["kod"]), (502, "stripe-denied"))
        self.assertNotIn("rk_test", json.dumps(dane))

    def test_konwersja_i_zrodla(self) -> None:
        self.usluga.odwiedziny = mock.Mock(wykonaj=lambda n, p: {"hierarchia": [{"host": "e-kancelaria.app", "wizyty": 100, "goscie": 80, "ma_dane": True}]})
        self.usluga.sales = Sales(lambda: self.ust, odwiedziny=self.usluga.odwiedziny.wykonaj, zegar=lambda: TERAZ, transport_stripe=self.stripe, transport_nbp=transport_nbp())
        status, dane = self.api("conversion", {"okres": "30"})
        self.assertEqual(status, 200)
        self.assertEqual({w["id"]: w["konwersja_proc"] for w in dane["platformy"]}["e-kancelaria"], 3.0)
        status, dane = self.api("sources")
        self.assertEqual((status, len(dane["zrodla"])), (200, 5))


if __name__ == "__main__":
    unittest.main()
