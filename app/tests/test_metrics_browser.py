# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Skrypt pomiaru czasu na stronie w prawdziwej przeglądarce: scenariusze Playwright (wolne, więc tylko na życzenie)."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
SKRYPT_POMIARU = KATALOG_APLIKACJI / "metrics" / "o.js"
SCENARIUSZE = Path(__file__).resolve().parent / "metrics" / "scenarios.cjs"


class TestPomiaruWPrzegladarce(unittest.TestCase):
    def test_scenariusze_w_chromium(self) -> None:
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        wezel = shutil.which("node")
        moduly = os.environ.get("NODE_PATH") or MODULY_NODE
        if wezel is None or not (Path(moduly) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        srodowisko = dict(os.environ, NODE_PATH=moduly)
        srodowisko.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
        with tempfile.TemporaryDirectory() as tmp:
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE), str(SKRYPT_POMIARU)], srodowisko, Path(tmp))
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
