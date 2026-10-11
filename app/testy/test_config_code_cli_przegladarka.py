"""Sekcja „Code CLI” na stronie miejsca Danaco Config w prawdziwej przeglądarce: grupy, wyszukiwarka, filtr, kontrolki według typu, blokady z powodem,
wartość startowa, podgląd zmian `code-cli:<id>` drogą formularza zmiany i zapis przez okno potwierdzenia (scenariusze `przegladarka/config-code-cli.cjs`)."""

import unittest
from pathlib import Path

from .test_danaco_config_przegladarka import uruchom_scenariusze

SCENARIUSZE = Path(__file__).resolve().parent / "przegladarka" / "config-code-cli.cjs"


class TestSekcjiCodeCliWPrzegladarce(unittest.TestCase):
    def test_scenariusze_sekcji_code_cli_w_chromium(self) -> None:
        uruchom_scenariusze(self, SCENARIUSZE)


if __name__ == "__main__":
    unittest.main()
