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
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import alarmy, zdrowie_dyskow
from danaco_diagnostic.kontekst import BladLimituCzasu, Kontekst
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


def stan_z_dyskami_bez_odczytu(stan: dict, katalog: Path) -> dict:
    """Stan serwera, w którym jeden dysk przestał odpowiadać po odczycie z oceną krytyczną, a drugi nie odpowiedział ani razu: sekcja zbudowana prawdziwym odczytem dysków."""
    odczyty = {
        "/dev/nvme0": odczyt_dysku_nvme_probny("/dev/nvme0"),
        "/dev/nvme1": odczyt_dysku_nvme_probny("/dev/nvme1", critical_warning=1, media_errors=4),
        "/dev/nvme2": odczyt_dysku_nvme_probny("/dev/nvme2"),
    }
    zawieszone: set[str] = set()

    def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
        if argv[:2] == ["smartctl", "--scan"]:
            return 0, json.dumps({"devices": [{"name": nazwa, "type": "nvme"} for nazwa in odczyty]})
        if argv[-1] in zawieszone:
            raise BladLimituCzasu(f"Polecenie smartctl nie odpowiedziało w ciągu {czas_s:g} s.")
        return 0, json.dumps(odczyty[argv[-1]])

    pamiec: dict = {}
    zegar_s = 0.0
    nexus = copy.deepcopy(stan)["serwery"]["danaco-nexus"]
    with mock.patch.object(zdrowie_dyskow, "time", SimpleNamespace(monotonic=lambda: zegar_s)):
        for zawieszone_w_odczycie in ({"/dev/nvme2"}, {"/dev/nvme1", "/dev/nvme2"}):
            zawieszone = zawieszone_w_odczycie
            zegar_s += zdrowie_dyskow.ODSWIEZANIE_ODCZYTU_DYSKOW_S
            sekcja = zdrowie_dyskow.zbierz(Kontekst(ustawienia_probne(katalog), pamiec, wykonawca=wykonawca))
    nexus["zdrowie_dyskow"] = {**nexus["zdrowie_dyskow"], "dyski": sekcja["dyski"]}
    kontekst = Kontekst(ustawienia_probne(katalog), {}, wykonawca=lambda argv, czas_s: (0, ""))
    nexus["alarmy"] = [a for a in alarmy.zbierz(kontekst, nexus) if a["id"].startswith(ALARMY_ZDROWIA_DYSKOW)] + nexus["alarmy"]
    return {**stan, "serwery": {**stan["serwery"], "danaco-nexus": nexus}}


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
            (katalog / "stan-dyski-bez-odczytu.json").write_text(json.dumps(stan_z_dyskami_bez_odczytu(stan, katalog), ensure_ascii=False), encoding="utf-8")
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
