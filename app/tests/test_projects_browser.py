# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strony „Projekty” i „Repozytoria” w prawdziwej przeglądarce: pakiet na żądanie, lista i szczegóły projektów, repozytoria z klonami, filtry w adresie, podgląd w wbudowanej
przeglądarce, błędy, telefon i axe-core. Odpowiedzi API `/api/projects…` i `/api/repositories…` wylicza prawdziwy kod backendu (`projects_browser_data`), a mock
`browser/projects_mock.cjs` w serwerze próbnym tylko je oddaje."""

import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.page import wygeneruj

from . import projects_browser_data
from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE = Path(__file__).resolve().parent / "browser" / "projects.cjs"


def przygotuj_katalog_scenariuszy(katalog: Path, port: int) -> None:
    teraz = datetime.now(timezone.utc)
    stan = stan_zbiorczy([f"http://127.0.0.1:{port}"], teraz)
    (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
    (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(teraz), ensure_ascii=False), encoding="utf-8")
    (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
    dane = projects_browser_data.zbuduj(katalog / "dane-projektow")
    (katalog / "projects-api.json").write_text(json.dumps(dane, ensure_ascii=False), encoding="utf-8")


class TestProjektowIRepozytoriowWPrzegladarce(unittest.TestCase):
    def test_scenariusze_stron_projekty_i_repozytoria_w_chromium(self) -> None:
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
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(wyjscie)
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
