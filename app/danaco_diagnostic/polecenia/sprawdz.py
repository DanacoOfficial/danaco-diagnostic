"""Polecenie `sprawdz`: samokontrola instalacji; kod wyjścia 1, gdy którakolwiek kontrola dała błąd (uwagi go nie zmieniają)."""

import argparse

from ..ustawienia import Ustawienia
from .sprawdzenie import sprawdz_instalacje

NAZWA = "sprawdz"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    podparsery.add_parser(NAZWA, help="samokontrola instalacji")


def wykonaj(ustawienia: Ustawienia, _: argparse.Namespace) -> int:
    bledy = 0
    for poziom, tekst in sprawdz_instalacje(ustawienia):
        print(f"{poziom:<6} {tekst}")
        bledy += poziom == "BŁĄD"
    return 1 if bledy else 0
