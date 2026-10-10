"""Lista procesów na żądanie, pomiar katalogów w głąb z usuwaniem do kosza oraz macierze RAID i dyski w prawdziwej przeglądarce."""

import copy
import json
import os
import shutil
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic import alarmy, zdrowie_dyskow
from danaco_diagnostic.kontekst import Kontekst
from danaco_diagnostic.strona import wygeneruj

from .podstawa import ustawienia_probne
from .stan_probny import odczyt_dysku_nvme_probny, stan_zbiorczy, szczegoly_stron
from .test_strona_przegladarka import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze
from .test_zdrowie_dyskow import MDSTAT_ZDEGRADOWANY

SCENARIUSZE_PROCESOW_I_DYSKOW = Path(__file__).resolve().parent / "przegladarka" / "procesy-dyski.cjs"
ALARMY_ZDROWIA_DYSKOW = ("dysk:raid-", "dysk:zdrowie-")


def stan_ze_zdegradowana_macierza(stan: dict, katalog: Path) -> dict:
    """Stan serwera z macierzą bez jednego dysku, dyskiem w stanie krytycznym i alarmami policzonymi prawdziwym kodem."""
    zdegradowany = copy.deepcopy(stan)
    nexus = zdegradowany["serwery"]["danaco-nexus"]
    nexus["zdrowie_dyskow"] = {
        "macierze": {"dostepne": True, "powod": None, "lista": zdrowie_dyskow.rozbierz_mdstat(MDSTAT_ZDEGRADOWANY)},
        "dyski": {"dostepne": True, "powod": None, "odczytano": nexus["zdrowie_dyskow"]["dyski"]["odczytano"], "lista": [
            zdrowie_dyskow.dysk_z_odczytu(odczyt_dysku_nvme_probny("/dev/nvme0")),
            zdrowie_dyskow.dysk_z_odczytu(odczyt_dysku_nvme_probny("/dev/nvme1", critical_warning=1, media_errors=4)),
        ]},
    }
    kontekst = Kontekst(ustawienia_probne(katalog), {}, wykonawca=lambda argv, czas_s: (0, ""))
    nowe = [a for a in alarmy.zbierz(kontekst, nexus) if a["id"].startswith(ALARMY_ZDROWIA_DYSKOW)]
    nexus["alarmy"] = nowe + nexus["alarmy"]
    return zdegradowany


class TestProcesowIDyskowWPrzegladarce(unittest.TestCase):
    def test_scenariusze_procesow_i_dyskow_w_chromium(self) -> None:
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
            (katalog / "stan-zdegradowany.json").write_text(json.dumps(stan_ze_zdegradowana_macierza(stan, katalog), ensure_ascii=False), encoding="utf-8")
            (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(datetime.now(timezone.utc)), ensure_ascii=False), encoding="utf-8")
            (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE_PROCESOW_I_DYSKOW), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(wyjscie)
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
