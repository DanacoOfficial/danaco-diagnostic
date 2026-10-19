"""Lista procesów na żądanie, pomiar katalogów w głąb z usuwaniem do kosza oraz macierze RAID i dyski w prawdziwej przeglądarce."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from danaco_diagnostic import alarmy, zdrowie_dyskow
from danaco_diagnostic.kontekst import BladLimituCzasu, Kontekst

from .pomoce import przegladarka
from .pomoce.podstawa import ustawienia_probne
from .pomoce.stan_probny import odczyt_dysku_nvme_probny
from .test_zdrowie_dyskow import MDSTAT_ZDEGRADOWANY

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


class TestProcesowIDyskowWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "procesy-dyski.cjs"

    def przygotuj_katalog(self, katalog: Path, port: int) -> dict[str, Any]:
        """Obok stanu: warianty ze zdegradowaną macierzą i z dyskami, których odczyt się zawiesił."""
        stan = super().przygotuj_katalog(katalog, port)
        przegladarka.zapisz_json(katalog / "stan-zdegradowany.json", stan_ze_zdegradowana_macierza(stan, katalog))
        przegladarka.zapisz_json(katalog / "stan-dyski-bez-odczytu.json", stan_z_dyskami_bez_odczytu(stan, katalog))
        return stan
