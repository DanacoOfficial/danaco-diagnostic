"""Podgląd i edycja repozytorium konfiguracji w prawdziwej przeglądarce: stan i drzewo plików, plik z różnicami gita, historia i cofanie, edycja z zatwierdzeniem,
testami i wdrożeniem, potwierdzenie ryzyka, wdrożenie i testy katalogu, stany błędu, telefon i axe-core. Odpowiedzi API pochodzą z prawdziwego repozytorium git (`dane_config.py`)."""

import unittest
from pathlib import Path

from .test_danaco_config_przegladarka import uruchom_scenariusze

SCENARIUSZE = Path(__file__).resolve().parent / "przegladarka" / "repozytorium-konfiguracji.cjs"


class TestRepozytoriumKonfiguracjiWPrzegladarce(unittest.TestCase):
    def test_scenariusze_repozytorium_konfiguracji_w_chromium(self) -> None:
        uruchom_scenariusze(self, SCENARIUSZE)


if __name__ == "__main__":
    unittest.main()
