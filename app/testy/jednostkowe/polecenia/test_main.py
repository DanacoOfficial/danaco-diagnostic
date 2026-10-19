"""Polecenia programu na atrapach: parser i tablica poleceń, pomoc każdego podpolecenia, `stan`, `strona`, `sprawdz`, `koszty`, `dostep-komputera`,
łańcuch operacji `pliki`, wejście `python3 -m danaco_diagnostic` oraz `main` z błędem ustawień (A01-21)."""

import argparse
import ast
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import __main__ as wejscie_modulu
from danaco_diagnostic import polecenia
from danaco_diagnostic.domeny.pliki import lancuch
from danaco_diagnostic.polecenia import asystent, dostep_komputera, koszty, pliki, sprawdz, stan, strona, wejscie, zadania_szczegoly, zarzadzanie_odczyt
from danaco_diagnostic.uwierzytelnianie import BladAkcji
from testy.podstawa import PrzypadekZKatalogiem, ustawienia_probne

APLIKACJA = Path(__file__).resolve().parents[3]
KOLEJNOSC_POLECEN = [
    "usluga", "stan", "strona", "wykonaj-podpisane", "sprawdz", "code-cli-sessions-dry-run", "koszty", "pliki", "poczta", "zadania-szczegoly",
    "zarzadzanie-odczyt", "aktualizuj", "odwiedziny", "dostep-komputera", "asystent",
]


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
    def test_tablica_polecen_pokrywa_parser_w_ustalonej_kolejnosci(self) -> None:
        self.assertEqual(list(_podpolecenia(polecenia.zbuduj_parser())), KOLEJNOSC_POLECEN)
        self.assertEqual(list(polecenia.POLECENIA), KOLEJNOSC_POLECEN)

    def test_kazdy_modul_polecenia_ma_nazwe_znacznik_ustawien_rejestracje_i_wykonanie(self) -> None:
        for nazwa, modul in polecenia.POLECENIA.items():
            with self.subTest(podpolecenie=nazwa):
                self.assertEqual(modul.NAZWA, nazwa)
                self.assertIsInstance(modul.WYMAGA_USTAWIEN, bool)
                self.assertTrue(callable(modul.zarejestruj) and callable(modul.wykonaj))
        self.assertEqual([n for n, m in polecenia.POLECENIA.items() if not m.WYMAGA_USTAWIEN], ["asystent"], "tylko proces asystenta działa bez ustawień usługi")

    def test_docstring_wymienia_kazde_podpolecenie(self) -> None:
        """Jedna lista poleceń: docstring pakietu wylicza wszystkie podpolecenia parsera (A01-12)."""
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

    def test_operacje_pliki_to_lancuch_domeny_i_repozytorium_konfiguracji_w_tej_kolejnosci(self) -> None:
        wybory = list(_podpolecenia(polecenia.zbuduj_parser())["pliki"]._actions[1].choices)
        self.assertEqual(wybory, [*lancuch.OPERACJE, *pliki.repozytorium_konfiguracji.OPERACJE])
        self.assertEqual(len(wybory), len(set(wybory)), "operacje się nie powtarzają")


class TestPomocy(unittest.TestCase):
    """Pomoc każdego podpolecenia działa (kod 0, nazwa w opisie użycia) i nie wczytuje ustawień usługi."""

    def pomoc(self, *argv: str) -> tuple[int, str]:
        wyjscie = io.StringIO()
        with mock.patch.dict(os.environ, {"COLUMNS": "200"}), contextlib.redirect_stdout(wyjscie), \
                mock.patch.object(polecenia, "_wczytaj_ustawienia") as wczytaj, self.assertRaises(SystemExit) as zakonczenie:
            polecenia.main(list(argv))
        wczytaj.assert_not_called()
        return zakonczenie.exception.code, wyjscie.getvalue()

    def test_pomoc_programu_wymienia_wszystkie_podpolecenia(self) -> None:
        kod, tekst = self.pomoc("--help")
        self.assertEqual(kod, 0)
        self.assertIn("{" + ",".join(KOLEJNOSC_POLECEN) + "}", tekst)

    def test_pomoc_kazdego_podpolecenia_konczy_sie_kodem_0(self) -> None:
        for nazwa in KOLEJNOSC_POLECEN:
            with self.subTest(podpolecenie=nazwa):
                kod, tekst = self.pomoc(nazwa, "--help")
                self.assertEqual(kod, 0)
                self.assertIn(f"usage: danaco-diagnostic {nazwa}", tekst)


