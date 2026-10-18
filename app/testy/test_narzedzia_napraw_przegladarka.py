"""Narzędzia napraw w prawdziwej przeglądarce na serwerze próbnym API: obszar Połączenia (test na żywo, „Napraw wszystkie” przez okno skutków z fokusem
na tytule, dziennik kroków, ponowny test, stan błędu, odpowiedź bez komunikatu z tekstem zapasowym okna), Uwierzytelnienia (pomiar kont przez okno skutków), Dostępy (karty z odczytu, podgląd liczony sam,
polecenia kont technicznych, przełącznik kont do komputera, jedno okno z hasłem), Automatyzacje (wyłączenie harmonogramu, synchronizacja z planem),
paleta poleceń i okno skrótów, widok na telefonie, tryb ciemny i audyt dostępności (axe)."""

import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.strona import wygeneruj

from .stan_probny import stan_zbiorczy, szczegoly_stron
from .test_strona_przegladarka import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE_NARZEDZI = Path(__file__).resolve().parent / "przegladarka" / "narzedzia-napraw.cjs"


class TestNarzedziNaprawWPrzegladarce(unittest.TestCase):
    def test_scenariusze_narzedzi_napraw_w_chromium(self) -> None:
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
            stan = stan_zbiorczy([f"http://127.0.0.1:{port}"])
            (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
            (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(datetime.now(timezone.utc)), ensure_ascii=False), encoding="utf-8")
            (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE_NARZEDZI), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(wyjscie)
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
