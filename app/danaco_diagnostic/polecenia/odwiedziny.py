"""Polecenie `odwiedziny`: zestawienie z bazy odwiedzin tego serwera na prośbę serwera naprawczego (droga SSH); wynik JSON na wyjściu."""

import argparse
import json
import sys
import time

from ..domeny.odwiedziny import usluga as modul_odwiedzin
from ..domeny.wlasciciel import adresy_wlasciciela as modul_adresow
from ..domeny.wlasciciel.uwierzytelnianie import BladAkcji
from ..ustawienia import Ustawienia
from .wejscie import parametry_z_wejscia

NAZWA = "odwiedziny"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    odwiedziny = podparsery.add_parser(NAZWA, help="zestawienie z bazy odwiedzin tego serwera (JSON z parametrami; wynik JSON na stdout)")
    odwiedziny.add_argument("zestawienie", choices=("witryny", "przeglad", "wizyty", "wizyta", "teraz"))
    odwiedziny.add_argument("parametry", choices=("-",), help="myślnik: parametry zestawienia (obiekt JSON) są pierwszym wierszem standardowego wejścia")


def wykonaj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Zestawienie z bazy odwiedzin tego serwera na prośbę serwera naprawczego (droga SSH); wynik JSON na stdout."""
    try:
        parametry = json.loads(parametry_z_wejscia())
        if not isinstance(parametry, dict):
            raise ValueError("parametry muszą być obiektem JSON")
        nadeslane = parametry.pop("adresy_wlasciciela", None)
        if nadeslane is not None and ustawienia.odwiedziny.wlaczone and ustawienia.odwiedziny.pomijaj_adresy_logowania:
            modul_adresow.scal(ustawienia.katalog_odwiedzin, nadeslane)
        wynik = modul_odwiedzin.wykonaj_na_bazie(ustawienia, argumenty.zestawienie, parametry, time.time())
        kod = 0
    except BladAkcji as blad:
        wynik, kod = {"ok": False, "kod": blad.kod, "komunikat": blad.komunikat}, 1
    except ValueError:
        wynik, kod = {"ok": False, "kod": "zle-zadanie", "komunikat": "Parametry zestawienia są niepoprawne."}, 1
    json.dump(wynik, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return kod
