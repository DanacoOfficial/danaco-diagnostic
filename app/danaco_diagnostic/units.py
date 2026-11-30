# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wspólne operacje na jednostkach systemd: poprawność nazwy, odczyt `systemctl show` i czekanie na zmianę stanu.

Używają ich usługi (`uslugi`, `zarzadzanie_uslugami`) i zadania zaplanowane (`zadania`, `akcje_zadan`), więc ten moduł
nie zna żadnego z nich.
"""

import math
import re
from collections.abc import Callable
from typing import Any

from .context import BladPolecenia, Kontekst

LIMIT_POLECENIA_S = 20.0
LICZBA_PROB_ODCZYTU = 2
MAKS_DLUGOSC_NAZWY = 120
# Pierwszy znak bez myślnika: nazwa trafia do systemctl jako argument, a „-Hhost.timer” byłoby opcją (połączenie z innym hostem).
ZNAKI_NAZWY = r"[A-Za-z0-9_\\][A-Za-z0-9@._:\\-]*"
POWTARZANE = ("TimersCalendar", "TimersMonotonic")


def nazwa_jednostki_poprawna(nazwa: Any, rodzaj: str) -> bool:
    """Nazwa jednostki danego rodzaju (`service`, `timer`), bezpieczna do podania systemctl jako argument."""
    return isinstance(nazwa, str) and len(nazwa) <= MAKS_DLUGOSC_NAZWY and re.fullmatch(rf"{ZNAKI_NAZWY}\.{re.escape(rodzaj)}", nazwa) is not None


def rozbierz_show(tekst: str) -> list[dict[str, str]]:
    """Bloki `systemctl show` rozdzielone pustym wierszem; wartości powtarzanych pól (kilka `OnCalendar`) łączone znakiem nowej linii."""
    bloki: list[dict[str, str]] = []
    biezacy: dict[str, str] = {}
    for wiersz in tekst.splitlines():
        if not wiersz.strip():
            if biezacy:
                bloki.append(biezacy)
                biezacy = {}
            continue
        nazwa, _, wartosc = wiersz.partition("=")
        biezacy[nazwa] = f"{biezacy[nazwa]}\n{wartosc}" if nazwa in POWTARZANE and nazwa in biezacy else wartosc
    if biezacy:
        bloki.append(biezacy)
    return bloki


def odczytaj_bloki(k: Kontekst, nazwy: list[str], wlasciwosci: tuple[str, ...]) -> list[dict[str, str]]:
    """Właściwości jednostek jednym wywołaniem `systemctl show`, po bloku na jednostkę, w kolejności odpowiedzi systemu."""
    if not nazwy:
        return []
    polecenie = ["systemctl", "show", "--timestamp=unix", "--no-pager", "-p", ",".join(wlasciwosci), *nazwy]
    # Kod wyjścia różny od zera bez przyczyny w jednostkach to chwilowy brak magistrali systemd (przeładowanie konfiguracji, restart systemd):
    # jedno ponowienie oszczędza sekcjom usług i zadań pustej próbki oraz wpisu błędu w dzienniku.
    for _ in range(LICZBA_PROB_ODCZYTU):
        kod, tekst = k.uruchom(polecenie, LIMIT_POLECENIA_S)
        if kod == 0:
            return rozbierz_show(tekst)
    raise BladPolecenia("Polecenie systemctl show zakończyło się błędem.")


def odczytaj_wlasciwosci(k: Kontekst, nazwy: list[str], wlasciwosci: tuple[str, ...]) -> dict[str, dict[str, str]]:
    """Jak `odczytaj_bloki`, ale po nazwie głównej (`Id`); inna nazwa tej samej jednostki (alias) nie trafia pod swoim kluczem."""
    return {blok["Id"]: blok for blok in odczytaj_bloki(k, nazwy, wlasciwosci) if "Id" in blok}


def odczytaj_jedna(k: Kontekst, nazwa: str, wlasciwosci: tuple[str, ...]) -> dict[str, str]:
    bloki = odczytaj_bloki(k, [nazwa], wlasciwosci)
    return bloki[0] if bloki else {}


def poczekaj_na_stan(
    k: Kontekst, nazwa: str, wlasciwosci: tuple[str, ...], gotowy: Callable[[dict[str, str]], bool],
    limit_s: float, odstep_s: float, spij: Callable[[float], Any],
) -> dict[str, str]:
    """Odpytuje jednostkę co `odstep_s`, aż `gotowy(właściwości)` da True albo minie `limit_s`; zwraca ostatnio odczytane właściwości."""
    w: dict[str, str] = {}
    for _ in range(max(1, math.ceil(limit_s / odstep_s))):
        spij(odstep_s)
        w = odczytaj_jedna(k, nazwa, wlasciwosci)
        if gotowy(w):
            return w
    return w
