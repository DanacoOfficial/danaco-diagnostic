# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Skrypt pomiaru czasu na stronie: zobowiązania prywatności sprawdzane na tekście skryptu, bez przeglądarki."""

import re
import unittest
from pathlib import Path

KATALOG_POMIARU = Path(__file__).resolve().parents[1] / "metrics"
SKRYPT = (KATALOG_POMIARU / "o.js").read_text(encoding="utf-8")
DOZWOLONE_HOSTY = {
    "www.danaco-group.pl", "danaco-lex.pl", "www.danaco-lex.pl", "e-kancelaria.app", "www.e-kancelaria.app",
    "danaco-nexus.pl", "nexus.danaco-nexus.pl",
}
ZAKAZANE_ODWOLANIA = ("localStorage", "sessionStorage", "indexedDB", "document.cookie", "caches.", "openDatabase", "XMLHttpRequest")


class TestSkryptuPomiaru(unittest.TestCase):
    def test_skrypt_nie_zapisuje_nic_w_przegladarce(self) -> None:
        for odwolanie in ZAKAZANE_ODWOLANIA:
            self.assertNotIn(odwolanie, SKRYPT)

    def test_lista_hostow_jest_zgodna_z_decyzja(self) -> None:
        blok = re.search(r"DOZWOLONE_HOSTY = \[(.*?)\];", SKRYPT, re.S)
        self.assertIsNotNone(blok)
        self.assertEqual(set(re.findall(r'"([^"]+)"', blok.group(1))), DOZWOLONE_HOSTY)
        self.assertNotIn("app.danaco-nexus.pl", SKRYPT)

    def test_skrypt_respektuje_gpc_i_do_not_track(self) -> None:
        self.assertIn("navigator.globalPrivacyControl === true", SKRYPT)
        self.assertIn('navigator.doNotTrack === "1"', SKRYPT)

    def test_skrypt_nie_laduje_zasobow_z_zewnatrz(self) -> None:
        self.assertNotRegex(SKRYPT, r"https?://")

    def test_katalog_ma_opis_z_wymaganymi_sekcjami(self) -> None:
        opis = (KATALOG_POMIARU / "README.md").read_text(encoding="utf-8")
        for sekcja in ("## Cel", "## Kto korzysta", "## Wykaz", "## Sprzątanie"):
            self.assertIn(sekcja, opis)


if __name__ == "__main__":
    unittest.main()
