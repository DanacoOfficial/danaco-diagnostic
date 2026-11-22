# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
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

    def test_katalog_miejsca_danaco_too(self) -> None:
        self.assertTrue(config_git.katalog_miejsca_wzgledny("danaco-too", "voice", config_git.UKLAD_NOWY).endswith("/danaco-too-config/voice"))


if __name__ == "__main__":
    unittest.main()
