"""Polecenie `zadania-szczegoly`: historia przebiegów i dziennik zadania zaplanowanego (parametry JSON z polem `zadanie`)."""

import argparse
import json
import sys

from ..domeny.wlasciciel.uwierzytelnianie import BladAkcji
from ..domeny.zarzadzanie import zadania_szczegoly
from ..rdzen.kontekst import Kontekst
from ..ustawienia import Ustawienia

NAZWA = "zadania-szczegoly"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    szczegoly = podparsery.add_parser(NAZWA, help="historia przebiegów i dziennik zadania zaplanowanego (JSON z polem zadanie)")
    szczegoly.add_argument("parametry", help="parametry jako obiekt JSON: {\"zadanie\": \"nazwa.timer\"}")


def wykonaj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Szczegóły zadania zlecone przez serwer naprawczy: wynik JSON na stdout, odmowa jako JSON na stderr (kod 2)."""
    try:
        zadanie = json.loads(argumenty.parametry)["zadanie"]
        if not isinstance(zadanie, str):
            raise TypeError("nazwa zadania musi być tekstem")
        wynik = zadania_szczegoly.szczegoly(Kontekst(ustawienia), zadanie)
    except BladAkcji as blad:
        json.dump({"kod": blad.kod, "komunikat": blad.komunikat}, sys.stderr, ensure_ascii=False)
        return zadania_szczegoly.KOD_ODMOWY
    except (ValueError, KeyError, TypeError):
        json.dump({"kod": "zle-zadanie", "komunikat": "Parametry zadania są niepoprawne."}, sys.stderr, ensure_ascii=False)
        return zadania_szczegoly.KOD_ODMOWY
    json.dump(wynik, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0
