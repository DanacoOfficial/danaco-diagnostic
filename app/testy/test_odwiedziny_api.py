import contextlib
import io
import json
import subprocess
import time
import unittest
from typing import Any
from unittest import mock
from urllib.parse import urlencode

from danaco_diagnostic import __main__ as glowny
from danaco_diagnostic import adresy_wlasciciela
from danaco_diagnostic.odwiedziny import Odwiedziny, wykonaj_na_bazie
from danaco_diagnostic.odwiedziny_baza import Baza
from danaco_diagnostic.odwiedziny_zbieranie import Zbieracz
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .odwiedziny_pomoc import CADDYFILE, POCZATEK, czlowiek, dopisz
from .podstawa import ustawienia_probne
from .pomoce import srodowisko
from .test_odwiedziny_zapytania import wypelnij
from .test_serwer import PodstawaSerwera

TERAZ = float(POCZATEK + 3600)
TRASY = ("witryny", "przeglad", "wizyty", "wizyta", "teraz", "google")


class PodstawaOdwiedzinApi(PodstawaSerwera):
    def ustawienia_odwiedzin(self, nazwa: str, **pola: Any):
        return ustawienia_probne(
            self.katalog / nazwa, odwiedziny={
                "wlaczone": True, "katalog_danych": str(self.katalog / nazwa / "dane"), "katalogi_dziennikow": [str(self.katalog / nazwa / "logi")],
                "konfiguracje_caddy": [str(self.katalog / nazwa / "Caddyfile")], "witryny": ["example.pl", "www.example.pl"], "geolokalizacja": False,
            }, **pola,
        )

    def zbierz(self, nazwa: str, wypelnienie, **pola: Any) -> Any:
        """Ustawienia serwera `nazwa` po zebraniu odwiedzin z dzienników, które zapisze `wypelnienie`."""
        katalog = self.katalog / nazwa
        dziennik = katalog / "logi" / "proj" / "produkcja" / "caddy" / "example.access.log"
        dziennik.parent.mkdir(parents=True)
        (katalog / "Caddyfile").write_text(CADDYFILE, encoding="utf-8")
        wypelnienie(dziennik)
        ustawienia = self.ustawienia_odwiedzin(nazwa, **pola)
        baza = Baza(ustawienia.katalog_odwiedzin)
        try:
            Zbieracz(baza, ustawienia.odwiedziny, None, lambda: TERAZ, lambda ip: None).cykl()
        finally:
            baza.zamknij()
        return ustawienia

    def zapytanie_api(self, trasa: str, parametry: dict[str, Any] | None = None, sesja: str | None = None) -> tuple[int, dict[str, Any]]:
        adres = f"/api/odwiedziny/{trasa}" + (f"?{urlencode(parametry)}" if parametry else "")
        naglowki = {"Origin": "null"} if sesja is None else {"Origin": "null", "Authorization": "Bearer " + sesja}
        status, _, dane = self.json("GET", adres, naglowki=naglowki)
        return status, dane