class TestWejsciaPythonM(unittest.TestCase):
    """`python3 -m danaco_diagnostic` w osobnym procesie: kod i tekst tak samo jak przed rozbiciem `__main__.py` na pakiet `polecenia`."""

    USAGE = "usage: danaco-diagnostic [-h] [--ustawienia USTAWIENIA]\n"

    def uruchom(self, *argv: str) -> subprocess.CompletedProcess[str]:
        srodowisko = {**os.environ, "PYTHONPATH": str(APLIKACJA), "PYTHONDONTWRITEBYTECODE": "1", "COLUMNS": "200"}
        return subprocess.run([sys.executable, "-s", "-m", "danaco_diagnostic", *argv], env=srodowisko, capture_output=True, text=True, timeout=60, check=False)

    def test_bez_argumentow_kod_2_i_uzycie_z_lista_polecen_na_stderr(self) -> None:
        wynik = self.uruchom()
        self.assertEqual(wynik.returncode, 2)
        self.assertEqual(wynik.stdout, "")
        self.assertEqual(wynik.stderr, self.USAGE + "                         {" + ",".join(KOLEJNOSC_POLECEN) + "} ...\n"
                                       "danaco-diagnostic: error: the following arguments are required: polecenie\n")

    def test_pomoc_programu_i_podpolecenia_przez_modul(self) -> None:
        for argv in (("--help",), ("pliki", "--help"), ("aktualizuj", "--help")):
            with self.subTest(argv=argv):
                wynik = self.uruchom(*argv)
                self.assertEqual((wynik.returncode, wynik.stderr), (0, ""))
                self.assertTrue(wynik.stdout.startswith("usage: danaco-diagnostic"))

    def test_nieznane_podpolecenie_to_kod_2_a_brak_pliku_ustawien_kod_78(self) -> None:
        self.assertEqual(self.uruchom("nie-ma-takiego").returncode, 2)
        wynik = self.uruchom("--ustawienia", "/nie/ma/takiego/ustawien.json", "sprawdz")
        self.assertEqual(wynik.returncode, polecenia.KOD_BLEDU_USTAWIEN)
        self.assertIn("nie można odczytać pliku /nie/ma/takiego/ustawien.json", wynik.stderr)

    def test_modul_main_jest_cienki_i_reeksportuje_nazwy_do_fali_3(self) -> None:
        zrodlo = (APLIKACJA / "danaco_diagnostic" / "__main__.py").read_text(encoding="utf-8")
        self.assertLess(len(zrodlo.splitlines()), 30, "wejście ma tylko wołać `main`, bez poleceń")
        self.assertIs(wejscie_modulu.main, polecenia.main)
        self.assertIs(wejscie_modulu.zbuduj_parser, polecenia.zbuduj_parser)
        self.assertIs(wejscie_modulu.POLECENIA, polecenia.POLECENIA)
        self.assertIs(wejscie_modulu.polecenie_pliki, pliki.wykonaj)
        self.assertIs(wejscie_modulu.polecenie_dostep_komputera, dostep_komputera.wykonaj)
        self.assertIs(wejscie_modulu.polecenie_zadania_szczegoly, zadania_szczegoly.wykonaj)
        self.assertIs(wejscie_modulu.polecenie_zarzadzanie_odczyt, zarzadzanie_odczyt.wykonaj)
        self.assertIs(wejscie_modulu._parametry_z_wejscia, wejscie.parametry_z_wejscia)


