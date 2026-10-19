"""Polecenie `strona`: jednorazowo generuje `index.html` (w katalogu wyjścia albo w pliku z `--do`)."""

import argparse
import time
from pathlib import Path

from ..domeny.wlasciciel.uwierzytelnianie import Uwierzytelnianie
from ..interfejs.strona import Strona
from ..rdzen.pliki import zapisz_atomowo
from ..ustawienia import Ustawienia
from ..zbieracze import stan as modul_stanu
from . import stan as polecenie_stan

NAZWA = "strona"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    strona = podparsery.add_parser(NAZWA, help="jednorazowo generuje index.html")
    strona.add_argument("--do", help="zapisz stronę w podanym pliku zamiast w katalogu wyjścia")


def wykonaj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    lokalny = polecenie_stan.stan_lokalny(ustawienia)
    uwierzytelnianie = Uwierzytelnianie(ustawienia)
    mozliwe, powod, _ = uwierzytelnianie.dostepnosc()
    zbiorczy = modul_stanu.zbiorczy(ustawienia, lokalny, {}, time.time(), mozliwe, powod)
    strona = Strona(ustawienia)
    if argumenty.do:
        zapisz_atomowo(Path(argumenty.do), strona.renderuj(zbiorczy), 0o644)
        print(argumenty.do)
    else:
        print(strona.zapisz(zbiorczy))
    return 0
