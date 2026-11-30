# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wspólne pomoce testów historii czynności: dane próbne dwóch serwerów (`tests/data/activity-log/`) i fałszywy odczyt drugiego serwera bez SSH."""

import dataclasses
import json
import shutil
import types
from pathlib import Path
from typing import Any

from danaco_diagnostic import activity_log as al
from danaco_diagnostic.authentication import BladAkcji

from .base import ustawienia_probne

DANE = Path(__file__).resolve().parent / "data" / "activity-log"


def zloz_serwery(katalog: Path) -> tuple[Any, Any]:
    """Ustawienia dwóch serwerów próbnych (danaco-nexus czyta lokalnie, danaco-server przez fałszywe SSH) z dziennikami skopiowanymi z danych próbnych."""
    wynik = []
    for nazwa, inny in (("danaco-nexus", "danaco-server"), ("danaco-server", "danaco-nexus")):
        wyjscie = katalog / nazwa
        logi = wyjscie / "wyjscie" / "logs"
        logi.mkdir(parents=True)
        for plik in (DANE / nazwa).glob("akcje-*.jsonl"):
            shutil.copy(plik, logi / plik.name)
        u = ustawienia_probne(wyjscie, serwer=nazwa, sasiedzi=[{"serwer": inny, "adresy": [], "ssh": inny, "ssh_konto": "admin"}])
        wynik.append(u)
    dane_drukarki = katalog / "danaco-nexus" / "wyjscie" / "data" / "printer"
    shutil.copytree(DANE / "danaco-nexus-data" / "printer", dane_drukarki)
    nexus = dataclasses.replace(wynik[0], printer=types.SimpleNamespace(data_dir=katalog / "danaco-nexus" / "wyjscie" / "data"))
    return nexus, wynik[1]


class FalszyweOdczyty:
    """`OdczytySerwerow` bez SSH: odczyt drugiego serwera wykonuje ten sam kod na jego ustawieniach (jak polecenie `zarzadzanie-odczyt`)."""

    def __init__(self, zdalne: dict[str, Any]) -> None:
        self.zdalne = zdalne
        self.wywolania: list[tuple[str, str, dict[str, Any]]] = []
        self.awaria: dict[str, BladAkcji] = {}

    def odczytaj(self, serwer: str, nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
        self.wywolania.append((serwer, nazwa, parametry))
        if serwer in self.awaria:
            raise self.awaria[serwer]
        return json.loads(json.dumps(al.odczytaj_lokalnie(self.zdalne[serwer], parametry)))
