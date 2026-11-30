# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Git” w prawdziwej przeglądarce: lista klonów obu serwerów, kolejka zatwierdzania, różnice, commit, scalenie, push z hasłem, cofnięcie, odrzucenie, historia,
gałęzie, porównanie, 400 px i axe-core. Odczyty i akcje wykonuje prawdziwy kod usługi na tymczasowych repozytoriach (`git_test_server`), bez sieci."""

import json
import os
import shutil
import socket
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.page import wygeneruj

from .git_test_server import SerwerGit
from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIOS = Path(__file__).resolve().parent / "browser" / "git.cjs"


class TestGitWPrzegladarce(unittest.TestCase):
    def test_scenariusze_strony_git_w_chromium(self) -> None:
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
            stan = stan_zbiorczy([f"http://127.0.0.1:{port}"])
            (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
            (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(datetime.now(timezone.utc)), ensure_ascii=False), encoding="utf-8")
            (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
            serwer = SerwerGit(katalog / "repozytoria")
            watek = threading.Thread(target=serwer.serve_forever, daemon=True)
            watek.start()
            srodowisko["DANACO_GIT_SERWER"] = serwer.adres
            try:
                kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIOS), str(katalog), str(port)], srodowisko, katalog, gniazdo)
            finally:
                serwer.shutdown()
                serwer.server_close()
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(wyjscie)
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
