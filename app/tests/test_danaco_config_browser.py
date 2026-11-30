# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zakładka Danaco Config w prawdziwej przeglądarce: uruchomienia, alarmy i kod, raport, wersje Code CLI, strona miejsca, historia zmian, zmiana konfiguracji
z podglądem i zapisem, stany błędu, telefon i axe-core. Odpowiedzi API pochodzą z prawdziwego kodu zaplecza uruchomionego na próbnych serwerach (`config_data.py`)."""

import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.page import wygeneruj

from . import config_data
from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE = Path(__file__).resolve().parent / "browser" / "danaco-config.cjs"


def przygotuj_katalog_scenariuszy(katalog: Path, port: int) -> None:
    """Stan serwerów, strona i odpowiedzi zakładki z jednej chwili; odpowiedzi repozytorium konfiguracji powstają razem, bo trasy stuba są wspólne."""
    teraz = datetime.now(timezone.utc)
    stan = stan_zbiorczy([f"http://127.0.0.1:{port}"], teraz)
    (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
    (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(teraz), ensure_ascii=False), encoding="utf-8")
    (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
    config_data.zapisz_dane(katalog, teraz.timestamp(), katalog / "budowa")


def uruchom_scenariusze(przypadek: unittest.TestCase, scenariusze: Path) -> None:
    if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
        przypadek.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
    wezel = shutil.which("node")
    moduly = os.environ.get("NODE_PATH") or MODULY_NODE
    if wezel is None or not (Path(moduly) / "playwright").is_dir():
        przypadek.skipTest("Brak programu node albo modułu playwright.")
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
        kod, wyjscie = _uruchom_scenariusze([wezel, str(scenariusze), str(katalog), str(port)], srodowisko, katalog, gniazdo)
    if kod == KOD_BRAK_PRZEGLADARKI:
        przypadek.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
    if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
        print(wyjscie)
    przypadek.assertEqual(kod, 0, wyjscie)


class TestDanacoConfigWPrzegladarce(unittest.TestCase):
    def test_scenariusze_danaco_config_w_chromium(self) -> None:
        uruchom_scenariusze(self, SCENARIUSZE)


if __name__ == "__main__":
    unittest.main()
