# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Podgląd i edycja repozytorium konfiguracji w prawdziwej przeglądarce: stan i drzewo plików, plik z różnicami gita, historia i cofanie, edycja z zatwierdzeniem,
testami i wdrożeniem, potwierdzenie ryzyka, wdrożenie i testy katalogu, stany błędu, telefon i axe-core. Odpowiedzi API pochodzą z prawdziwego repozytorium git (`config_data.py`)."""

import unittest
from pathlib import Path

from .test_danaco_config_browser import uruchom_scenariusze

SCENARIUSZE = Path(__file__).resolve().parent / "browser" / "configuration-repository.cjs"


class TestRepozytoriumKonfiguracjiWPrzegladarce(unittest.TestCase):
    def test_scenariusze_repozytorium_konfiguracji_w_chromium(self) -> None:
        uruchom_scenariusze(self, SCENARIUSZE)


if __name__ == "__main__":
    unittest.main()
