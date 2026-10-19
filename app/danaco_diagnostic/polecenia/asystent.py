"""Polecenie `asystent`: proces asystenta AI (Claude Code na koncie właściciela), który uruchamia usługa przez `systemd-run`; nie wczytuje ustawień usługi."""

import argparse

from ..domeny.asystent import proces as asystent_proces
from ..ustawienia import Ustawienia

NAZWA = "asystent"
# Proces asystenta nie wczytuje ustawień usługi i nie ma wglądu w katalog z kluczami dostępu.
WYMAGA_USTAWIEN = False


def zarejestruj(podparsery: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    asystent = podparsery.add_parser(NAZWA, help="proces asystenta AI (Claude Code na koncie właściciela); uruchamia go usługa przez systemd-run")
    asystent.add_argument("parametry", choices=("-",), help="myślnik: parametry są pierwszym wierszem standardowego wejścia, token drugim")


def wykonaj(_ustawienia: Ustawienia | None, _: argparse.Namespace) -> int:
    return asystent_proces.main()