class TestApiOdwiedzin(PodstawaOdwiedzinApi):
    def setUp(self) -> None:
        super().setUp()
        self.ust = self.zbierz("serwer-a", wypelnij)
        self.usluga.odwiedziny = Odwiedziny(lambda: self.ust, zegar=lambda: TERAZ)
        self.sesja = self.zaloguj()

    def test_kazda_trasa_wymaga_sesji_takze_od_narzedzi_lokalnych(self) -> None:
        for trasa in TRASY:
            for naglowki in ({}, {"Origin": "null"}):
                with self.subTest(trasa=trasa, naglowki=naglowki):
                    status, _, dane = self.json("GET", f"/api/odwiedziny/{trasa}", naglowki=naglowki)
                    self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("GET", "/api/odwiedziny/przeglad", naglowki={"Origin": "null", "Authorization": "Bearer obcy"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))

    def test_przeglad(self) -> None:
        status, dane = self.zapytanie_api("przeglad", {"okres": "dzis", "grupa": "wszystkie"}, self.sesja)
        self.assertEqual(status, 200)
        self.assertTrue(dane["ok"])
        self.assertEqual((dane["ludzie"]["wizyty"], dane["ludzie"]["goscie"], dane["roboty"]["wizyty"]), (5, 4, 1))
        self.assertEqual(dane["szereg"]["krok"], "godzina")
        self.assertEqual(dane["serwery_bez_danych"], [])
        self.assertEqual(dane["licencja_geolokalizacji"], "IP geolocation by DB-IP")
        self.assertEqual(dane["listy"]["strona"][0]["klucz"], "/")

    def test_teraz_na_stronach(self) -> None:
        status, dane = self.zapytanie_api("teraz", {"grupa": "wszystkie"}, self.sesja)
        self.assertEqual((status, dane["ok"], dane["okno_min"], dane["razem"]), (200, True, 30, 1))
        self.assertEqual([w["ip"] for w in dane["wizyty"]], ["91.201.1.2"])
        status, dane = self.zapytanie_api("teraz", {"grupa": "wszystkie", "witryna": "panel.example.pl"}, self.sesja)
        self.assertEqual((status, dane["razem"]), (200, 0))

    def test_przeglad_ma_zestawienie_witryn_i_poprzedni_okres(self) -> None:
        status, dane = self.zapytanie_api("przeglad", {"okres": "dzis", "grupa": "wszystkie"}, self.sesja)
        self.assertEqual(status, 200)
        self.assertEqual({w["host"] for w in dane["po_witrynach"]}, {"example.pl", "www.example.pl", "panel.example.pl"})
        self.assertEqual(dane["poprzedni"]["do"], "2026-10-02")

    def test_niepoprawne_parametry_daja_400(self) -> None:
        for trasa, parametry in (("przeglad", {"okres": "zawsze"}), ("wizyty", {"strona": "x"}), ("wizyty", {"na_stronie": "7"}), ("przeglad", {"witryna": "a b"}),
                                 ("wizyty", {"kto": "wszyscy-i-nikt"}), ("wizyta", {"id": "bez-numeru"}), ("google", {"okres": "zawsze"})):
            with self.subTest(trasa=trasa, parametry=parametry):
                status, dane = self.zapytanie_api(trasa, parametry, self.sesja)
                self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))

    def test_lista_wizyt_i_szczegoly(self) -> None:
        status, dane = self.zapytanie_api("wizyty", {"okres": "dzis", "ip": "91.201.", "na_stronie": "25"}, self.sesja)
        self.assertEqual((status, dane["razem"], len(dane["wizyty"])), (200, 3, 3))
        numer = next(w["id"] for w in dane["wizyty"] if w["ip"] == "91.201.1.1")
        self.assertTrue(numer.startswith("danaco-nexus:"))
        status, szczegoly = self.zapytanie_api("wizyta", {"id": numer}, self.sesja)
        self.assertEqual(status, 200)
        self.assertEqual([o["sciezka"] for o in szczegoly["wizyta"]["odslony"]], ["/", "/nie-ma", "/cennik"])
        status, dane = self.zapytanie_api("wizyta", {"id": "danaco-nexus:99999"}, self.sesja)
        self.assertEqual((status, dane["kod"]), (404, "nie-ma"))
        status, dane = self.zapytanie_api("wizyta", {"id": "nieznany-serwer:1"}, self.sesja)
        self.assertEqual((status, dane["kod"]), (404, "serwer-nieznany"))

    def test_witryny_i_stan_funkcji(self) -> None:
        status, dane = self.zapytanie_api("witryny", None, self.sesja)
        self.assertEqual(status, 200)
        self.assertEqual({w["host"] for w in dane["witryny"] if w["ma_dane"]}, {"example.pl", "panel.example.pl", "test.example.pl"})
        self.assertEqual((dane["historia_wczytana"], dane["google"], dane["geolokalizacja"]), (True, {"dostepne": False}, {"dostepna": False}))

    def test_google_bez_skonfigurowanego_dostepu(self) -> None:
        status, dane = self.zapytanie_api("google", {"okres": "30"}, self.sesja)
        self.assertEqual((status, dane["ok"], dane["wlasciwosci"], dane["razem"]), (200, True, [], None))

    def test_wylaczone_zbieranie_daje_puste_zestawienia(self) -> None:
        wylaczone = ustawienia_probne(self.katalog / "wylaczone")
        self.usluga.odwiedziny = Odwiedziny(lambda: wylaczone, zegar=lambda: TERAZ)
        status, dane = self.zapytanie_api("przeglad", {"okres": "7"}, self.sesja)
        self.assertEqual((status, dane["ludzie"]["wizyty"], dane["witryny"]), (200, 0, []))
        self.assertIn("wyłączone", dane["powody"][0])
        status, dane = self.zapytanie_api("wizyty", None, self.sesja)
        self.assertEqual((status, dane["razem"]), (200, 0))
        status, dane = self.zapytanie_api("wizyta", {"id": "danaco-nexus:1"}, self.sesja)
        self.assertEqual((status, dane["kod"]), (404, "nie-ma"))

    def test_brak_bazy_to_puste_zestawienie_a_nie_blad(self) -> None:
        bez_bazy = self.ustawienia_odwiedzin("bez-bazy")
        wynik = wykonaj_na_bazie(bez_bazy, "przeglad", {"okres": "7"}, TERAZ)
        self.assertEqual((wynik["ok"], wynik["ludzie"]["wizyty"], wynik["powod"]), (True, 0, "Baza odwiedzin dopiero powstaje."))
        self.assertEqual(wykonaj_na_bazie(bez_bazy, "witryny", {}, TERAZ)["witryny"], [])


