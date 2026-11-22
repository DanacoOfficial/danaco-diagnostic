# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona Przywracanie i bloki obszaru Kopie zapasowe w prawdziwej przeglądarce (Chromium, serwer próbny API).

Odpowiedzi operacji `kopie-*` dla kopii plikowych powstają tu z prawdziwego kodu (`backup_restore.py`) na katalogu testowym i trafiają do pliku obok stanu;
obraz maszyny (Veeam) i okno przywracania odtwarza mock `browser/stub-backup-restore.cjs`.
"""

import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.page import wygeneruj

from .backup_restore_helpers import write_browser_data
from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIOS = Path(__file__).resolve().parent / "browser" / "backup-restore.cjs"


class TestBackupRestoreInBrowser(unittest.TestCase):
    def test_backup_restore_scenarios_in_chromium(self) -> None:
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
        with socket.create_server(("127.0.0.1", 0)) as sock, tempfile.TemporaryDirectory() as tmp:
            port = sock.getsockname()[1]
            directory = Path(tmp)
            state = stan_zbiorczy([f"http://127.0.0.1:{port}"])
            (directory / "stan.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            (directory / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(datetime.now(timezone.utc)), ensure_ascii=False), encoding="utf-8")
            (directory / "zywa.html").write_text(wygeneruj(state, SZABLON), encoding="utf-8")
            write_browser_data(directory)
            code, output = _uruchom_scenariusze([node, str(SCENARIOS), str(directory), str(port)], environment, directory, sock)
        if code == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(output)
        self.assertEqual(code, 0, output)

    def test_browser_data_come_from_real_operations(self) -> None:
        """Plik danych serwera próbnego ma kształt odpowiedzi prawdziwego kodu: źródła, punkty, drzewa, podglądy, różnice i szukanie."""
        with tempfile.TemporaryDirectory() as tmp:
            data = write_browser_data(Path(tmp))
        self.assertEqual({s["id"] for s in data["sources"]["sources"]}, {"aio-baza", "nextcloud-core", "archiwum-testowe"})
        sources = {p["source"] for p in data["points"]["points"]}
        self.assertEqual(sources, {"aio-baza", "nextcloud-core", "archiwum-testowe"})
        archive = next(p["id"] for p in data["points"]["points"] if p["source"] == "archiwum-testowe")
        self.assertIn("/etc", [e["path"] for e in data["trees"][archive]["/"]["entries"]])
        self.assertIn("/etc/ssh/sshd_config", data["previews"][archive])
        self.assertEqual(data["compares"][archive]["/etc/hosts|"]["kod"], "brak-celu")
        self.assertTrue(data["compares"][archive]["/etc/hosts|" + data["live"]["hosts"]]["differs"])
        cloud = next(p["id"] for p in data["points"]["points"] if p["source"] == "nextcloud-core")
        self.assertNotIn("tajne-haslo-z-kopii", json.dumps(data["previews"][cloud]))
        self.assertTrue(data["searches"]["config"]["results"])
        self.assertEqual(data["searches"]["nic-takiego"]["results"], [])


if __name__ == "__main__":
    unittest.main()