class TestZgodnosciZDawnymMain(unittest.TestCase):
    """Do fali 3 inne moduły testowe sięgają po nazwy dawnego `__main__` (`polecenie_pliki`, `zbuduj_parser`, …): każda taka nazwa ma nadal istnieć."""

    @staticmethod
    def uzyte_nazwy(zrodlo: str) -> set[str]:
        """Nazwy z `danaco_diagnostic.__main__`, których dotyka moduł testowy: atrybuty aliasu modułu, `from … import nazwa` i `patch.object(alias, "nazwa")`."""
        drzewo = ast.parse(zrodlo)
        aliasy: set[str] = set()
        nazwy: set[str] = set()
        for wezel in ast.walk(drzewo):
            if isinstance(wezel, ast.ImportFrom) and wezel.level == 0 and wezel.module == "danaco_diagnostic":
                aliasy.update(a.asname or a.name for a in wezel.names if a.name == "__main__")
            elif isinstance(wezel, ast.ImportFrom) and wezel.level == 0 and wezel.module == "danaco_diagnostic.__main__":
                nazwy.update(a.name for a in wezel.names)
            elif isinstance(wezel, ast.Import):
                aliasy.update(a.asname for a in wezel.names if a.name == "danaco_diagnostic.__main__" and a.asname)
        for wezel in ast.walk(drzewo):
            if isinstance(wezel, ast.Attribute) and isinstance(wezel.value, ast.Name) and wezel.value.id in aliasy:
                nazwy.add(wezel.attr)
            elif (isinstance(wezel, ast.Call) and isinstance(wezel.func, ast.Attribute) and wezel.func.attr == "object" and len(wezel.args) >= 2
                  and isinstance(wezel.args[0], ast.Name) and wezel.args[0].id in aliasy and isinstance(wezel.args[1], ast.Constant)):
                nazwy.add(str(wezel.args[1].value))
        return nazwy

    def test_wykrywanie_nazw_z_aliasu_importu_i_patch_object(self) -> None:
        zrodlo = ("from danaco_diagnostic import __main__ as glowny\nfrom danaco_diagnostic.__main__ import zbuduj_parser\n"
                  "glowny.main([])\nmock.patch.object(glowny, 'polecenie_pliki')\nmock.patch.object(inny, 'nic')\n")
        self.assertEqual(self.uzyte_nazwy(zrodlo), {"main", "polecenie_pliki", "zbuduj_parser"})
        self.assertEqual(self.uzyte_nazwy("import danaco_diagnostic.__main__ as program\nprogram.POLECENIA\nx = polecenia.nic\n"), {"POLECENIA"})

    def test_nazwy_uzywane_przez_inne_testy_istnieja_w_main(self) -> None:
        brakujace: dict[str, list[str]] = {}
        for sciezka in sorted((APLIKACJA / "testy").rglob("test_*.py")):
            if sciezka.resolve() == Path(__file__).resolve():
                continue
            for nazwa in self.uzyte_nazwy(sciezka.read_text(encoding="utf-8")):
                if not hasattr(wejscie_modulu, nazwa):
                    brakujace.setdefault(nazwa, []).append(sciezka.name)
        self.assertEqual(brakujace, {}, "Moduły testowe sięgają po nazwy, których `danaco_diagnostic.__main__` już nie ma (dopisz reeksport albo przepnij test na `polecenia`)")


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
        with mock.patch.object(stan.modul_stanu, "zbierz_serwer", side_effect=probki) as zbierz, mock.patch.object(stan.time, "sleep") as spij:
            kod = self.uruchom(stan.wykonaj, zbiorczy=False)
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(self.wyjscie.getvalue()), {"serwer": "danaco-nexus", "numer": 2}, "wypisana jest druga próbka (z procentem procesora)")
        spij.assert_called_once_with(1.0)
        self.assertEqual(zbierz.call_count, 2)
        for wywolanie in zbierz.call_args_list:
            self.assertFalse(wywolanie.args[0].zapisuje_historie_alarmow, "jednorazowe polecenie nie pisze historii alarmów usługi")

    def test_stan_wstrzykuje_sekcje_konfiguracji_code_cli_jak_usluga(self) -> None:
        """Zbieracze nie znają domeny Danaco Config, więc bez dostawcy w kontekście sekcja `danaco_config` byłaby w tym poleceniu niedostępna."""
        with mock.patch.object(stan.modul_stanu, "zbierz_serwer", side_effect=[{}, {}]) as zbierz, mock.patch.object(stan.time, "sleep"), \
                mock.patch.object(stan.raport_konfiguracji, "sekcja_stanu", return_value={"miejsca": 3}) as sekcja:
            self.uruchom(stan.wykonaj, zbiorczy=False)
            for wywolanie in zbierz.call_args_list:
                k = wywolanie.args[0]
                self.assertEqual(k.sekcja_konfiguracji_code_cli(), {"miejsca": 3})
                sekcja.assert_called_with(k)
                self.assertIsNone(k.sekcja_stron, "sekcję stron składa tylko usługa")

    def test_stan_zbiorczy_odpytuje_sasiadow_i_sklada_stan(self) -> None:
        zbiorczy = {"serwery": {"danaco-nexus": {}, "danaco-server": {}}, "kolejnosc": ["danaco-nexus", "danaco-server"]}
        with mock.patch.object(stan, "stan_lokalny", return_value={"serwer": "danaco-nexus"}), mock.patch.object(stan, "Sasiedzi", FalszywiSasiedzi), \
                mock.patch.object(stan.modul_stanu, "zbiorczy", return_value=zbiorczy) as zloz:
            kod = self.uruchom(stan.wykonaj, zbiorczy=True)
        self.assertEqual((kod, json.loads(self.wyjscie.getvalue())), (0, zbiorczy))
        ustawienia, lokalny, stany, _czas, mozliwe, powod = zloz.call_args.args
        self.assertIs(ustawienia, self.u)
        self.assertEqual((lokalny, list(stany)), ({"serwer": "danaco-nexus"}, ["danaco-server"]))
        self.assertFalse(mozliwe, "bez modułu hasła akcje są niemożliwe")
        self.assertTrue(powod)

    def test_strona_do_pliku_albo_do_katalogu_wyjscia(self) -> None:
        falszywa_strona = mock.Mock(renderuj=mock.Mock(return_value="<html>strona</html>"), zapisz=mock.Mock(return_value="/wyjscie/index.html"))
        cel = self.katalog / "podglad.html"
        with mock.patch.object(strona.polecenie_stan, "stan_lokalny", return_value={}), mock.patch.object(strona.modul_stanu, "zbiorczy", return_value={"zrodlo": "danaco-nexus"}), \
                mock.patch.object(strona, "Strona", return_value=falszywa_strona):
            self.assertEqual(self.uruchom(strona.wykonaj, do=str(cel)), 0)
            self.assertEqual(cel.read_text(encoding="utf-8"), "<html>strona</html>")
            self.assertEqual(self.wyjscie.getvalue().strip(), str(cel))
            falszywa_strona.zapisz.assert_not_called()
            self.assertEqual(self.uruchom(strona.wykonaj, do=None), 0)
        falszywa_strona.zapisz.assert_called_once_with({"zrodlo": "danaco-nexus"})
        self.assertTrue(self.wyjscie.getvalue().endswith("/wyjscie/index.html\n"))

    def test_strona_do_pliku_jest_zapisywana_atomowo_z_prawami_0644(self) -> None:
        """Plik powstaje przez podmianę (bez śladu pliku tymczasowego) i zastępuje poprzednią treść."""
        falszywa_strona = mock.Mock(renderuj=mock.Mock(return_value="nowa"))
        cel = self.katalog / "wyjscie-strony" / "podglad.html"
        cel.parent.mkdir()
        cel.write_text("stara", encoding="utf-8")
        with mock.patch.object(strona.polecenie_stan, "stan_lokalny", return_value={}), mock.patch.object(strona.modul_stanu, "zbiorczy", return_value={}), \
                mock.patch.object(strona, "Strona", return_value=falszywa_strona):
            self.assertEqual(self.uruchom(strona.wykonaj, do=str(cel)), 0)
        self.assertEqual(cel.read_text(encoding="utf-8"), "nowa")
        self.assertEqual(cel.stat().st_mode & 0o777, 0o644)
        self.assertEqual([p.name for p in cel.parent.iterdir()], ["podglad.html"])

    def test_sprawdz_wypisuje_wyniki_i_konczy_kodem_1_przy_bledzie(self) -> None:
        with mock.patch.object(sprawdz, "sprawdz_instalacje", return_value=[("OK", "Ustawienia wczytane."), ("UWAGA", "Brak klucza."), ("BŁĄD", "Brak katalogu.")]):
            self.assertEqual(self.uruchom(sprawdz.wykonaj), 1)
        self.assertEqual(self.wyjscie.getvalue().splitlines(), ["OK     Ustawienia wczytane.", "UWAGA  Brak klucza.", "BŁĄD   Brak katalogu."])
        with mock.patch.object(sprawdz, "sprawdz_instalacje", return_value=[("OK", "a"), ("UWAGA", "b")]):
            self.assertEqual(self.uruchom(sprawdz.wykonaj), 0, "uwagi nie zmieniają kodu wyjścia")

    def test_koszty_agreguja_z_limitami_i_wypisuja_podsumowanie(self) -> None:
        wynik = {"zaktualizowano": "2026-10-18T10:00:00Z", "razem_usd": 1.5, "sesje": [1, 2, 3], "cennik": {"zrodlo": "plik"}}
        with mock.patch.object(koszty.limity, "odczytaj_limity", return_value={"wartosci": {"dzienny_usd": 5}}), \
                mock.patch.object(koszty.modul_kosztow, "wczytaj_cennik", return_value="cennik") as cennik, mock.patch.object(koszty.modul_kosztow, "agreguj", return_value=wynik) as agreguj:
            self.assertEqual(self.uruchom(koszty.wykonaj), 0)
        cennik.assert_called_once_with(self.u.danaco_config.korzen)
        agreguj.assert_called_once_with(self.u.katalog_danych, "cennik", wartosci_limitow={"dzienny_usd": 5})
        self.assertEqual(json.loads(self.wyjscie.getvalue()), {"zaktualizowano": "2026-10-18T10:00:00Z", "razem_usd": 1.5, "sesji": 3, "cennik": "plik"})

    def test_koszty_bez_limitow_agreguja_z_pustymi_wartosciami(self) -> None:
        wynik = {"zaktualizowano": None, "razem_usd": 0, "sesje": [], "cennik": {"zrodlo": "wbudowany"}}
        with mock.patch.object(koszty.limity, "odczytaj_limity", side_effect=BladAkcji("nie-ma", "Brak limitów.")), \
                mock.patch.object(koszty.modul_kosztow, "wczytaj_cennik", return_value=None), mock.patch.object(koszty.modul_kosztow, "agreguj", return_value=wynik) as agreguj:
            self.assertEqual(self.uruchom(koszty.wykonaj), 0)
        self.assertEqual(agreguj.call_args.kwargs, {"wartosci_limitow": {}})

    def test_dostep_komputera_odmawia_bez_dostepu_albo_bez_trasy_i_uruchamia_trase(self) -> None:
        bez_trasy = mock.Mock(trasa=None)
        z_trasa = mock.Mock(trasa="/usr/local/sbin/danaco-pc-route")
        for odpowiedz, oczekiwany in (((False, "Konto nie ma dostępu.", z_trasa), "Konto nie ma dostępu."), ((True, "", bez_trasy), "brak programu trasy"),
                                      (BladAkcji("zle-zadanie", "Model dostępów jest uszkodzony."), "Model dostępów jest uszkodzony.")):
            with self.subTest(odpowiedz=str(odpowiedz)[:60]):
                self.bledy = io.StringIO()
                with mock.patch.object(dostep_komputera.dostepy_akcje, "dostep_do_komputera", **({"side_effect": odpowiedz} if isinstance(odpowiedz, Exception) else {"return_value": odpowiedz})), \
                        mock.patch.object(dostep_komputera.os, "execv") as execv:
                    self.assertEqual(self.uruchom(dostep_komputera.wykonaj, host="komputer", port="22"), 1)
                execv.assert_not_called()
                self.assertIn("odmowa połączenia z komputerem", self.bledy.getvalue())
                self.assertIn(oczekiwany, self.bledy.getvalue())
        with mock.patch.object(dostep_komputera.dostepy_akcje, "dostep_do_komputera", return_value=(True, "", z_trasa)), mock.patch.object(dostep_komputera.os, "execv") as execv:
            self.uruchom(dostep_komputera.wykonaj, host="komputer", port="22")
        execv.assert_called_once_with("/usr/local/sbin/danaco-pc-route", ["/usr/local/sbin/danaco-pc-route", "komputer", "22"])


