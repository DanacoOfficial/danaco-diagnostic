# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Historia czynności w prawdziwej przeglądarce: lista obu serwerów, filtry, sortowanie, strony, szczegóły, cofnięcia, eksport CSV, stany i dostępność.

Odpowiedzi serwera próbnego (`activity-log.json`) liczy prawdziwy kod usługi (`activity_log.zbierz`) na danych z `tests/data/activity-log/`
dla zapytań, które wysyła scenariusz; zapytanie bez zapisanej odpowiedzi kończy się w przeglądarce błędem."""

import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from danaco_diagnostic import activity_log as al
from danaco_diagnostic.page import wygeneruj

from .activity_log_helpers import FalszyweOdczyty, zloz_serwery
from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE = Path(__file__).resolve().parent / "browser" / "activity-log.cjs"
DOMYSLNE = {"sortuj": "time", "kierunek": "desc", "strona": "1", "na_stronie": "15"}
EKSPORT = {"eksport": "1", "sortuj": "time", "kierunek": "desc"}


def zapytanie(**pola: str) -> dict[str, str]:
    return {**DOMYSLNE, **pola}


# Zapytania, które wysyła scenariusz (kolejność pól nie ma znaczenia: klucz to posortowany obiekt JSON).
ZAPYTANIA_SCENARIUSZA: list[dict[str, str]] = [
    zapytanie(), zapytanie(na_stronie="50"), zapytanie(rodzaj="file"),zapytanie(rodzaj="file", wynik="failed"), zapytanie(rodzaj="printer", wynik="failed"), zapytanie(wynik="denied"),
    zapytanie(osoba="server:danaco-server"), zapytanie(serwer="danaco-server"), zapytanie(q="biuro@"), zapytanie(od="2026-10-21"), zapytanie(od="2026-10-21", do="2026-10-21"),
    zapytanie(rodzaj="trash", wynik="ok"), zapytanie(sortuj="result", kierunek="asc", na_stronie="50"), zapytanie(sortuj="result", kierunek="desc", na_stronie="50"), zapytanie(sortuj="time", kierunek="asc", na_stronie="50"),
    zapytanie(sortuj="source", kierunek="asc", na_stronie="50"), zapytanie(strona="2"), zapytanie(strona="3"), dict(EKSPORT), {**EKSPORT, "rodzaj": "file"},
]


def klucz_zapytania(pola: dict[str, str]) -> str:
    return json.dumps(dict(sorted(pola.items())), separators=(",", ":"), ensure_ascii=False)


def odpowiedzi_probne(katalog: Path) -> dict[str, Any]:
    nexus, server = zloz_serwery(katalog)
    odczyty = FalszyweOdczyty({"danaco-server": server})
    wynik: dict[str, Any] = {klucz_zapytania(p): al.zbierz(nexus, odczyty, p) for p in ZAPYTANIA_SCENARIUSZA}
    pusty = {"serwer": "danaco-nexus", "wpisy": [], "razem": 0, "liczniki": {"server": {}, "source": {}, "result": {}, "actor": {}}, "niepelny": False}
    wynik["pusty"] = al.polacz([pusty], [], al.normalizuj_parametry({}))
    return wynik


class TestOdpowiedziProbnych(unittest.TestCase):
    def test_odpowiedzi_sa_liczone_prawdziwym_kodem_dla_wszystkich_zapytan_scenariusza(self) -> None:
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as tmp:
            odpowiedzi = odpowiedzi_probne(Path(tmp))
        self.assertEqual(len(odpowiedzi), len(ZAPYTANIA_SCENARIUSZA) + 1)
        domyslna = odpowiedzi[klucz_zapytania(zapytanie())]
        self.assertEqual((domyslna["razem"], len(domyslna["wpisy"]), domyslna["stron"], domyslna["serwery_bez_danych"]), (32, 15, 3, []))
        pelna = odpowiedzi[klucz_zapytania(zapytanie(na_stronie="50"))]
        self.assertEqual((pelna["razem"], len(pelna["wpisy"]), pelna["stron"]), (32, 32, 1))
        self.assertEqual(len(odpowiedzi[klucz_zapytania(zapytanie(strona="3"))]["wpisy"]), 2)
        self.assertEqual(odpowiedzi[klucz_zapytania(EKSPORT)]["razem"], 32)
        self.assertEqual(odpowiedzi["pusty"]["razem"], 0)


class TestHistoriiCzynnosciWPrzegladarce(unittest.TestCase):
    def test_scenariusze_historii_czynnosci_w_chromium(self) -> None:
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
            (katalog / "activity-log.json").write_text(json.dumps(odpowiedzi_probne(katalog / "dane"), ensure_ascii=False), encoding="utf-8")
            (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(wyjscie)
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
