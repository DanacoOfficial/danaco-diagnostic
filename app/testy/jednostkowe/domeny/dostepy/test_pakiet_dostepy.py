"""Pakiet domeny dostępów: kody błędów zgodne z HTTP, wykaz modułów, aliasy dawnych ścieżek i położenie wartości startowych (etap 1 migracji)."""

import importlib
import unittest

from danaco_diagnostic import serwer
from danaco_diagnostic.domeny import dostepy
from danaco_diagnostic.domeny.dostepy import akcje

ALIASY = {"dostepy": "domeny.dostepy.model", "dostepy_akcje": "domeny.dostepy.akcje", "dostepy_klucze": "domeny.dostepy.klucze", "dostepy_skutki": "domeny.dostepy.skutki"}


class TestPakietuDostepy(unittest.TestCase):
    def test_kody_bledow_domeny_sa_w_tablicy_statusow_http(self) -> None:
        for kod, status in dostepy.KODY_BLEDOW.items():
            with self.subTest(kod=kod):
                self.assertEqual(serwer.STATUSY_BLEDOW[kod], status)

    def test_wykaz_modulow_wskazuje_istniejace_moduly(self) -> None:
        for nazwa in dostepy.__all__:
            with self.subTest(modul=nazwa):
                importlib.import_module(f"danaco_diagnostic.domeny.dostepy.{nazwa}")
        self.assertEqual(dostepy.__all__, sorted(dostepy.__all__))

    def test_dawne_sciezki_sa_tym_samym_modulem(self) -> None:
        for stara, nowa in ALIASY.items():
            with self.subTest(modul=stara):
                self.assertIs(importlib.import_module(f"danaco_diagnostic.{stara}"), importlib.import_module(f"danaco_diagnostic.{nowa}"))

    def test_wartosci_startowe_sa_w_diagnostic_config(self) -> None:
        """Ścieżki liczone od `__file__` po przeniesieniu o dwa katalogi głębiej: `app/diagnostic-config` i `diagnostic-config` obok `app`."""
        self.assertEqual([k.parent.name for k in akcje.KANDYDACI_STARTOWI], ["app", akcje.KANDYDACI_STARTOWI[1].parent.name])
        self.assertTrue(any((k / akcje.PLIK_STARTOWY).is_file() for k in akcje.KANDYDACI_STARTOWI))
        self.assertIn("danaco-diagnostic-remote", akcje._tekst_startowy())


if __name__ == "__main__":
    unittest.main()
