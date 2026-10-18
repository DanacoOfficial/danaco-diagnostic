"""Złożony szablon strony jest jednym skryptem: druga deklaracja funkcji o tej samej nazwie po cichu zastępuje pierwszą w całej stronie."""

import re
import unittest
from collections import Counter
from pathlib import Path

from danaco_diagnostic.skladanie_interfejsu import zloz_szablon

SZABLON = Path(__file__).resolve().parent.parent / "szablon" / "index.html"


class TestSzablonu(unittest.TestCase):
    def test_funkcje_najwyzszego_poziomu_maja_unikalne_nazwy(self) -> None:
        nazwy = re.findall(r"^(?:async )?function (\w+)\(", zloz_szablon(SZABLON), re.M)
        self.assertGreater(len(nazwy), 1000)
        self.assertEqual(sorted(n for n, liczba in Counter(nazwy).items() if liczba > 1), [])

    def test_teksty_logowania_biora_nazwe_serwera_naprawczego_ze_stanu(self) -> None:
        """Serwer naprawczy się zmienia (dziś danaco-server), więc teksty o sprawdzaniu hasła biorą jego nazwę z `serwerLogowania()`
        (pole `serwer_akcji` stanu), a żaden tekst strony nie wpisuje nazwy serwera na stałe."""
        tresc = zloz_szablon(SZABLON)
        self.assertIn("function serwerLogowania()", tresc)
        self.assertRegex(tresc, r'function serwerLogowania\(\) \{[^}]*serwer_akcji')
        self.assertRegex(tresc, r"serwerLogowania\(\)[^\n]*(hasł|logowani|serwer)")
        for wzorzec in (r"na serwerze danaco-(nexus|server)", r"z serwerem danaco-(nexus|server)", r'"serwer_akcji"\) \|\| "danaco-'):
            with self.subTest(wzorzec=wzorzec):
                self.assertNotRegex(tresc, wzorzec)

    def test_stale_najwyzszego_poziomu_maja_unikalne_nazwy(self) -> None:
        nazwy = re.findall(r"^(?:const|let) (\w+)\b", zloz_szablon(SZABLON), re.M)
        self.assertEqual(sorted(n for n, liczba in Counter(nazwy).items() if liczba > 1), [])


if __name__ == "__main__":
    unittest.main()
