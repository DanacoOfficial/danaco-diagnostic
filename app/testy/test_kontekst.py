"""Pole `Kontekst.sekcja_konfiguracji_code_cli`: wstrzyknięcie sekcji stanu `danaco_config` przez kompozycję usługi (jak `sekcja_stron`).

Pozostałe zachowanie `Kontekst` (wykonawcy poleceń, pamięć między próbkami, `bezpiecznie`) sprawdza `jednostkowe/rdzen/test_kontekst.py`;
przy relokacji testów (fala 3) oba pliki łączą się w jeden."""

import dataclasses
import unittest
from unittest import mock

from danaco_diagnostic import config_raport, zbieracze
from danaco_diagnostic.rdzen.kontekst import Kontekst

from .pomoce.podstawa import PrzypadekZKatalogiem, ustawienia_probne

SEKCJA_PROBNA = {"dostepne": True, "miejsca": [], "uwagi": []}


def sekcja_stanu_danaco_config(k: Kontekst) -> dict | None:
    """Wynik zbieracza, którym `stan.zbierz_serwer` zbiera sekcję `danaco_config` (z tablicy `SEKCJE`)."""
    zbieracz = next(s for s in zbieracze.SEKCJE if s.nazwa == "danaco_config")
    return zbieracz.zbierz(k)


class TestSekcjiKonfiguracjiCodeCli(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = Kontekst(ustawienia_probne(self.katalog))

    def test_pole_jest_opcjonalne_i_domyslnie_puste(self) -> None:
        pole = {p.name: p for p in dataclasses.fields(Kontekst)}["sekcja_konfiguracji_code_cli"]
        self.assertIs(pole.default, None)
        self.assertIsNone(self.k.sekcja_konfiguracji_code_cli)
        self.assertIsNone(Kontekst(ustawienia_probne(self.katalog), sekcja_konfiguracji_code_cli=None).sekcja_konfiguracji_code_cli)

    def test_pole_jest_obok_sekcji_stron_a_kolejnosc_argumentow_pozycyjnych_nie_zmienia_sie(self) -> None:
        nazwy = [p.name for p in dataclasses.fields(Kontekst)]
        self.assertEqual(nazwy[:2], ["ustawienia", "poprzednia"])
        self.assertEqual(nazwy[nazwy.index("sekcja_stron") + 1], "sekcja_konfiguracji_code_cli")

    def test_dostawca_z_uslugi_jest_wolany_i_zastepuje_sieganie_do_raportu_domeny(self) -> None:
        self.k.sekcja_konfiguracji_code_cli = lambda: SEKCJA_PROBNA
        with mock.patch.object(config_raport, "sekcja_stanu") as zapas:
            self.assertIs(sekcja_stanu_danaco_config(self.k), SEKCJA_PROBNA)
        zapas.assert_not_called()

    def test_dostawca_podany_w_konstruktorze_dziala_tak_samo(self) -> None:
        k = Kontekst(ustawienia_probne(self.katalog), sekcja_konfiguracji_code_cli=lambda: {"dostepne": False, "powod": "próba"})
        with mock.patch.object(config_raport, "sekcja_stanu") as zapas:
            self.assertEqual(sekcja_stanu_danaco_config(k), {"dostepne": False, "powod": "próba"})
        zapas.assert_not_called()

    def test_bez_dostawcy_zbieracz_nie_przerywa_a_sekcja_to_wynik_raportu_domeny_albo_nic(self) -> None:
        """Do czasu wstrzyknięcia przez usługę zbieracz sięga do raportu domeny (zapas); po wstrzyknięciu zapasu nie ma, a brak dostawcy daje `None`,
        jak przy `sekcja_stron`. Test nie przypina żadnej z tych dróg, żeby usunięcie zapasu nie wymagało zmiany tego pliku."""
        with mock.patch.object(config_raport, "sekcja_stanu", return_value=SEKCJA_PROBNA) as zapas:
            wynik = sekcja_stanu_danaco_config(self.k)
        if wynik is not None:
            self.assertIs(wynik, SEKCJA_PROBNA)
            zapas.assert_called_once_with(self.k)
        else:
            zapas.assert_not_called()

    def test_pole_nie_psuje_sekcji_stron_ani_innych_wstrzykniec(self) -> None:
        self.k.sekcja_stron = lambda: {"dostepne": True}
        self.k.sekcja_konfiguracji_code_cli = lambda: SEKCJA_PROBNA
        strony = next(s for s in zbieracze.SEKCJE if s.nazwa == "strony")
        self.assertEqual(strony.zbierz(self.k), {"dostepne": True})
        self.assertIs(sekcja_stanu_danaco_config(self.k), SEKCJA_PROBNA)


if __name__ == "__main__":
    unittest.main()
