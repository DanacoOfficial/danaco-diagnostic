"""Polecenie `dostep-komputera`: ProxyCommand połączenia z komputerem właściciela — kontrola `pc-access.tsv` przed każdym połączeniem, potem trasa z modelu dostępów."""

import argparse
import os
import sys

from ..domeny.dostepy import akcje as dostepy_akcje
from ..domeny.wlasciciel.uwierzytelnianie import BladAkcji
from ..ustawienia import Ustawienia

NAZWA = "dostep-komputera"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    komputer = podparsery.add_parser(NAZWA, help="ProxyCommand połączenia z komputerem właściciela: sprawdza pc-access.tsv, potem uruchamia trasę z modelu dostępów")
    komputer.add_argument("host")
    komputer.add_argument("port")


def wykonaj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """ProxyCommand połączenia Danaco Official z komputerem: kontrola pc-access.tsv przed każdym połączeniem, potem trasa z modelu (stdin/stdout ssh)."""
    try:
        mozna, powod, polaczenie = dostepy_akcje.dostep_do_komputera(ustawienia)
    except BladAkcji as blad:
        mozna, powod, polaczenie = False, blad.komunikat, None
    if not mozna or polaczenie is None or not polaczenie.trasa:
        print(f"danaco-diagnostic: odmowa połączenia z komputerem: {powod or 'brak programu trasy w modelu dostępów'}", file=sys.stderr)
        return 1
    os.execv(polaczenie.trasa, [polaczenie.trasa, argumenty.host, argumenty.port])
    return 1
