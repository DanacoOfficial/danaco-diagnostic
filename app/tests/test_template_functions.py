# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Złożony szablon strony jest jednym skryptem: druga deklaracja funkcji o tej samej nazwie po cichu zastępuje pierwszą w całej stronie."""

import re
import unittest
from collections import Counter
from pathlib import Path

from danaco_diagnostic.interface_assembly import zloz_szablon

SZABLON = Path(__file__).resolve().parent.parent / "template" / "index.html"


class TestSzablonu(unittest.TestCase):
    def test_funkcje_najwyzszego_poziomu_maja_unikalne_nazwy(self) -> None:
        nazwy = re.findall(r"^(?:async )?function (\w+)\(", zloz_szablon(SZABLON), re.M)
        self.assertGreater(len(nazwy), 1000)
        self.assertEqual(sorted(n for n, liczba in Counter(nazwy).items() if liczba > 1), [])

    def test_teksty_logowania_nie_wskazuja_na_stale_zadnego_serwera(self) -> None:
        """Serwer naprawczy się zmienia (dziś danaco-server), więc teksty o sprawdzaniu hasła biorą jego nazwę ze stanu albo mówią „naprawczy”."""
        tresc = zloz_szablon(SZABLON)
        for dawny_tekst in ("sprawdzane na serwerze danaco-nexus", "Sprawdza hasło na serwerze danaco-nexus", "Brak połączenia z serwerem danaco-nexus",
                            '"serwer_akcji") || "danaco-nexus"'):
            self.assertNotIn(dawny_tekst, tresc)
        self.assertIn("function serwerLogowania()", tresc)

    def test_stale_najwyzszego_poziomu_maja_unikalne_nazwy(self) -> None:
        nazwy = re.findall(r"^(?:const|let) (\w+)\b", zloz_szablon(SZABLON), re.M)
        self.assertEqual(sorted(n for n, liczba in Counter(nazwy).items() if liczba > 1), [])


if __name__ == "__main__":
    unittest.main()
