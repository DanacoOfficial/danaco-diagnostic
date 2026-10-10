"""Usługa próbna testu e2e: asystent ma uruchamiać testowany kod, a nie program zainstalowany na produkcji."""

import unittest
from pathlib import Path

from testy.e2e import usluga_probna


class TestUstawienPrzedsionka(unittest.TestCase):
    def test_asystent_probny_uruchamia_kod_z_katalogu_wersji_i_miejsce_z_ustawien(self) -> None:
        wynik = usluga_probna.ustawienia_asystenta_probnego({"wlaczony": True, "program": ["/usr/local/sbin/danaco-diagnostic"], "miejsce": "diagnostic/asystent"}, Path("/tmp/probny"))
        self.assertEqual(wynik["program"][:3], ["/usr/bin/env", f"PYTHONPATH={usluga_probna.KATALOG_APLIKACJI}", "PYTHONDONTWRITEBYTECODE=1"])
        self.assertNotIn("/usr/local/sbin/danaco-diagnostic", wynik["program"])
        self.assertEqual(wynik["program"][-2:], ["-m", "danaco_diagnostic"])
        self.assertEqual(wynik["miejsce"], "diagnostic/asystent")
        self.assertEqual(wynik["katalog_roboczy"], "/tmp/probny/asystent")
        self.assertTrue(wynik["wlaczony"])


if __name__ == "__main__":
    unittest.main()
