# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Narzędzie zrzutów ekranu w prawdziwej przeglądarce: dwa przebiegi na tym samym kodzie dają identyczne zrzuty."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from . import screenshots as z
from .test_page_browser import MODULY_NODE, ZMIENNA_WLACZAJACA

WIDOKI_PROBNE = "widok-pulpit,widok-serwer-danaco-nexus-trend,stan-okno-naprawy,stan-nawigacja-serwery,stan-asystent-panel,stan-okno-wlasciwosci,stan-okno-edytora-niezapisane,stan-okno-ustawien-asystenta"


class TestZrzutowEkranuWPrzegladarce(unittest.TestCase):
    def test_dwa_przebiegi_daja_identyczne_zrzuty(self) -> None:
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        if shutil.which("node") is None or not (Path(os.environ.get("NODE_PATH") or MODULY_NODE) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        with tempfile.TemporaryDirectory() as tmp:
            przebiegi = [Path(tmp) / "pierwszy", Path(tmp) / "drugi"]
            for przebieg in przebiegi:
                raport = z.zrob_zrzuty(przebieg, procesy=2, widoki=WIDOKI_PROBNE)
                if raport.brak_przegladarki:
                    self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
                self.assertTrue(z.zrzuty_poprawne(raport), z.opisz_zrzuty(raport))
                self.assertEqual(raport.plikow, 8 * 3)
            zestawienie = z.porownaj_katalogi(przebiegi[0], przebiegi[1], procesy=2)
            self.assertTrue(zestawienie.zgodnosc_pelna, z.opisz_raport(zestawienie))

    def test_ramka_tresci_wiadomosci_nie_zglasza_wyjatku_strony(self) -> None:
        # Ramka z sandbox bez allow-same-origin: skrypty wstrzykiwane przez narzędzie nie mogą w niej czytać navigator.serviceWorker.
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        if shutil.which("node") is None or not (Path(os.environ.get("NODE_PATH") or MODULY_NODE) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        with tempfile.TemporaryDirectory() as tmp:
            raport = z.zrob_zrzuty(Path(tmp) / "wynik", procesy=1, widoki="widok-poczta-skrzynka-j-i1-m1", warianty="jasny-komputer")
            if raport.brak_przegladarki:
                self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
            self.assertTrue(z.zrzuty_poprawne(raport), z.opisz_zrzuty(raport))
            self.assertEqual(raport.plikow, 1)
            self.assertEqual(raport.bledy_strony, {})


if __name__ == "__main__":
    unittest.main()