class TestObuSerwerow(PodstawaOdwiedzinApi):
    def setUp(self) -> None:
        super().setUp()
        self.ust_nexus = self.zbierz("serwer-a", wypelnij)
        self.ust_server = self.zbierz("serwer-b", lambda dziennik: dopisz(
            dziennik, *czlowiek(POCZATEK + 5, ip="91.201.9.9", uri="/inna"), *czlowiek(POCZATEK + 6, ip="91.201.9.8", uri="/", odsylacz="https://duckduckgo.com/"),
        ), serwer="danaco-server")
        self.ust_nexus = ustawienia_probne(self.katalog / "serwer-a", odwiedziny={
            "wlaczone": True, "katalog_danych": str(self.katalog / "serwer-a" / "dane"), "geolokalizacja": False,
        }, sasiedzi=[{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "danaco-official"}])
        self.usluga.odwiedziny = Odwiedziny(lambda: self.ust_nexus, zegar=lambda: TERAZ)
        self.sesja = self.zaloguj()
        self.zdalnie = self.uruchom_zalozenie(mock.patch.object(Odwiedziny, "_zdalnie", autospec=True, side_effect=self.drugi_serwer))

    def uruchom_zalozenie(self, zalozenie: Any) -> Any:
        wynik = zalozenie.start()
        self.addCleanup(zalozenie.stop)
        return wynik

    def drugi_serwer(self, _facade: Any, serwer: str, nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
        self.assertEqual(serwer, "danaco-server")
        wynik = wykonaj_na_bazie(self.ust_server, nazwa, parametry, TERAZ)
        return {**wynik, "serwer": serwer}

    def test_przeglad_scala_oba_serwery(self) -> None:
        status, dane = self.zapytanie_api("przeglad", {"okres": "dzis", "grupa": "wszystkie"}, self.sesja)
        self.assertEqual(status, 200)
        self.assertEqual(dane["ludzie"]["wizyty"], 5 + 2)
        self.assertEqual({p["klucz"]: p["wizyty"] for p in dane["listy"]["zrodlo"]}["wyszukiwarka|DuckDuckGo"], 1)
        self.assertEqual(self.zdalnie.call_args.args[3]["okres"], "wlasny")
        self.assertEqual((self.zdalnie.call_args.args[3]["od"], self.zdalnie.call_args.args[3]["do"]), ("2026-10-03", "2026-10-03"))

    def test_teraz_scala_oba_serwery(self) -> None:
        status, dane = self.zapytanie_api("teraz", {"grupa": "wszystkie"}, self.sesja)
        self.assertEqual((status, dane["razem"]), (200, 1))
        self.assertEqual(self.zdalnie.call_args.args[2], "teraz")

    def test_przeglad_scala_zestawienie_witryn_i_poprzedni_okres(self) -> None:
        status, dane = self.zapytanie_api("przeglad", {"okres": "dzis", "grupa": "wszystkie"}, self.sesja)
        self.assertEqual(status, 200)
        po = {w["host"]: w["wizyty"] for w in dane["po_witrynach"]}
        self.assertEqual(po["example.pl"], 4 + 2)
        self.assertEqual(dane["poprzedni"]["ludzie"]["wizyty"], 0)

    def test_lista_wizyt_scala_i_nazywa_serwery(self) -> None:
        status, dane = self.zapytanie_api("wizyty", {"okres": "dzis", "na_stronie": "25"}, self.sesja)
        self.assertEqual((status, dane["razem"]), (200, 4 + 2))
        serwery = {w["serwer"] for w in dane["wizyty"]}
        self.assertEqual(serwery, {"danaco-nexus", "danaco-server"})
        self.assertEqual([w["poczatek"] for w in dane["wizyty"]], sorted((w["poczatek"] for w in dane["wizyty"]), reverse=True))
        zdalna = next(w for w in dane["wizyty"] if w["serwer"] == "danaco-server" and w["ip"] == "91.201.9.9")
        status, szczegoly = self.zapytanie_api("wizyta", {"id": zdalna["id"]}, self.sesja)
        self.assertEqual((status, szczegoly["wizyta"]["ip"], szczegoly["serwer"]), (200, "91.201.9.9", "danaco-server"))

    def test_witryny_z_obu_serwerow(self) -> None:
        status, dane = self.zapytanie_api("witryny", None, self.sesja)
        self.assertEqual(status, 200)
        self.assertEqual({s["serwer"] for s in dane["serwery"]}, {"danaco-nexus", "danaco-server"})

    def test_niedostepny_drugi_serwer_nie_psuje_odpowiedzi(self) -> None:
        self.zdalnie.side_effect = BladAkcji("serwer-niedostepny", "Serwer danaco-server nie odpowiedział na czas.")
        status, dane = self.zapytanie_api("przeglad", {"okres": "dzis", "grupa": "wszystkie"}, self.sesja)
        self.assertEqual((status, dane["ludzie"]["wizyty"]), (200, 5))
        self.assertEqual(dane["serwery_bez_danych"], [{"serwer": "danaco-server", "powod": "Serwer danaco-server nie odpowiedział na czas."}])

    def test_wylaczony_serwer_nie_jest_pytany(self) -> None:
        self.ust_nexus = ustawienia_probne(self.katalog / "serwer-a", odwiedziny={
            "wlaczone": True, "katalog_danych": str(self.katalog / "serwer-a" / "dane"), "geolokalizacja": False,
        }, sasiedzi=[{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "danaco-official", "wylaczony": True}])
        status, dane = self.zapytanie_api("przeglad", {"okres": "dzis", "grupa": "wszystkie"}, self.sesja)
        self.assertEqual((status, dane["ludzie"]["wizyty"]), (200, 5))
        self.zdalnie.assert_not_called()


class TestPolecenia(PodstawaOdwiedzinApi):
    def setUp(self) -> None:
        super().setUp()
        self.enterContext(srodowisko.udawaj_root())

    def test_polecenie_ssh_dla_drugiego_serwera(self) -> None:
        ust = ustawienia_probne(self.katalog / "a", sasiedzi=[{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "danaco-official"}])
        fasada = Odwiedziny(lambda: ust, zegar=lambda: TERAZ)
        wynik = subprocess.CompletedProcess([], 0, stdout=json.dumps({"ok": True, "razem": 0, "wizyty": []}).encode(), stderr=b"")
        with mock.patch("danaco_diagnostic.odwiedziny.subprocess.run", return_value=wynik) as uruchom:
            self.assertEqual(fasada._zdalnie("danaco-server", "wizyty", {"okres": "wlasny", "q": "a'b"})["razem"], 0)
        polecenie = uruchom.call_args.args[0]
        self.assertEqual(polecenie[:7], ["setpriv", "--reuid", "danaco-official", "--regid", "danaco-official", "--init-groups", "ssh"])
        self.assertIn("danaco-server", polecenie)
        zdalne = polecenie[-1]
        self.assertEqual(zdalne, "sudo -n /usr/local/sbin/danaco-diagnostic odwiedziny wizyty -")
        self.assertNotIn("a'b", " ".join(polecenie))
        wejscie = uruchom.call_args.kwargs["input"]
        self.assertTrue(wejscie.endswith(b"\n"))
        self.assertEqual(json.loads(wejscie), {"okres": "wlasny", "q": "a'b", "adresy_wlasciciela": {}})

    def test_adresy_wlasciciela_z_zapytania_trafiaja_do_pliku_drugiego_serwera(self) -> None:
        ust = self.zbierz("serwer-a", wypelnij)
        plik = self.katalog / "ustawienia.json"
        plik.write_text(json.dumps({
            "serwer": "danaco-server", "wyjscie": str(self.katalog / "wyjscie"), "odwiedziny": {"wlaczone": True, "katalog_danych": str(ust.katalog_odwiedzin)},
        }), encoding="utf-8")
        teraz = time.time()
        kod, _ = self.uruchom_polecenie(plik, "witryny", json.dumps({"adresy_wlasciciela": {"178.43.1.1": teraz, "zly": 1}}))
        self.assertEqual(kod, 0)
        self.assertEqual(adresy_wlasciciela.wczytaj(ust.katalog_odwiedzin), {"178.43.1.1": [teraz]})
        self.assertEqual((ust.katalog_odwiedzin / adresy_wlasciciela.NAZWA_PLIKU).stat().st_mode & 0o777, 0o600)

    def test_fasada_dolacza_adresy_wlasciciela_do_zapytania_drugiego_serwera(self) -> None:
        ust = ustawienia_probne(self.katalog / "a", sasiedzi=[{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "danaco-official"}], odwiedziny={"wlaczone": True})
        adresy_wlasciciela.dopisz(ust.katalog_odwiedzin, "178.43.1.1", time.time())
        fasada = Odwiedziny(lambda: ust, zegar=lambda: TERAZ)
        wynik = subprocess.CompletedProcess([], 0, stdout=json.dumps({"ok": True, "razem": 0, "wizyty": []}).encode(), stderr=b"")
        with mock.patch("danaco_diagnostic.odwiedziny.subprocess.run", return_value=wynik) as uruchom:
            fasada._zdalnie("danaco-server", "wizyty", {"okres": "wlasny"})
        przekazane = json.loads(uruchom.call_args.kwargs["input"])
        self.assertEqual(list(przekazane["adresy_wlasciciela"]), ["178.43.1.1"])
        self.assertNotIn("178.43.1.1", " ".join(uruchom.call_args.args[0]))

    def test_blad_ssh_i_zla_odpowiedz_to_serwer_niedostepny(self) -> None:
        ust = ustawienia_probne(self.katalog / "a", sasiedzi=[{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "danaco-official"}])
        fasada = Odwiedziny(lambda: ust, zegar=lambda: TERAZ)
        for wynik, wyjatek in ((subprocess.CompletedProcess([], 255, stdout=b"", stderr=b"x"), None), (subprocess.CompletedProcess([], 1, stdout=json.dumps({"ok": False, "komunikat": "Coś nie tak."}).encode(), stderr=b""), None),
                               (None, subprocess.TimeoutExpired("ssh", 45))):
            with self.subTest(wynik=wynik), mock.patch("danaco_diagnostic.odwiedziny.subprocess.run", return_value=wynik, side_effect=wyjatek):
                with self.assertRaises(BladAkcji) as kontekst:
                    fasada._zdalnie("danaco-server", "przeglad", {})
                self.assertEqual(kontekst.exception.kod, "serwer-niedostepny")
        with self.assertRaises(BladAkcji) as kontekst:
            fasada._zdalnie("nieznany", "przeglad", {})
        self.assertEqual(kontekst.exception.kod, "serwer-nieznany")

    def uruchom_polecenie(self, plik, zestawienie: str, parametry: str) -> tuple[int, Any]:
        wyjscie = io.StringIO()
        wejscie = mock.Mock(buffer=io.BytesIO((parametry + "\n").encode("utf-8")))
        with contextlib.redirect_stdout(wyjscie), mock.patch.object(glowny.sys, "stdin", wejscie):
            kod = glowny.main(["--ustawienia", str(plik), "odwiedziny", zestawienie, "-"])
        return kod, json.loads(wyjscie.getvalue())

    def test_polecenie_odwiedziny_drugiego_serwera(self) -> None:
        ust = self.zbierz("serwer-a", wypelnij)
        plik = self.katalog / "ustawienia.json"
        plik.write_text(json.dumps({
            "serwer": "danaco-server", "wyjscie": str(self.katalog / "wyjscie"),
            "odwiedziny": {"wlaczone": True, "katalog_danych": str(ust.katalog_odwiedzin)},
        }), encoding="utf-8")
        kod, wynik = self.uruchom_polecenie(plik, "witryny", "{}")
        self.assertEqual((kod, wynik["ok"], wynik["serwer"]), (0, True, "danaco-server"))
        with mock.patch("danaco_diagnostic.odwiedziny.time.time", return_value=TERAZ):
            kod, wynik = self.uruchom_polecenie(plik, "przeglad", json.dumps({"okres": "wlasny", "od": "2026-10-03", "do": "2026-10-03", "grupa": "wszystkie"}))
        self.assertEqual((kod, wynik["ludzie"]["wizyty"]), (0, 5))
        kod, wynik = self.uruchom_polecenie(plik, "wizyty", json.dumps({"okres": "wlasny", "od": "2026-10-03", "do": "2026-10-03", "kto": "roboty"}))
        self.assertEqual((kod, wynik["razem"], wynik["wizyty"][0]["serwer"]), (0, 1, "danaco-server"))
        kod, wynik = self.uruchom_polecenie(plik, "wizyta", json.dumps({"id": "99999"}))
        self.assertEqual((kod, wynik["ok"], wynik["kod"]), (1, False, "nie-ma"))
        kod, wynik = self.uruchom_polecenie(plik, "wizyty", "nie json")
        self.assertEqual((kod, wynik["kod"]), (1, "zle-zadanie"))
        kod, wynik = self.uruchom_polecenie(plik, "wizyty", "[1]")
        self.assertEqual((kod, wynik["kod"]), (1, "zle-zadanie"))
        kod, wynik = self.uruchom_polecenie(plik, "przeglad", json.dumps({"okres": "kiedys"}))
        self.assertEqual((kod, wynik["kod"]), (1, "dane-niepoprawne"))

    def test_polecenie_odwiedziny_odrzuca_parametry_w_argumentach_i_puste_wejscie(self) -> None:
        ust = self.zbierz("serwer-a", wypelnij)
        plik = self.katalog / "ustawienia.json"
        plik.write_text(json.dumps({"serwer": "danaco-server", "wyjscie": str(self.katalog / "wyjscie"), "odwiedziny": {"wlaczone": True, "katalog_danych": str(ust.katalog_odwiedzin)}}), encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            glowny.main(["--ustawienia", str(plik), "odwiedziny", "witryny", "{}"])
        kod, wynik = self.uruchom_polecenie(plik, "witryny", "")
        self.assertEqual((kod, wynik["kod"]), (1, "zle-zadanie"))


if __name__ == "__main__":
    unittest.main()
