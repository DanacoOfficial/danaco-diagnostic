"""Adapter plików (`domeny/pliki/serwerow.py`): odwzorowanie operacji eksploratora na podpolecenie `pliki`, parametry i limity oraz zgodność nazw
z dawnym modułem. Samo wykonanie (polecenia, kody wyjścia, ponawianie, strumienie) sprawdza `test_zdalne`, a zachowanie na prawdziwym
wykonawcy `TestPlikowSerwerow` w `test_eksplorator`; tu wykonawca jest atrapą."""

import ast
import io
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import pliki_serwerow
from danaco_diagnostic.domeny.pliki import serwerow
from danaco_diagnostic.domeny.serwery import zdalne
from danaco_diagnostic.domeny.serwery.zdalne import OperacjeSerwerow, WykonawcaZdalny

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne

OPERACJE_ZMIENIAJACE = ("zapisz", "nazwa", "usun", "katalog", "przenies", "kopiuj", "spakuj", "wyslij", "uprawnienia-ustaw", "punkt-montuj", "konfig-zapisz")


class TestOdwzorowaniaOperacji(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.ustawienia = ustawienia_probne(self.katalog)
        self.wykonawca = mock.Mock(spec=WykonawcaZdalny)
        self.pliki = serwerow.PlikiSerwerow(lambda: self.ustawienia, mock.Mock(), wykonawca=self.wykonawca)

    def test_adapter_jest_operacjami_podpolecenia_pliki(self) -> None:
        self.assertIsInstance(self.pliki, OperacjeSerwerow)
        self.assertEqual(self.pliki.grupa, "pliki")
        self.assertIs(self.pliki.wykonawca, self.wykonawca)

    def test_operacje_do_odczytu_ida_z_ponawianiem_a_zmieniajace_bez(self) -> None:
        for operacja in sorted(serwerow.OPERACJE_DO_ODCZYTU):
            self.wykonawca.reset_mock()
            with self.subTest(operacja=operacja):
                self.pliki.json("danaco-web", operacja, {"sciezka": "/x"})
                self.wykonawca.odczyt.assert_called_once()
                self.wykonawca.json.assert_not_called()
                self.assertEqual(self.wykonawca.odczyt.call_args.args[1:4], ("pliki", [operacja, "-"], {"sciezka": "/x"}))
                self.assertEqual(self.wykonawca.odczyt.call_args.kwargs["zrodlo"], f"pliki-{operacja}")
        for operacja in OPERACJE_ZMIENIAJACE:
            self.wykonawca.reset_mock()
            with self.subTest(operacja=operacja):
                self.pliki.json("danaco-web", operacja, {"sciezka": "/x"}, b"dane", 33)
                self.wykonawca.odczyt.assert_not_called()
                self.assertEqual(self.wykonawca.json.call_args.args[1:6], ("pliki", [operacja, "-"], {"sciezka": "/x"}, b"dane", 33))

    def test_lista_operacji_z_limitem_jednostki(self) -> None:
        """Operacje długie i przerywane przez usługę po czasie dostają limit życia jednostki równy limitowi usługi; reszta nie."""
        self.assertEqual(serwerow.OPERACJE_Z_LIMITEM_JEDNOSTKI, frozenset({
            "przenies", "kopiuj", "spakuj", "wlasciwosci-rozmiar", "wlasciwosci-suma", "punkt-montuj", "punkt-przywroc",
            "konfig-zapisz", "konfig-usun", "konfig-cofnij", "konfig-wdroz", "konfig-testy"}))
        for operacja in sorted(serwerow.OPERACJE_Z_LIMITEM_JEDNOSTKI):
            with self.subTest(operacja=operacja):
                self.pliki.json("danaco-nexus", operacja, {}, czas_s=1900)
                wywolanie = self.wykonawca.odczyt if operacja in serwerow.OPERACJE_DO_ODCZYTU else self.wykonawca.json
                self.assertEqual(wywolanie.call_args.kwargs["limit_jednostki_s"], 1900)
        for operacja in ("lista", "usun", "zapisz", "nazwa"):
            self.wykonawca.reset_mock()
            with self.subTest(operacja=operacja):
                self.pliki.json("danaco-nexus", operacja, {}, czas_s=120)
                wywolanie = self.wykonawca.odczyt if operacja in serwerow.OPERACJE_DO_ODCZYTU else self.wykonawca.json
                self.assertIsNone(wywolanie.call_args.kwargs["limit_jednostki_s"])

    def test_lista_operacji_do_odczytu(self) -> None:
        """Po zerwanym połączeniu wolno powtórzyć tylko operacje, których powtórzenie niczego nie zmienia: dopisanie tu operacji zmieniającej wykonałoby ją
        dwa razy (np. drugie przeniesienie), a usunięcie odczytu zostawiłoby go bez ponowienia."""
        self.assertEqual(serwerow.OPERACJE_DO_ODCZYTU, frozenset({
            "lista", "tekst", "szukaj", "katalog-terminala", "kosz-lista", "kosz-rozmiar", "uprawnienia-odczyt", "uprawnienia-podglad",
            "wlasciwosci-odczyt", "wlasciwosci-rozmiar", "wlasciwosci-suma", "punkt-stan", "punkt-przywroc-podglad", "punkt-porownaj",
            "konfig-stan", "konfig-pliki", "konfig-plik", "konfig-historia", "konfig-zmiana", "konfig-roznica", "konfig-sprawdz"}))
        self.assertFalse(serwerow.OPERACJE_DO_ODCZYTU & set(OPERACJE_ZMIENIAJACE))

    def test_wiersz_polecenia_dla_operacji(self) -> None:
        self.pliki.polecenie("danaco-web", "lista")
        self.wykonawca.polecenie.assert_called_once_with("danaco-web", "pliki", ["lista", "-"], limit_jednostki_s=None)
        self.pliki.polecenie("danaco-nexus", "kopiuj", 1900.4)
        self.assertEqual(self.wykonawca.polecenie.call_args.kwargs["limit_jednostki_s"], 1900.4)

    def test_wysylanie_zleca_operacje_wyslij_z_limitem_4_gb(self) -> None:
        dane = io.BytesIO(b"abc")
        self.wykonawca.wyslij.return_value = {"rozmiar": 3}
        self.assertEqual(self.pliki.wyslij("danaco-web", "/tmp", "a.bin", 3, True, dane, 300), {"rozmiar": 3})
        self.wykonawca.wyslij.assert_called_once_with(
            "danaco-web", "pliki", ["wyslij", "-"], {"katalog": "/tmp", "nazwa": "a.bin", "rozmiar": 3, "nadpisz": True}, dane, 3, 300,
            zrodlo="pliki-wyslij", maks_b=4 * 1000 ** 3)
        self.assertEqual(serwerow.MAKS_WYSYLANIE_B, 4 * 1000 ** 3)

    def test_pobranie_otwiera_strumien_operacji_z_tokenu(self) -> None:
        token = self.pliki.token_pobrania("danaco-web", "/etc/hosts", "10.77.0.10", podglad=True)
        pobranie = self.pliki.odbierz_pobranie(token, "10.77.0.10")
        self.pliki.otworz_pobranie(pobranie)
        self.wykonawca.otworz_strumien.assert_called_once_with("danaco-web", "pliki", ["pobierz", "-"], {"sciezka": "/etc/hosts", "podglad": True}, zrodlo="pliki-pobierz")


class TestZgodnosciZModulem(unittest.TestCase):
    def test_dawna_sciezka_to_ten_sam_modul(self) -> None:
        self.assertIs(pliki_serwerow, serwerow)

    def test_nazwy_uzywane_przez_innych_sa_dostepne_z_jednego_zrodla(self) -> None:
        """`serwer.py` importuje `LIMIT_OPERACJI_S` i `zamknij_wyjscia`, testy `Pobranie`: wszystko to są obiekty wykonawcy zdalnego."""
        self.assertIs(serwerow.LIMIT_OPERACJI_S, zdalne.LIMIT_OPERACJI_S)
        self.assertIs(serwerow.zamknij_wyjscia, zdalne.zamknij_wyjscia)
        self.assertIs(serwerow.Pobranie, zdalne.Pobranie)
        for nazwa in serwerow.__all__:
            self.assertTrue(hasattr(serwerow, nazwa), nazwa)

    def test_adapter_jest_cienki(self) -> None:
        """Adapter zawiera tylko listy operacji i odwzorowanie wysyłania, więc mieści się w 120 wierszach (C.7)."""
        wiersze = Path(serwerow.__file__).read_text(encoding="utf-8").count("\n")
        self.assertLessEqual(wiersze, 120)

    def test_adapter_nie_zna_sposobu_uruchamiania_procesow(self) -> None:
        """Procesy, `shlex` i budowa polecenia SSH są w wykonawcy; adapter importuje tylko jego klasy."""
        importowane: set[str] = set()
        for wezel in ast.walk(ast.parse(Path(serwerow.__file__).read_text(encoding="utf-8"))):
            if isinstance(wezel, ast.Import):
                importowane.update(a.name for a in wezel.names)
            elif isinstance(wezel, ast.ImportFrom):
                importowane.add(("." * wezel.level) + (wezel.module or ""))
                importowane.update(a.name for a in wezel.names)
        self.assertFalse(importowane & {"subprocess", "shlex", "json", "threading", "ssh_do", "..serwery.sasiedzi", "...sasiedzi"}, importowane)
        self.assertIn("..serwery.zdalne", importowane)


if __name__ == "__main__":
    unittest.main()
