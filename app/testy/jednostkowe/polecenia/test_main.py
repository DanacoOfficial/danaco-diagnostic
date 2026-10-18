"""Polecenia programu na atrapach: parser i tablica poleceń, `stan`, `strona`, `sprawdz`, `koszty`, `dostep-komputera` oraz `main` z błędem ustawień (A01-21)."""

import argparse
import contextlib
import io
import json
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import __main__ as polecenia
from danaco_diagnostic.uwierzytelnianie import BladAkcji
from testy.podstawa import PrzypadekZKatalogiem, ustawienia_probne


def _podpolecenia(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    return next(dict(a.choices) for a in parser._actions if isinstance(a, argparse._SubParsersAction))


class FalszywiSasiedzi:
    """Udaje `Sasiedzi`: odświeżenie liczy wywołania, stan podaje tylko dla znanego sąsiada."""

    def __init__(self, ustawienia: Any, uwierzytelnianie: Any) -> None:
        self.ustawienia = ustawienia
        self.odswiezenia = 0

    def odswiez_wszystkich(self) -> None:
        self.odswiezenia += 1

    def stan(self, serwer: str) -> Any:
        return {"serwer": serwer, "osiagalny": True} if serwer == "danaco-server" else None


class TestParsera(unittest.TestCase):
    def test_tablica_polecen_i_asystent_pokrywaja_parser(self) -> None:
        self.assertEqual(set(_podpolecenia(polecenia.zbuduj_parser())), set(polecenia.POLECENIA) | {"asystent"})

    def test_docstring_wymienia_kazde_podpolecenie(self) -> None:
        """Jedna lista poleceń: docstring `__main__` wylicza wszystkie podpolecenia parsera (A01-12)."""
        docstring = polecenia.__doc__ or ""
        for nazwa in _podpolecenia(polecenia.zbuduj_parser()):
            with self.subTest(podpolecenie=nazwa):
                self.assertIn(f"`{nazwa}`", docstring)

    def test_argumenty_podpolecen(self) -> None:
        parser = polecenia.zbuduj_parser()
        self.assertTrue(parser.parse_args(["stan", "--zbiorczy"]).zbiorczy)
        self.assertFalse(parser.parse_args(["stan"]).zbiorczy)
        argumenty = parser.parse_args(["--ustawienia", "/tmp/u.json", "pliki", "lista", "-"])
        self.assertEqual((argumenty.ustawienia, argumenty.polecenie, argumenty.operacja, argumenty.parametry), ("/tmp/u.json", "pliki", "lista", "-"))
        self.assertEqual(parser.parse_args(["dostep-komputera", "komputer", "22"]).port, "22")
        with contextlib.redirect_stderr(io.StringIO()):
            for zle in (["pliki", "nie-ma-takiej", "-"], ["pliki", "lista", "{}"], ["nie-ma"], []):
                with self.subTest(argv=zle), self.assertRaises(SystemExit) as wyjscie:
                    parser.parse_args(zle)
                self.assertEqual(wyjscie.exception.code, 2)


class TestPolecen(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}])
        self.wyjscie = io.StringIO()
        self.bledy = io.StringIO()

    def uruchom(self, funkcja: Any, **argumenty: Any) -> int:
        with contextlib.redirect_stdout(self.wyjscie), contextlib.redirect_stderr(self.bledy):
            return funkcja(self.u, argparse.Namespace(**argumenty))

    def test_stan_to_dwie_probki_bez_historii_alarmow(self) -> None:
        probki = [{"serwer": "danaco-nexus", "numer": 1}, {"serwer": "danaco-nexus", "numer": 2}]
        with mock.patch.object(polecenia.modul_stanu, "zbierz_serwer", side_effect=probki) as zbierz, mock.patch.object(polecenia.time, "sleep") as spij:
            kod = self.uruchom(polecenia.polecenie_stan, zbiorczy=False)
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(self.wyjscie.getvalue()), {"serwer": "danaco-nexus", "numer": 2}, "wypisana jest druga próbka (z procentem procesora)")
        spij.assert_called_once_with(1.0)
        self.assertEqual(zbierz.call_count, 2)
        for wywolanie in zbierz.call_args_list:
            self.assertFalse(wywolanie.args[0].zapisuje_historie_alarmow, "jednorazowe polecenie nie pisze historii alarmów usługi")

    def test_stan_zbiorczy_odpytuje_sasiadow_i_sklada_stan(self) -> None:
        zbiorczy = {"serwery": {"danaco-nexus": {}, "danaco-server": {}}, "kolejnosc": ["danaco-nexus", "danaco-server"]}
        with mock.patch.object(polecenia, "_stan_lokalny", return_value={"serwer": "danaco-nexus"}), mock.patch.object(polecenia, "Sasiedzi", FalszywiSasiedzi), \
                mock.patch.object(polecenia.modul_stanu, "zbiorczy", return_value=zbiorczy) as zloz:
            kod = self.uruchom(polecenia.polecenie_stan, zbiorczy=True)
        self.assertEqual((kod, json.loads(self.wyjscie.getvalue())), (0, zbiorczy))
        ustawienia, lokalny, stany, _czas, mozliwe, powod = zloz.call_args.args
        self.assertIs(ustawienia, self.u)
        self.assertEqual((lokalny, list(stany)), ({"serwer": "danaco-nexus"}, ["danaco-server"]))
        self.assertFalse(mozliwe, "bez modułu hasła akcje są niemożliwe")
        self.assertTrue(powod)

    def test_strona_do_pliku_albo_do_katalogu_wyjscia(self) -> None:
        strona = mock.Mock(renderuj=mock.Mock(return_value="<html>strona</html>"), zapisz=mock.Mock(return_value="/wyjscie/index.html"))
        cel = self.katalog / "podglad.html"
        with mock.patch.object(polecenia, "_stan_lokalny", return_value={}), mock.patch.object(polecenia.modul_stanu, "zbiorczy", return_value={"zrodlo": "danaco-nexus"}), \
                mock.patch.object(polecenia, "Strona", return_value=strona):
            self.assertEqual(self.uruchom(polecenia.polecenie_strona, do=str(cel)), 0)
            self.assertEqual(cel.read_text(encoding="utf-8"), "<html>strona</html>")
            self.assertEqual(self.wyjscie.getvalue().strip(), str(cel))
            strona.zapisz.assert_not_called()
            self.assertEqual(self.uruchom(polecenia.polecenie_strona, do=None), 0)
        strona.zapisz.assert_called_once_with({"zrodlo": "danaco-nexus"})
        self.assertTrue(self.wyjscie.getvalue().endswith("/wyjscie/index.html\n"))

    def test_sprawdz_wypisuje_wyniki_i_konczy_kodem_1_przy_bledzie(self) -> None:
        with mock.patch.object(polecenia, "sprawdz_instalacje", return_value=[("OK", "Ustawienia wczytane."), ("UWAGA", "Brak klucza."), ("BŁĄD", "Brak katalogu.")]):
            self.assertEqual(self.uruchom(polecenia.polecenie_sprawdz), 1)
        self.assertEqual(self.wyjscie.getvalue().splitlines(), ["OK     Ustawienia wczytane.", "UWAGA  Brak klucza.", "BŁĄD   Brak katalogu."])
        with mock.patch.object(polecenia, "sprawdz_instalacje", return_value=[("OK", "a"), ("UWAGA", "b")]):
            self.assertEqual(self.uruchom(polecenia.polecenie_sprawdz), 0, "uwagi nie zmieniają kodu wyjścia")

    def test_koszty_agreguja_z_limitami_i_wypisuja_podsumowanie(self) -> None:
        wynik = {"zaktualizowano": "2026-10-18T10:00:00Z", "razem_usd": 1.5, "sesje": [1, 2, 3], "cennik": {"zrodlo": "plik"}}
        with mock.patch.object(polecenia.config_limits, "odczytaj_limity", return_value={"wartosci": {"dzienny_usd": 5}}), \
                mock.patch.object(polecenia.costs, "wczytaj_cennik", return_value="cennik") as cennik, mock.patch.object(polecenia.costs, "agreguj", return_value=wynik) as agreguj:
            self.assertEqual(self.uruchom(polecenia.polecenie_koszty), 0)
        cennik.assert_called_once_with(self.u.danaco_config.korzen)
        agreguj.assert_called_once_with(self.u.katalog_danych, "cennik", wartosci_limitow={"dzienny_usd": 5})
        self.assertEqual(json.loads(self.wyjscie.getvalue()), {"zaktualizowano": "2026-10-18T10:00:00Z", "razem_usd": 1.5, "sesji": 3, "cennik": "plik"})

    def test_koszty_bez_limitow_agreguja_z_pustymi_wartosciami(self) -> None:
        wynik = {"zaktualizowano": None, "razem_usd": 0, "sesje": [], "cennik": {"zrodlo": "wbudowany"}}
        with mock.patch.object(polecenia.config_limits, "odczytaj_limity", side_effect=BladAkcji("nie-ma", "Brak limitów.")), \
                mock.patch.object(polecenia.costs, "wczytaj_cennik", return_value=None), mock.patch.object(polecenia.costs, "agreguj", return_value=wynik) as agreguj:
            self.assertEqual(self.uruchom(polecenia.polecenie_koszty), 0)
        self.assertEqual(agreguj.call_args.kwargs, {"wartosci_limitow": {}})

    def test_dostep_komputera_odmawia_bez_dostepu_albo_bez_trasy_i_uruchamia_trase(self) -> None:
        bez_trasy = mock.Mock(trasa=None)
        z_trasa = mock.Mock(trasa="/usr/local/sbin/danaco-pc-route")
        for odpowiedz, oczekiwany in (((False, "Konto nie ma dostępu.", z_trasa), "Konto nie ma dostępu."), ((True, "", bez_trasy), "brak programu trasy"),
                                      (BladAkcji("zle-zadanie", "Model dostępów jest uszkodzony."), "Model dostępów jest uszkodzony.")):
            with self.subTest(odpowiedz=str(odpowiedz)[:60]):
                self.bledy = io.StringIO()
                with mock.patch.object(polecenia.dostepy_akcje, "dostep_do_komputera", **({"side_effect": odpowiedz} if isinstance(odpowiedz, Exception) else {"return_value": odpowiedz})), \
                        mock.patch.object(polecenia.os, "execv") as execv:
                    self.assertEqual(self.uruchom(polecenia.polecenie_dostep_komputera, host="komputer", port="22"), 1)
                execv.assert_not_called()
                self.assertIn("odmowa połączenia z komputerem", self.bledy.getvalue())
                self.assertIn(oczekiwany, self.bledy.getvalue())
        with mock.patch.object(polecenia.dostepy_akcje, "dostep_do_komputera", return_value=(True, "", z_trasa)), mock.patch.object(polecenia.os, "execv") as execv:
            self.uruchom(polecenia.polecenie_dostep_komputera, host="komputer", port="22")
        execv.assert_called_once_with("/usr/local/sbin/danaco-pc-route", ["/usr/local/sbin/danaco-pc-route", "komputer", "22"])


