"""Polecenie `stan`: jednorazowo wypisuje stan serwera jako JSON (z `--zbiorczy` także stan pozostałych serwerów Danaco)."""

import argparse
import json
import sys
import time
from typing import Any

from ..domeny.serwery.sasiedzi import Sasiedzi
from ..domeny.wlasciciel.uwierzytelnianie import Uwierzytelnianie
from ..rdzen.kontekst import Kontekst
from ..ustawienia import Ustawienia
from ..zbieracze import stan as modul_stanu

NAZWA = "stan"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    stan = podparsery.add_parser(NAZWA, help="jednorazowo wypisuje stan serwera jako JSON")
    stan.add_argument("--zbiorczy", action="store_true", help="dołącz stan pozostałych serwerów Danaco (stan zbiorczy)")


def stan_lokalny(ustawienia: Ustawienia) -> dict[str, Any]:
    """Dwie próbki w odstępie sekundy: pierwsza ustawia liczniki, druga daje procent procesora i wymianę stron.
    Historię alarmów prowadzi tylko usługa; jednorazowe polecenie pisałoby do jej pliku równolegle z nią i gubiło wpisy."""
    poprzednia: dict[str, Any] = {}
    modul_stanu.zbierz_serwer(Kontekst(ustawienia, poprzednia, zapisuje_historie_alarmow=False))
    time.sleep(1.0)
    return modul_stanu.zbierz_serwer(Kontekst(ustawienia, poprzednia, zapisuje_historie_alarmow=False))


def wykonaj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    lokalny = stan_lokalny(ustawienia)
    wynik: dict[str, Any] = lokalny
    if argumenty.zbiorczy:
        uwierzytelnianie = Uwierzytelnianie(ustawienia)
        sasiedzi = Sasiedzi(ustawienia, uwierzytelnianie)
        sasiedzi.odswiez_wszystkich()
        mozliwe, powod, _ = uwierzytelnianie.dostepnosc()
        stany = {s.serwer: w for s in ustawienia.sasiedzi if (w := sasiedzi.stan(s.serwer)) is not None}
        wynik = modul_stanu.zbiorczy(ustawienia, lokalny, stany, time.time(), mozliwe, powod)
    json.dump(wynik, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0
