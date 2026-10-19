"""Polecenie `pliki`: operacja eksploratora plików zlecona przez serwer naprawczy (parametry JSON w pierwszym wierszu wejścia, wynik JSON na wyjściu)."""

import argparse
from functools import partial

from ..domeny.pliki import lancuch
from ..domeny.repozytorium_konfiguracji import operacje as repozytorium_konfiguracji
from ..ustawienia import Ustawienia
from ..wspolne import git_repozytorium
from .wejscie import parametry_z_wejscia

NAZWA = "pliki"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    pliki = podparsery.add_parser(NAZWA, help="operacja eksploratora plików (JSON z parametrami; wynik JSON na stdout)")
    pliki.add_argument("operacja", choices=(*lancuch.OPERACJE, *repozytorium_konfiguracji.OPERACJE))
    pliki.add_argument("parametry", choices=("-",), help="myślnik: parametry operacji (obiekt JSON) są pierwszym wierszem standardowego wejścia")


def wykonaj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Operacja eksploratora plików zlecona przez serwer naprawczy (opis w module eksplorator)."""
    autor = ustawienia.konfiguracja_git
    konfiguracja = repozytorium_konfiguracji.Konfiguracja(str(ustawienia.repozytorium_konfiguracji), git_repozytorium.Autor(autor.autor_nazwa, autor.autor_email), ustawienia.serwer)
    # Łańcuch operacji składa domena plików; repozytorium konfiguracji to inna domena, więc dokłada je na wierzch to polecenie.
    return lancuch.wykonaj(ustawienia, argumenty.operacja, parametry_z_wejscia(), [partial(repozytorium_konfiguracji.wykonawca, konfiguracja=konfiguracja)])
