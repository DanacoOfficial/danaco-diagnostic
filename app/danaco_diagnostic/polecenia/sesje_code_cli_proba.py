"""Polecenie `code-cli-sessions-dry-run`: tryb próbny usuwania sesji Code CLI — co trafiłoby do kosza, co jest chronione; nic nie zmienia."""

import argparse
import json
import sys

from ..domeny.zarzadzanie import sesje_code_cli
from ..rdzen.kontekst import Kontekst
from ..ustawienia import Ustawienia

NAZWA = "code-cli-sessions-dry-run"
WYMAGA_USTAWIEN = True


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    proba = podparsery.add_parser(NAZWA, help="tryb próbny usuwania sesji Code CLI: co trafiłoby do kosza, co jest chronione; nic nie zmienia")
    proba.add_argument("--json", action="store_true", help="pełny wynik jako JSON")
    proba.add_argument("--all", action="store_true", help="wypisz także sesje z samym transkryptem")


def wykonaj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Tryb próbny usuwania sesji Code CLI (jako root): wykaz tego, co akcja `usun-sesje-claude` pozwoliłaby przenieść do kosza; nic nie zmienia."""
    wynik = sesje_code_cli.proba_usuniecia(Kontekst(ustawienia))
    if argumenty.json:
        json.dump(wynik, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return 0
    print(f"Serwer {wynik['serwer']}, {wynik['zebrano']}: tryb próbny usuwania sesji Code CLI (nic nie zostało usunięte).")
    print(f"Dawny katalog sesji z ustawień: {wynik['katalog_sesji_ustawien']}")
    print(f"Katalogi chronione (domy kont i katalogi asystentów): {len(wynik['chronione'])}")
    for wpis in wynik["chronione"]:
        print(f"  {wpis['sciezka']}  [{wpis['konto']}]")
    sciezki = [s for w in wynik["do_usuniecia"] for s in w["sciezki"]]
    katalogi = [w for w in wynik["do_usuniecia"] if w["katalog_sesji"]]
    print(f"Do usunięcia byłoby: {len(wynik['do_usuniecia'])} sesji, {len(sciezki)} ścieżek (sesji z katalogiem sesji: {len(katalogi)}).")
    for wpis in wynik["do_usuniecia"] if argumenty.all else katalogi:
        print(f"  {wpis['klucz']}  [{wpis['konto']}]")
        for sciezka in wpis["sciezki"]:
            print(f"      {sciezka}")
    if not argumenty.all:
        print("  (sesje z samym transkryptem pominięte w wykazie; pełny wykaz: --all)")
    print(f"Zablokowane teraz: {len(wynik['zablokowane'])}")
    for wpis in wynik["zablokowane"]:
        print(f"  {wpis['klucz']}  [{wpis['konto']}]: {wpis['powod']}")
    print(f"Odrzucone jako niebędące sesją: {len(wynik['odrzucone'])}")
    for wpis in wynik["odrzucone"]:
        print(f"  {wpis['sciezka']}: {wpis['powod']}")
    return 0
