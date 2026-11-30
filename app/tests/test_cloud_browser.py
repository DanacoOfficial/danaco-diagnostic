# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Chmura” w prawdziwej przeglądarce: pakiet na żądanie, przegląd, alarmy, koszty, limity, OVH, Cloudflare (rekordy DNS, edycja za zgodą: formularz, okno z porównaniem i hasłem,
rekordy krytyczne, historia z cofnięciem, token bez prawa edycji), Hugging Face (przeglądanie, pobranie, wysyłanie i usunięcie z hasłem), magazyny sieciowe z alarmem 91 %, rclone,
błędy dostawców, telefon i axe-core. Zmiany DNS wykonuje wyłącznie mock w pamięci. Odpowiedzi API `/api/cloud/…` daje mock
`browser/cloud_mock.cjs` z danych wyliczonych prawdziwym kodem usługi (`cloud_browser_data.py`); test jest pomijany bez Node.js, Playwright i Chromium."""

import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.page import wygeneruj

from .cloud_browser_data import build_fixtures
from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIOS = Path(__file__).resolve().parent / "browser" / "cloud.cjs"


def prepare_directory(directory: Path, port: int) -> None:
    now = datetime.now(timezone.utc)
    state = stan_zbiorczy([f"http://127.0.0.1:{port}"], now)
    (directory / "stan.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    (directory / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(now), ensure_ascii=False), encoding="utf-8")
    (directory / "zywa.html").write_text(wygeneruj(state, SZABLON), encoding="utf-8")
    build_fixtures(directory)


class TestCloudInBrowser(unittest.TestCase):
    def test_cloud_scenarios_in_chromium(self) -> None:
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        node = shutil.which("node")
        modules = os.environ.get("NODE_PATH") or MODULY_NODE
        if node is None or not (Path(modules) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        environment = dict(os.environ, NODE_PATH=modules)
        environment.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
        if "AXE_CORE" not in environment:
            for candidate in (Path(modules) / "axe-core" / "axe.min.js", Path(modules) / "@axe-core" / "cli" / "node_modules" / "axe-core" / "axe.min.js"):
                if candidate.is_file():
                    environment["AXE_CORE"] = str(candidate)
                    break
        with socket.create_server(("127.0.0.1", 0)) as sock, tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as tmp:
            port = sock.getsockname()[1]
            directory = Path(tmp)
            prepare_directory(directory, port)
            code, output = _uruchom_scenariusze([node, str(SCENARIOS), str(directory), str(port)], environment, directory, sock)
        if code == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(output)
        self.assertEqual(code, 0, output)


if __name__ == "__main__":
    unittest.main()
