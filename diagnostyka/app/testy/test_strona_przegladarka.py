"""Strona w prawdziwej przeglądarce: scenariusze Playwright na serwerze próbnym API (wolne, więc tylko na życzenie)."""

import json
import os
import shutil
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path

from diagnostyka.strona import wygeneruj

from .stan_probny import stan_zbiorczy

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
SZABLON = KATALOG_APLIKACJI / "szablon" / "index.html"
SCENARIUSZE = Path(__file__).resolve().parent / "przegladarka" / "scenariusze.cjs"
MODULY_NODE = "/danaco/programy/kod/node/lib/node_modules"
PRZEGLADARKI = "/danaco/cache/playwright"
ZMIENNA_WLACZAJACA = "DANACO_TESTY_PRZEGLADARKA"


def _wolny_port() -> int:
    with socket.socket() as gniazdo:
        gniazdo.bind(("127.0.0.1", 0))
        return gniazdo.getsockname()[1]


class TestStronyWPrzegladarce(unittest.TestCase):
    def test_scenariusze_w_chromium(self) -> None:
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        wezel = shutil.which("node")
        moduly = os.environ.get("NODE_PATH") or MODULY_NODE
        if wezel is None or not (Path(moduly) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        srodowisko = dict(os.environ, NODE_PATH=moduly)
        srodowisko.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
        if "AXE_CORE" not in srodowisko:
            for kandydat in (Path(moduly) / "axe-core" / "axe.min.js",
                             Path(moduly) / "@axe-core" / "cli" / "node_modules" / "axe-core" / "axe.min.js"):
                if kandydat.is_file():
                    srodowisko["AXE_CORE"] = str(kandydat)
                    break
        port = _wolny_port()
        with tempfile.TemporaryDirectory() as tmp:
            katalog = Path(tmp)
            stan = stan_zbiorczy([f"http://127.0.0.1:{port}"])
            (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
            (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
            martwy = stan_zbiorczy(["http://127.0.0.1:1"])
            (katalog / "offline.html").write_text(wygeneruj(martwy, SZABLON), encoding="utf-8")
            wynik = subprocess.run([wezel, str(SCENARIUSZE), str(katalog), str(port)], env=srodowisko, capture_output=True, text=True, timeout=900)
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)


if __name__ == "__main__":
    unittest.main()
