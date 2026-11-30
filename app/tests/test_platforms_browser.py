# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Widoki Platformy i Usługi firmy w prawdziwej przeglądarce (Chromium): lista platform z oceną stanu, filtry i sortowanie w adresie, widok platformy z kartami, usługi firmy,
stany błędu i brak połączenia, telefon 400 px i axe-core (scenariusze `browser/platforms.cjs`). Odpowiedzi API liczy prawdziwy kod zaplecza na danych próbnych."""

import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.page import wygeneruj

from . import platforms_helpers
from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE = Path(__file__).resolve().parent / "browser" / "platforms.cjs"


def przygotuj_katalog_scenariuszy(katalog: Path, port: int) -> None:
    """Stan i strona jak w teście szkieletu strony oraz odpowiedzi API Platform z prawdziwego kodu (`platforms-list.json`, `platforms-services.json`, `platforms-detail-<id>.json`)."""
    teraz = datetime.now(timezone.utc)
    stan = stan_zbiorczy([f"http://127.0.0.1:{port}"], teraz)
    (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
    (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(teraz), ensure_ascii=False), encoding="utf-8")
    (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
    (katalog / "offline.html").write_text(wygeneruj(stan_zbiorczy(["http://127.0.0.1:1"]), SZABLON), encoding="utf-8")
    platforms_helpers.odpowiedzi(katalog)


class TestPlatformyWPrzegladarce(unittest.TestCase):
    def test_scenariusze_platform_i_uslug_firmy_w_chromium(self) -> None:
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


class TestDanychPrzegladarki(unittest.TestCase):
    """Odpowiedzi API dla stubu (bez Chromium): zapisane pliki mają kształt używany przez widoki i opisują zamierzone przypadki."""

    def test_odpowiedzi_stubu_maja_listy_szczegoly_i_uslugi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            katalog = Path(tmp)
            przygotuj_katalog_scenariuszy(katalog, 18999)
            lista = json.loads((katalog / "platforms-list.json").read_text(encoding="utf-8"))
            self.assertEqual(len(lista["platformy"]), 14)
            stany = {p["id"]: p["stan"] for p in lista["platformy"]}
            self.assertEqual({k: v for k, v in stany.items() if v != "ok"}, {"lex": "critical", "core": "critical", "nexus-1": "warning"})
            uslugi = json.loads((katalog / "platforms-services.json").read_text(encoding="utf-8"))
            self.assertEqual(len(uslugi["uslugi"]), 15)
            for platforma in lista["platformy"]:
                szczegoly = json.loads((katalog / f"platforms-detail-{platforma['id']}.json").read_text(encoding="utf-8"))
                self.assertEqual(szczegoly["platforma"]["id"], platforma["id"])
            self.assertTrue((katalog / "offline.html").is_file())


if __name__ == "__main__":
    unittest.main()
