# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strony pomocnicze (etap C8) w prawdziwej przeglądarce: Pomoc, „Nie ma takiej strony”, Profil, Dodaj serwer, stan połączenia i stopka, Samouczek terminala, logowanie
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Strony pomocnicze w prawdziwej przeglądarce: Pomoc, „Nie ma takiej strony”, Profil, Dodaj serwer, stan połączenia i stopka, Samouczek terminala, logowanie
i ustawienia asystenta na wspólnych klockach widoków; axe-core, 400 i 1366 px (scenariusze `browser/misc-pages.cjs`)."""

import os
import shutil
import socket
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic.page import wygeneruj

from .sample_state import stan_zbiorczy
from .test_page_shell_browser import przygotuj_katalog_scenariuszy
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE = Path(__file__).resolve().parent / "browser" / "misc-pages.cjs"


class TestMiscPagesInBrowser(unittest.TestCase):
    def test_scenariusze_stron_pomocniczych_w_chromium(self) -> None:
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        wezel = shutil.which("node")
        moduly = os.environ.get("NODE_PATH") or MODULY_NODE
        if wezel is None or not (Path(moduly) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        srodowisko = dict(os.environ, NODE_PATH=moduly)
        srodowisko.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
        if "AXE_CORE" not in srodowisko:
            for kandydat in (Path(moduly) / "axe-core" / "axe.min.js", Path(moduly) / "@axe-core" / "cli" / "node_modules" / "axe-core" / "axe.min.js"):
                if kandydat.is_file():
                    srodowisko["AXE_CORE"] = str(kandydat)
                    break
        with socket.create_server(("127.0.0.1", 0)) as gniazdo, tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as tmp:
            port = gniazdo.getsockname()[1]
            katalog = Path(tmp)
            przygotuj_katalog_scenariuszy(katalog, port)
            (katalog / "offline.html").write_text(wygeneruj(stan_zbiorczy(["http://127.0.0.1:1"]), SZABLON), encoding="utf-8")
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(wyjscie)
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