class TestPolecenPlikowych(PrzypadekZKatalogiem):
    """Podpolecenie `pliki` i łańcuch wykonawców z domeny plików: parametry z wejścia, wynik JSON na wyjściu, odmowa JSON na stderr."""

    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog)

    def uruchom(self, operacja: str, parametry: dict[str, Any]) -> tuple[int, Any, Any]:
        argumenty = polecenia.zbuduj_parser().parse_args(["pliki", operacja, "-"])
        wejscie_bajty, wyjscie, bledy = io.BytesIO(json.dumps(parametry).encode("utf-8") + b"\n"), io.BytesIO(), io.BytesIO()
        with mock.patch("sys.stdin", mock.Mock(buffer=wejscie_bajty)), mock.patch("sys.stdout", mock.Mock(buffer=wyjscie)), mock.patch("sys.stderr", mock.Mock(buffer=bledy)):
            kod = pliki.wykonaj(self.u, argumenty)
        return kod, json.loads(wyjscie.getvalue()) if wyjscie.getvalue() else None, json.loads(bledy.getvalue()) if bledy.getvalue() else None

    def test_lista_katalogu_przez_lancuch_operacji(self) -> None:
        (self.katalog / "dane").mkdir()
        (self.katalog / "dane" / "a.txt").write_text("a", encoding="utf-8")
        kod, wynik, bledy = self.uruchom("lista", {"sciezka": str(self.katalog / "dane")})
        self.assertEqual((kod, bledy), (0, None))
        self.assertEqual([wpis["nazwa"] for wpis in wynik["wpisy"]], ["a.txt"])

    def test_odmowa_domeny_to_json_na_stderr_i_kod_2(self) -> None:
        kod, wynik, bledy = self.uruchom("lista", {"sciezka": str(self.katalog / "nie-ma-takiego")})
        self.assertEqual((kod, wynik), (2, None))
        self.assertIn("kod", bledy)

    def test_operacja_repozytorium_konfiguracji_dochodzi_na_wierzch_lancucha(self) -> None:
        """Domena plików nie zna repozytorium konfiguracji: dokłada je polecenie, więc operacja `konfig-*` musi dojść do jego wykonawcy."""
        wywolania: list[str] = []

        def opakowanie(dalej: Any, konfiguracja: Any) -> Any:
            def wykonawca(operacja: str, parametry: Any, zasady: Any, wejscie_bajty: Any, wyjscie: Any) -> Any:
                wywolania.append(operacja)
                return {"obsluzono": operacja} if operacja.startswith("konfig-") else dalej(operacja, parametry, zasady, wejscie_bajty, wyjscie)
            return wykonawca

        with mock.patch.object(pliki.repozytorium_konfiguracji, "wykonawca", opakowanie):
            kod, wynik, _ = self.uruchom("konfig-stan", {})
        self.assertEqual((kod, wynik, wywolania), (0, {"obsluzono": "konfig-stan"}, ["konfig-stan"]))


