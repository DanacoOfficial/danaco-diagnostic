"""Polecenie `usluga`: uruchamia usługę (zbieranie stanu, API HTTP, generowanie strony) i czeka na sygnał końca."""

import argparse
from pathlib import Path

from ..ustawienia import Ustawienia
from ..usluga import Usluga

NAZWA = "usluga"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    podparsery.add_parser(NAZWA, help="uruchamia usługę (zbieranie stanu, API HTTP, generowanie strony)")


def wykonaj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    return Usluga(ustawienia, Path(argumenty.ustawienia)).uruchom()