class TestMain(PrzypadekZKatalogiem):
    def plik_ustawien(self) -> str:
        plik = self.katalog / "ustawienia.json"
        plik.write_text(json.dumps({"serwer": "danaco-nexus", "wyjscie": str(self.katalog / "wyjscie"), "serwer_akcji": "danaco-nexus",
                                    "katalog_stanu": str(self.katalog / "stan"), "siec": {"monitoring_json": None}}), encoding="utf-8")
        return str(plik)

    def test_brak_pliku_ustawien_to_kod_78_i_komunikat_na_stderr(self) -> None:
        bledy = io.StringIO()
        with contextlib.redirect_stderr(bledy), mock.patch.object(polecenia.dziennik, "otworz"), mock.patch.object(polecenia.dziennik, "blad") as blad, \
                self.assertRaises(SystemExit) as wyjscie:
            polecenia.main(["--ustawienia", str(self.katalog / "nie-ma.json"), "sprawdz"])
        self.assertEqual(wyjscie.exception.code, polecenia.KOD_BLEDU_USTAWIEN)
        self.assertTrue(bledy.getvalue().strip(), "powód błędu ustawień idzie na stderr")
        self.assertIn("zrodlo=ustawienia", blad.call_args.args[0])

    def test_main_wczytuje_ustawienia_i_wola_polecenie_z_tablicy(self) -> None:
        with mock.patch.object(polecenia, "sprawdz_instalacje", return_value=[("OK", "wszystko")]) as sprawdz, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(polecenia.main(["--ustawienia", self.plik_ustawien(), "sprawdz"]), 0)
        self.assertEqual(sprawdz.call_args.args[0].serwer, "danaco-nexus")

    def test_asystent_nie_wczytuje_ustawien_uslugi(self) -> None:
        with mock.patch.object(polecenia.asystent_proces, "main", return_value=7) as asystent, mock.patch.object(polecenia, "_wczytaj_ustawienia") as wczytaj:
            self.assertEqual(polecenia.main(["--ustawienia", str(self.katalog / "nie-ma.json"), "asystent", "-"]), 7)
        asystent.assert_called_once_with()
        wczytaj.assert_not_called()


if __name__ == "__main__":
    unittest.main()