class TestLancuchaPlikow(PrzypadekZKatalogiem):
    """`domeny/pliki/lancuch.py`: kolejność składania wykonawców i opakowania dokładane z góry."""

    def test_wykonawcy_domeny_skladaja_sie_od_kosza_do_katalogu_terminala_a_opakowania_na_wierzch(self) -> None:
        u = ustawienia_probne(self.katalog)
        kolejnosc: list[str] = []

        def podmiana(nazwa: str) -> Any:
            def wykonawca(dalej: Any, *_: Any) -> Any:
                kolejnosc.append(nazwa)
                return dalej
            return wykonawca

        def opakowanie(dalej: Any) -> Any:
            kolejnosc.append("opakowanie")
            return dalej

        with mock.patch.object(lancuch.uprawnienia, "wykonawca", podmiana("uprawnienia")), mock.patch.object(lancuch.wlasciwosci, "wykonawca", podmiana("wlasciwosci")), \
                mock.patch.object(lancuch.punkty_kopii, "wykonawca", podmiana("punkty_kopii")), mock.patch.object(lancuch.katalog_terminala, "wykonawca", podmiana("katalog_terminala")):
            zasady, wykonawca = lancuch.zbuduj(u, [opakowanie])
        self.assertEqual(kolejnosc, ["uprawnienia", "wlasciwosci", "punkty_kopii", "katalog_terminala", "opakowanie"])
        self.assertEqual(wykonawca.keywords, {"glowny_kosz": u.kosz}, "najgłębiej operacje kosza z głównym koszem serwera")
        self.assertIsNotNone(zasady)

    def test_operacje_lancucha_nie_zawieraja_operacji_innych_domen(self) -> None:
        self.assertFalse([operacja for operacja in lancuch.OPERACJE if operacja.startswith("konfig-")])
        self.assertEqual(len(lancuch.OPERACJE), len(set(lancuch.OPERACJE)))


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
        with mock.patch.object(sprawdz, "sprawdz_instalacje", return_value=[("OK", "wszystko")]) as sprawdzenie, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(polecenia.main(["--ustawienia", self.plik_ustawien(), "sprawdz"]), 0)
        self.assertEqual(sprawdzenie.call_args.args[0].serwer, "danaco-nexus")

    def test_asystent_nie_wczytuje_ustawien_uslugi(self) -> None:
        with mock.patch.object(asystent.asystent_proces, "main", return_value=7) as proces, mock.patch.object(polecenia, "_wczytaj_ustawienia") as wczytaj:
            self.assertEqual(polecenia.main(["--ustawienia", str(self.katalog / "nie-ma.json"), "asystent", "-"]), 7)
        proces.assert_called_once_with()
        wczytaj.assert_not_called()

    def test_parametry_operacji_to_pierwszy_wiersz_wejscia_a_reszta_zostaje_dla_operacji(self) -> None:
        wejscie_bajty = io.BytesIO('{"nazwa": "ż"}\ndane pliku'.encode())
        with mock.patch("sys.stdin", mock.Mock(buffer=wejscie_bajty)):
            self.assertEqual(json.loads(wejscie.parametry_z_wejscia()), {"nazwa": "ż"})
            self.assertEqual(wejscie_bajty.read(), b"dane pliku")


if __name__ == "__main__":
    unittest.main()
