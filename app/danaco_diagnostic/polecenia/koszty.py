"""Polecenie `koszty`: agregacja kosztów sesji i agentów w osobnym procesie (uruchamia ją timer co 5 minut)."""

import argparse
import json
import sys

from ..domeny.koszty import koszty as modul_kosztow
from ..domeny.koszty import limity
from ..domeny.wlasciciel.uwierzytelnianie import BladAkcji
from ..ustawienia import Ustawienia

NAZWA = "koszty"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    podparsery.add_parser(NAZWA, help="agregacja kosztów sesji i agentów (transkrypty, limity, alarmy); uruchamia ją timer co 5 minut")


def wykonaj(ustawienia: Ustawienia, _: argparse.Namespace) -> int:
    """Agregacja kosztów w osobnym procesie (timer co 5 minut): transkrypty → `data/costs/`, alarmy → `data/kontrole/koszty.json`; wynik JSON z podsumowaniem."""
    try:
        wartosci = limity.odczytaj_limity(ustawienia)["wartosci"]
    except BladAkcji:
        wartosci = {}
    cennik = modul_kosztow.wczytaj_cennik(ustawienia.danaco_config.korzen)
    wynik = modul_kosztow.agreguj(ustawienia.katalog_danych, cennik, wartosci_limitow=wartosci)
    json.dump({"zaktualizowano": wynik["zaktualizowano"], "razem_usd": wynik["razem_usd"], "sesji": len(wynik["sesje"]), "cennik": wynik["cennik"]["zrodlo"]}, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0
