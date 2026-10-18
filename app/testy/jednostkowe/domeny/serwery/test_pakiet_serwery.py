"""Pakiet domeny serwerów: kody błędów zgodne z HTTP, wykaz modułów i aliasy dawnych ścieżek (etap 1 migracji)."""

import importlib
import unittest

from danaco_diagnostic import serwer
from danaco_diagnostic.domeny import serwery

ALIASY = {
    "sasiedzi": "domeny.serwery.sasiedzi", "dodawanie_serwerow": "domeny.serwery.dodawanie_serwerow", "polaczenia": "domeny.serwery.polaczenia",
    "dostep_tunel": "domeny.serwery.dostep_tunel",
    # Adaptery nad sąsiadami przeniesione do katalogów swoich domen (właściciele katalogów: W05, W10, W06).
    "pliki_serwerow": "domeny.pliki.serwerow", "poczta_serwerow": "domeny.poczta.serwerow", "zadania_szczegoly": "domeny.zarzadzanie.zadania_szczegoly",
}


class TestPakietuSerwery(unittest.TestCase):
    def test_kody_bledow_domeny_sa_w_tablicy_statusow_http(self) -> None:
        for kod, status in serwery.KODY_BLEDOW.items():
            with self.subTest(kod=kod):
                self.assertEqual(serwer.STATUSY_BLEDOW[kod], status)

    def test_wykaz_modulow_wskazuje_istniejace_moduly(self) -> None:
        for nazwa in serwery.__all__:
            with self.subTest(modul=nazwa):
                importlib.import_module(f"danaco_diagnostic.domeny.serwery.{nazwa}")
        self.assertEqual(serwery.__all__, sorted(serwery.__all__))

    def test_dawne_sciezki_sa_tym_samym_modulem(self) -> None:
        for stara, nowa in ALIASY.items():
            with self.subTest(modul=stara):
                dawny = importlib.import_module(f"danaco_diagnostic.{stara}")
                self.assertIs(dawny, importlib.import_module(f"danaco_diagnostic.{nowa}"))
                self.assertEqual(dawny.__name__, f"danaco_diagnostic.{nowa}")
        # Podstawienie przez dawną ścieżkę trafia do prawdziwego modułu (tak robią testy: `mock.patch("danaco_diagnostic.sasiedzi._dziala_jako_root")`).
        from danaco_diagnostic import sasiedzi
        from danaco_diagnostic.domeny.serwery import sasiedzi as nowe
        self.assertIs(sasiedzi.dziala_jako_root, nowe.dziala_jako_root)


if __name__ == "__main__":
    unittest.main()
