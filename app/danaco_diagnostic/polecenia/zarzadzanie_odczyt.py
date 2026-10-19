"""Polecenie `zarzadzanie-odczyt`: odczyt obszaru zarządzania serwerem zlecony przez serwer naprawczy (zlecenie JSON z polami `odczyt` i `parametry`)."""

import argparse
import json
import sys

from .. import odczyty_zarzadzania
from ..domeny.wlasciciel.uwierzytelnianie import BladAkcji
from ..domeny.zarzadzanie import zadania_szczegoly
from ..rdzen.kontekst import Kontekst
from ..ustawienia import Ustawienia
from .wejscie import parametry_z_wejscia

NAZWA = "zarzadzanie-odczyt"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    odczyt = podparsery.add_parser(NAZWA, help="odczyt obszaru zarządzania serwerem (JSON z polami odczyt i parametry)")
    odczyt.add_argument("parametry", choices=("-",), help="myślnik: zlecenie (obiekt JSON z polami odczyt i parametry) jest pierwszym wierszem standardowego wejścia")


def wykonaj(ustawienia: Ustawienia, _: argparse.Namespace) -> int:
    """Odczyt obszaru zarządzania zlecony przez serwer naprawczy: wynik JSON na stdout, odmowa jako JSON na stderr (kod 2)."""
    try:
        zlecenie = json.loads(parametry_z_wejscia())
        wynik = odczyty_zarzadzania.odczytaj(Kontekst(ustawienia), zlecenie["odczyt"], zlecenie.get("parametry"))
    except BladAkcji as blad:
        json.dump({"kod": blad.kod, "komunikat": blad.komunikat}, sys.stderr, ensure_ascii=False)
        return zadania_szczegoly.KOD_ODMOWY
    except (ValueError, KeyError, TypeError):
        json.dump({"kod": "zle-zadanie", "komunikat": "Parametry odczytu są niepoprawne."}, sys.stderr, ensure_ascii=False)
        return zadania_szczegoly.KOD_ODMOWY
    json.dump(wynik, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0
