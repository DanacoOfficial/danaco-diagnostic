"""Polecenie `poczta`: operacja zarządzania pocztą zlecona przez serwer naprawczy; działa tylko na serwerze z programem Stalwart."""

import argparse
import json
import sys

from ..domeny.poczta import zarzadzanie as zarzadzanie_poczta
from ..domeny.poczta.stalwart import KlientStalwart
from ..ustawienia import Ustawienia
from .wejscie import parametry_z_wejscia

NAZWA = "poczta"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    poczta = podparsery.add_parser(NAZWA, help="operacja zarządzania pocztą na serwerze pocztowym (JSON z parametrami; wynik JSON na stdout)")
    poczta.add_argument("operacja", choices=(*zarzadzanie_poczta.OPERACJE, "zalacznik"))
    poczta.add_argument("parametry", choices=("-",), help="myślnik: parametry operacji (obiekt JSON) są pierwszym wierszem standardowego wejścia")


def wykonaj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Operacja zarządzania pocztą zlecona przez serwer naprawczy; działa tylko na serwerze z programem Stalwart."""
    poczta = ustawienia.zarzadzanie_poczta
    if poczta is None or poczta.serwer != ustawienia.serwer:
        json.dump({"kod": "poczta-nieskonfigurowana", "komunikat": f"Serwer {ustawienia.serwer} nie obsługuje serwera pocztowego."}, sys.stderr, ensure_ascii=False)
        return zarzadzanie_poczta.KOD_ODMOWY
    return zarzadzanie_poczta.main(argumenty.operacja, parametry_z_wejscia(), KlientStalwart(poczta.adres_api, poczta.uzytkownik, poczta.plik_hasla))
