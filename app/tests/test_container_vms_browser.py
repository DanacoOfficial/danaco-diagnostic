# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Grupowanie kontenerów według projektu, usunięcie zatrzymanego kontenera, woluminy kontenerów, uruchomienie maszyny w strefie i pobranie jej wyników w prawdziwej przeglądarce."""

import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from danaco_diagnostic.page import wygeneruj

from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE_KONTENEROW_I_MASZYN = Path(__file__).resolve().parent / "browser" / "container-vms.cjs"


def stan_kontenerow_i_maszyn(adresy: list[str], teraz: datetime | None = None) -> dict[str, Any]:
    """Stan próbny z kontenerami w dwóch projektach (w tym zatrzymanym krytycznym) i z maszyną uruchomioną z tej strony."""
    teraz = teraz or datetime.now(timezone.utc)
    stan = stan_zbiorczy(adresy, teraz)
    nexus = stan["serwery"]["danaco-nexus"]
    zatrzymany = next(c for c in nexus["kontenery"]["lista"] if c["nazwa"] == "nexus-migracja-1")
    nexus["kontenery"]["lista"] += [
        {**zatrzymany, "nazwa": "poczta-przedsionek-1", "obraz": "stalwart:latest", "projekt": "nexus-mail-przedsionek"},
        {**zatrzymany, "nazwa": "nexus-db-1", "obraz": "postgres:17", "krytyczny": True},
    ]
    linux = next(s for s in nexus["maszyny"]["strefy"] if s["strefa"] == "linux")
    linux.update({"wolne_gniazda": 0, "akcje": []})
    linux["maszyny"][1].update({
        "stan": "dziala", "sesja": "danaco-diagnostic", "wlasciciel": "root", "rola": "admin", "od": (teraz - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "trwa_s": 300, "bezczynna_s": 20, "akcje": ["zatrzymaj-maszyne"], "uruchomiona_stad": True, "mozna_pobrac_wyniki": True,
    })
    return stan


class TestKontenerowIMaszynWPrzegladarce(unittest.TestCase):
    def test_scenariusze_kontenerow_i_maszyn_w_chromium(self) -> None:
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
        with socket.create_server(("127.0.0.1", 0)) as gniazdo, tempfile.TemporaryDirectory() as tmp:
            port = gniazdo.getsockname()[1]
            katalog = Path(tmp)
            stan = stan_kontenerow_i_maszyn([f"http://127.0.0.1:{port}"])
            (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
            (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(datetime.now(timezone.utc)), ensure_ascii=False), encoding="utf-8")
            (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE_KONTENEROW_I_MASZYN), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(wyjscie)
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
