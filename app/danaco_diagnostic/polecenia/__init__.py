"""Polecenia programu `danaco-diagnostic` (warstwa 7; 15 podpoleceń, lista i argumenty zamrożone w `testy/kontraktowe/kontrakt/podpolecenia.json`):
`usluga` (usługa: zbieranie stanu, API HTTP, strona), `stan` i `strona` (jednorazowy odczyt stanu i wygenerowanie strony), `sprawdz`
(samokontrola instalacji), `wykonaj-podpisane` (polecenie podpisane przez serwer naprawczy, droga SSH), `code-cli-sessions-dry-run` (tryb próbny
usuwania sesji Code CLI), `koszty` (agregacja kosztów z timera), `pliki`, `poczta`, `zadania-szczegoly`, `zarzadzanie-odczyt` i `odwiedziny` (operacje
zlecane temu serwerowi przez serwer naprawczy: na nim samym przez `systemd-run`, na sąsiadach przez SSH i `sudo -n`), `aktualizuj` (zadanie instalacji
aktualizacji uruchamiane przez usługę), `dostep-komputera` (ProxyCommand połączenia z komputerem właściciela) i `asystent` (proces asystenta uruchamiany przez
usługę, bez ustawień usługi).

Każde podpolecenie ma własny moduł z nazwą (`NAZWA`), znacznikiem `WYMAGA_USTAWIEN`, funkcją `zarejestruj(podparsery)`, która dopisuje je do parsera, i funkcją
`wykonaj(ustawienia, argumenty)`, która zwraca kod wyjścia. Wszystkie moduły poleceń są importowane na górze: koszt startu ponosi i tak `usluga`, a jednorazowe
polecenia dostają dzięki temu błąd importu od razu, nie dopiero w wybranej gałęzi."""

import argparse
import json
import sys
from types import ModuleType

from .. import NAZWA_USLUGI, WERSJA_KONTRAKTU, wersja_programu
from ..rdzen.dziennik import dziennik
from ..ustawienia import SCIEZKA_USTAWIEN, BladUstawien, Ustawienia, wczytaj
from . import (
    aktualizuj,
    asystent,
    dostep_komputera,
    koszty,
    odwiedziny,
    pliki,
    poczta,
    sesje_code_cli_proba,
    sprawdz,
    stan,
    strona,
    usluga,
    wykonaj_podpisane,
    zadania_szczegoly,
    zarzadzanie_odczyt,
)

KOD_BLEDU_USTAWIEN = 78

# Kolejność jest kolejnością w pomocy i w komunikacie o braku podpolecenia, więc razem z nazwami i argumentami należy do kontraktu.
MODULY: tuple[ModuleType, ...] = (
    usluga, stan, strona, wykonaj_podpisane, sprawdz, sesje_code_cli_proba, koszty, pliki, poczta, zadania_szczegoly, zarzadzanie_odczyt, aktualizuj, odwiedziny,
    dostep_komputera, asystent,
)
POLECENIA: dict[str, ModuleType] = {modul.NAZWA: modul for modul in MODULY}


def _wczytaj_ustawienia(sciezka: str) -> Ustawienia:
    try:
        return wczytaj(sciezka)
    except BladUstawien as blad:
        dziennik.otworz()
        dziennik.blad(f"zrodlo=ustawienia opis={json.dumps(str(blad), ensure_ascii=False)}")
        print(str(blad), file=sys.stderr)
        raise SystemExit(KOD_BLEDU_USTAWIEN) from blad


def zbuduj_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="danaco-diagnostic",
        description=f"danaco-diagnostic: diagnostyka serwera (usługa {NAZWA_USLUGI}, wersja programu {wersja_programu()}, kontrakt {WERSJA_KONTRAKTU}).",
    )
    parser.add_argument("--ustawienia", default=str(SCIEZKA_USTAWIEN), help="plik ustawień (domyślnie %(default)s)")
    podparsery = parser.add_subparsers(dest="polecenie", required=True)
    for modul in MODULY:
        modul.zarejestruj(podparsery)
    return parser


def main(argv: list[str] | None = None) -> int:
    argumenty = zbuduj_parser().parse_args(argv)
    modul = POLECENIA[argumenty.polecenie]
    # Polecenie, które nie potrzebuje ustawień usługi (proces asystenta), nie wczytuje ich ani nie kończy się kodem 78 przy ich błędzie.
    ustawienia = _wczytaj_ustawienia(argumenty.ustawienia) if modul.WYMAGA_USTAWIEN else None
    return modul.wykonaj(ustawienia, argumenty)
