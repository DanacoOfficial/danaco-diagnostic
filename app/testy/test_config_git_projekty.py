"""Nazwy projektów z katalogów konfiguracji: projekty z przedrostkiem `danaco-` w nazwie (Danaco Official, Danaco Too)."""

import unittest

from danaco_diagnostic import config_git


class TestProjektyZPrzedrostkiem(unittest.TestCase):
    def test_projekt_z_katalogu(self) -> None:
        przypadki = {
            "danaco-official-config": "danaco-official", "danaco-official": "danaco-official",
            "danaco-too-config": "danaco-too", "danaco-too": "danaco-too",
            "danaco-lex-pl-config": "lex-pl", "danaco-e-kancelaria-config": "e-kancelaria",
        }
        for katalog, projekt in przypadki.items():
            with self.subTest(katalog=katalog):
                self.assertEqual(config_git.projekt_z_katalogu(katalog), projekt)

    def test_czlon_katalogu_odwraca_projekt(self) -> None:
        for projekt, czlon in (("danaco-too", "too"), ("danaco-official", "official"), ("lex-pl", "lex-pl")):
            with self.subTest(projekt=projekt):
                self.assertEqual(config_git.czlon_katalogu(projekt), czlon)
                self.assertEqual(config_git.projekt_z_katalogu(f"danaco-{czlon}-config"), projekt)

    def test_rozbierz_plik_miejsca_daje_pelna_nazwe_projektu_jak_rejestr_miejsc(self) -> None:
        """Projekty z przedrostkiem `danaco-` w nazwie nie tracą go przy rozbieraniu ścieżki (historia zmian i cofanie porównują projekt z rejestrem miejsc)."""
        przypadki = {
            "danaco-code-cli-config/danaco-official-config/asystent/ustawienia.json": ("danaco-official", "asystent", config_git.UKLAD_NOWY, "ustawienia.json"),
            "danaco-code-cli-config/danaco-too-config/voice/zmienne.json": ("danaco-too", "voice", config_git.UKLAD_NOWY, "zmienne.json"),
            "danaco-code-cli-config/danaco-lex-pl-config/pomocnik/zmienne.json": ("lex-pl", "pomocnik", config_git.UKLAD_NOWY, "zmienne.json"),
            "danaco-code-cli-config/danaco-official/asystent/zmienne.json": ("danaco-official", "asystent", config_git.UKLAD_DAWNY, "zmienne.json"),
        }
        for sciezka, oczekiwane in przypadki.items():
            with self.subTest(sciezka=sciezka):
                self.assertEqual(config_git.rozbierz_plik_miejsca(sciezka), oczekiwane)

    def test_katalog_miejsca_danaco_too(self) -> None:
        self.assertTrue(config_git.katalog_miejsca_wzgledny("danaco-too", "voice", config_git.UKLAD_NOWY).endswith("/danaco-too-config/voice"))


if __name__ == "__main__":
    unittest.main()
