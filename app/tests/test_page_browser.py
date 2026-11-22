# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona w prawdziwej przeglądarce: scenariusze Playwright na serwerze próbnym API (wolne, więc tylko na życzenie)."""

import contextlib
import json
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.page import wygeneruj

from .sample_state import porzadek_probny, stan_zbiorczy, szczegoly_stron

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
SZABLON = KATALOG_APLIKACJI / "template" / "index.html"
SCENARIUSZE = Path(__file__).resolve().parent / "browser" / "scenarios.cjs"
MODULY_NODE = "/danaco-nexus/danaco-programs/code/node/lib/node_modules"
PRZEGLADARKI = "/danaco-nexus/danaco-cache/browsers/playwright"
ZMIENNA_WLACZAJACA = "DANACO_TESTY_PRZEGLADARKA"
KOD_BRAK_PRZEGLADARKI = 3
LIMIT_SCENARIUSZY_S = 900


def _uruchom_scenariusze(polecenie: list[str], srodowisko: dict[str, str], katalog: Path,
                         gniazdo: socket.socket | None = None) -> tuple[int, str]:
    """Scenariusze działają we własnej sesji, a po ich końcu (także po przekroczeniu czasu) cała grupa procesów jest
    kończona, żeby serwer próbny nie został w systemie; wyjście idzie do pliku, bo potok trzymany przez taki proces
    zawiesiłby czekanie na wynik. Serwer próbny dostaje gniazdo nasłuchujące otwarte tutaj: port wolny w chwili
    wyboru, a potem zwolniony, mógłby przejąć równoległy przebieg testów i scenariusze rozmawiałyby z cudzym serwerem."""
    dziennik = katalog / "scenariusze.log"
    with dziennik.open("w", encoding="utf-8") as plik:
        deskryptory = () if gniazdo is None else (gniazdo.fileno(),)
        proces = subprocess.Popen([*polecenie, *map(str, deskryptory)], env=srodowisko, stdout=plik, stderr=subprocess.STDOUT,
                                  start_new_session=True, pass_fds=deskryptory)
        try:
            kod = proces.wait(timeout=LIMIT_SCENARIUSZY_S)
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proces.pid, signal.SIGKILL)
            proces.wait()
    return kod, dziennik.read_text(encoding="utf-8")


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
        with socket.create_server(("127.0.0.1", 0)) as gniazdo, tempfile.TemporaryDirectory() as tmp:
            port = gniazdo.getsockname()[1]
            katalog = Path(tmp)
            stan = stan_zbiorczy([f"http://127.0.0.1:{port}"])
            (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
            (katalog / "porzadek.json").write_text(json.dumps(porzadek_probny(), ensure_ascii=False), encoding="utf-8")
            (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(datetime.now(timezone.utc)), ensure_ascii=False), encoding="utf-8")
            (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
            martwy = stan_zbiorczy(["http://127.0.0.1:1"])
            (katalog / "offline.html").write_text(wygeneruj(martwy, SZABLON), encoding="utf-8")
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
