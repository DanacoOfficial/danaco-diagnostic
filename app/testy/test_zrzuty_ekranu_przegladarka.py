"""Narzędzie zrzutów ekranu w prawdziwej przeglądarce: dwa przebiegi na tym samym kodzie dają identyczne zrzuty."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from . import zrzuty_ekranu as z
from .test_strona_przegladarka import MODULY_NODE, ZMIENNA_WLACZAJACA

WIDOKI_PROBNE = "widok-pulpit,widok-serwer-danaco-nexus-trend,stan-okno-naprawy,stan-nawigacja-serwery,stan-asystent-panel"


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
                self.assertEqual(raport.plikow, 5 * 3)
            zestawienie = z.porownaj_katalogi(przebiegi[0], przebiegi[1], procesy=2)
            self.assertTrue(zestawienie.zgodnosc_pelna, z.opisz_raport(zestawienie))


if __name__ == "__main__":
    unittest.main()
