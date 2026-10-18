"""Hierarchia wyjątków rdzenia: komunikat, kod i pola dodatkowe; dawne nazwy w `kontekst` i `ustawienia` wskazują te same klasy."""

import unittest

from danaco_diagnostic import kontekst, ustawienia
from danaco_diagnostic.rdzen import bledy


class TestWyjatkowRdzenia(unittest.TestCase):
    def test_komunikat_kod_i_dodatkowe(self) -> None:
        blad = bledy.BladProgramu("Nie udało się.", "kod-bledu", serwer="danaco-nexus")
        self.assertEqual((str(blad), blad.komunikat, blad.kod, blad.dodatkowe), ("Nie udało się.", "Nie udało się.", "kod-bledu", {"serwer": "danaco-nexus"}))
        self.assertEqual((bledy.BladZrodla("x").kod, bledy.BladZrodla("x").dodatkowe), ("", {}))

    def test_dziedziczenie(self) -> None:
        self.assertTrue(issubclass(bledy.BladLimituCzasu, bledy.BladPolecenia))
        self.assertTrue(issubclass(bledy.BladPolecenia, bledy.BladZrodla))
        for klasa in (bledy.BladZrodla, bledy.BladUstawien):
            with self.subTest(klasa=klasa.__name__):
                self.assertTrue(issubclass(klasa, bledy.BladProgramu))
        self.assertIsInstance(bledy.BladLimituCzasu("x"), Exception)

    def test_dawne_miejsca_importu_wskazuja_te_same_klasy(self) -> None:
        self.assertIs(kontekst.BladZrodla, bledy.BladZrodla)
        self.assertIs(kontekst.BladPolecenia, bledy.BladPolecenia)
        self.assertIs(kontekst.BladLimituCzasu, bledy.BladLimituCzasu)
        self.assertIs(ustawienia.BladUstawien, bledy.BladUstawien)


if __name__ == "__main__":
    unittest.main()
