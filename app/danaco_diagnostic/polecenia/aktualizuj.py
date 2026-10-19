"""Polecenie `aktualizuj`: zadanie instalacji aktualizacji systemu; uruchamia je usługa jako osobną jednostkę systemd (`systemd-run`), nie człowiek."""

import argparse

from ..domeny.aktualizacje import zadanie as zadanie_aktualizacji
from ..rdzen.dziennik import dziennik
from ..ustawienia import Ustawienia

NAZWA = "aktualizuj"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    aktualizuj = podparsery.add_parser(NAZWA, help="zadanie aktualizacji systemu uruchamiane przez usługę (sprawdzenie listy albo instalacja)")
    aktualizuj.add_argument("rodzaj", choices=zadanie_aktualizacji.RODZAJE_ZADAN)


def wykonaj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Zadanie instalacji aktualizacji; uruchamia je usługa jako osobną jednostkę systemd (`systemd-run`), nie człowiek."""
    dziennik.otworz()
    return zadanie_aktualizacji.wykonaj_zadanie(ustawienia, argumenty.rodzaj)
