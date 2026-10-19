"""Polecenie `wykonaj-podpisane`: polecenie podpisane przez serwer naprawczy (JSON na wejściu, droga SSH); wynik jako JSON na wyjściu."""

import argparse
import json
import sys

from ..akcje import Akcje
from ..domeny.serwery.sasiedzi import Sasiedzi
from ..domeny.wlasciciel.uwierzytelnianie import BladAkcji, Uwierzytelnianie
from ..rdzen.dziennik import dziennik
from ..ustawienia import Ustawienia

NAZWA = "wykonaj-podpisane"
WYMAGA_USTAWIEN = True
MAKS_POLECENIA_B = 32 * 1024


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    podparsery.add_parser(NAZWA, help="wykonuje polecenie podpisane przez serwer naprawczy (JSON na stdin)")


def wykonaj(ustawienia: Ustawienia, _: argparse.Namespace) -> int:
    """Polecenie od serwera naprawczego z podpisem na stdin (droga przez SSH); wynik jako JSON na stdout."""
    dziennik.otworz()
    dziennik.ustaw_katalog_akcji(ustawienia.katalog_logow)
    try:
        dane = json.loads(sys.stdin.read(MAKS_POLECENIA_B))
        uwierzytelnianie = Uwierzytelnianie(ustawienia)
        akcje = Akcje(ustawienia, uwierzytelnianie, Sasiedzi(ustawienia, uwierzytelnianie))
        wynik = akcje.wykonaj_podpisane(str(dane["tresc"]), str(dane["podpis"]), "ssh")
        kod = 0
    except BladAkcji as blad:
        wynik, kod = {"ok": False, "kod": blad.kod, "komunikat": blad.komunikat, **blad.dodatkowe}, 1
    except (ValueError, KeyError, TypeError):
        wynik, kod = {"ok": False, "kod": "zle-zadanie", "komunikat": "Polecenie na wejściu jest niepoprawne."}, 1
    json.dump(wynik, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return kod
