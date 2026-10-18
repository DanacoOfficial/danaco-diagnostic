"""Nazwy kont Claude właściciela z katalogu tokenów (`wspolne/tokeny_kont.py`): kolejność naturalna, pomijanie plików pustych i ukrytych."""

import unittest
from pathlib import Path

from danaco_diagnostic.wspolne import tokeny_kont

from ...pomoce.podstawa import PrzypadekZKatalogiem


class TestNazwKont(PrzypadekZKatalogiem):
    def zapisz(self, nazwa: str, tresc: str = "token") -> Path:
        sciezka = self.katalog / nazwa
        sciezka.write_text(tresc, encoding="utf-8")
        return sciezka

    def test_kolejnosc_uzycia_jest_naturalna_a_nie_alfabetyczna(self) -> None:
        for nazwa in ("konto-10", "konto-2", "konto-1", "account-2", "account-11"):
            self.zapisz(nazwa)
        self.assertEqual(tokeny_kont.nazwy_kont(self.katalog), ["account-2", "account-11", "konto-1", "konto-2", "konto-10"])

    def test_pliki_puste_ukryte_i_katalogi_sa_pomijane(self) -> None:
        self.zapisz("dobre")
        self.zapisz("puste", "")
        self.zapisz(".ukryte")
        (self.katalog / "podkatalog").mkdir()
        self.assertEqual(tokeny_kont.nazwy_kont(self.katalog), ["dobre"])

    def test_brak_katalogu_daje_pusta_liste(self) -> None:
        self.assertEqual(tokeny_kont.nazwy_kont(self.katalog / "nie-ma"), [])

    def test_funkcja_zwraca_tylko_nazwy_a_nie_tresc_tokenow(self) -> None:
        self.zapisz("konto-1", "sekretny-token")
        wynik = tokeny_kont.nazwy_kont(self.katalog)
        self.assertEqual(wynik, ["konto-1"])
        self.assertNotIn("sekretny-token", repr(wynik))


class TestKluczaNaturalnego(unittest.TestCase):
    def test_liczby_w_nazwie_porownywane_jako_liczby(self) -> None:
        self.assertLess(tokeny_kont._klucz_naturalny("a2"), tokeny_kont._klucz_naturalny("a10"))
        self.assertEqual(tokeny_kont._klucz_naturalny("a12b"), ["a", 12, "b"])


if __name__ == "__main__":
    unittest.main()
