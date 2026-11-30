# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Samoczynna aktualizacja strony w prawdziwej przeglądarce: przeładowanie po nowym wydaniu, czynności bez przerwania, powrót na pierwszy plan, service worker i powiadomienia."""

import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.page import wygeneruj

from .sample_state import porzadek_probny, stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE_AKTUALIZACJI = Path(__file__).resolve().parent / "browser" / "update.cjs"


class TestAktualizacjiWPrzegladarce(unittest.TestCase):
    def test_scenariusze_aktualizacji_w_chromium(self) -> None:
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        wezel = shutil.which("node")
        moduly = os.environ.get("NODE_PATH") or MODULY_NODE
        if wezel is None or not (Path(moduly) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        srodowisko = dict(os.environ, NODE_PATH=moduly)
        srodowisko.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
        with socket.create_server(("127.0.0.1", 0)) as gniazdo, tempfile.TemporaryDirectory() as tmp:
            port = gniazdo.getsockname()[1]
            katalog = Path(tmp)
            stan = stan_zbiorczy([f"http://127.0.0.1:{port}"])
            (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
            (katalog / "porzadek.json").write_text(json.dumps(porzadek_probny(), ensure_ascii=False), encoding="utf-8")
            (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(datetime.now(timezone.utc)), ensure_ascii=False), encoding="utf-8")
            (katalog / "zywa-a.html").write_text(wygeneruj(stan, SZABLON, "wydanie-a"), encoding="utf-8")
            (katalog / "zywa-b.html").write_text(wygeneruj(stan, SZABLON, "wydanie-b"), encoding="utf-8")
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE_AKTUALIZACJI), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
