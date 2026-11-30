# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Historia zmian jednej ścieżki z dziennika akcji: wpisy `pliki-*` i `kosz-*` zapisane przez stronę dla danego serwera.

Dziennik akcji prowadzi ta usługa, więc historia obejmuje zmiany zrobione przez stronę (także na innych serwerach), a nie zmiany
zrobione w terminalu. Wpis dotyczy ścieżki, gdy jest jej celem, źródłem albo wynikiem (nowa nazwa, miejsce po przeniesieniu,
kopia). Wpis „start” zmiany uprawnień jest pomijany, gdy ma już wynik; bez wyniku oznacza zmianę przerwaną albo trwającą.
"""

import os
from typing import Any

from .explorer import BladPliku, sciezka as normalizuj

PREFIKSY_AKCJI = ("pliki-", "kosz-")
POMIJANE_AKCJE = frozenset({"pliki-pobierz"})
MAKS_PRZEGLADANYCH_WPISOW = 50_000
MAKS_WPISOW_HISTORII = 100
POLA_SZCZEGOLOW = ("bylo", "jest", "zmieniono", "rekurencja", "trwale", "bledow", "dziennik_cofania", "konflikt",
                   "suma_przed", "suma", "rozmiar", "kopia", "chroniony", "weryfikacja", "nowy")


def _normalna(tekst: Any) -> str | None:
    if not isinstance(tekst, str) or not tekst.startswith("/"):
        return None
    try:
        return normalizuj(tekst)
    except BladPliku:
        return None


def sciezki_wpisu(cel: dict[str, Any]) -> set[str]:
    """Wszystkie ścieżki, których dotyczy wpis dziennika."""
    kandydaci = [cel.get(pole) for pole in ("sciezka", "do", "zrodlo")]
    if isinstance(cel.get("katalog"), str) and isinstance(cel.get("nazwa"), str):
        kandydaci.append(os.path.join(cel["katalog"], cel["nazwa"]))
    if isinstance(cel.get("sciezka"), str) and isinstance(cel.get("nowa"), str) and "/" not in cel["nowa"]:
        kandydaci.append(os.path.join(os.path.dirname(cel["sciezka"]), cel["nowa"]))
    normalne = (_normalna(kandydat) for kandydat in kandydaci)
    return {sciezka for sciezka in normalne if sciezka is not None}


def _szczegoly(akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    szczegoly = {pole: cel[pole] for pole in POLA_SZCZEGOLOW if pole in cel}
    if isinstance(cel.get("sciezka"), str):
        szczegoly["z"] = cel["sciezka"]
    if isinstance(cel.get("do"), str):
        szczegoly["do"] = cel["do"]
    elif isinstance(cel.get("nowa"), str) and akcja == "pliki-nazwa" and isinstance(cel.get("sciezka"), str):
        szczegoly["do"] = os.path.join(os.path.dirname(cel["sciezka"]), cel["nowa"])
    if akcja.startswith("kosz-") and isinstance(cel.get("zrodlo"), str):
        szczegoly["z"] = cel["zrodlo"]
    return szczegoly


def wpisy_dla_sciezki(akcje: list[dict[str, Any]], serwer: str, sciezka: str, limit: int = MAKS_WPISOW_HISTORII) -> list[dict[str, Any]]:
    """Najnowsze wpisy dotyczące ścieżki; `akcje` od najnowszej."""
    szukana = _normalna(sciezka)
    if szukana is None:
        return []
    dotyczace = []
    zakonczone: set[str] = set()
    for wpis in akcje:
        akcja = wpis.get("akcja")
        cel = wpis.get("cel")
        if wpis.get("serwer") != serwer or not isinstance(akcja, str) or not akcja.startswith(PREFIKSY_AKCJI) or akcja in POMIJANE_AKCJE:
            continue
        if not isinstance(cel, dict):
            continue
        # Paczka kosza (`kosz_wpisy.wpis_dziennika_paczki`) ma jeden wpis na wiele elementów: liczy się każdy element tej ścieżki
        # (ta sama ścieżka może trafić do kosza kilka razy, a paczka usuwa albo przywraca kilka jej wpisów naraz).
        z_elementu = isinstance(cel.get("elementy"), list)
        if z_elementu:
            cele = [e for e in cel["elementy"] if isinstance(e, dict) and szukana in sciezki_wpisu(e)]
        else:
            cele = [cel] if szukana in sciezki_wpisu(cel) else []
        for cel in cele:
            identyfikator = cel.get("id")
            if wpis.get("zdarzenie") == "start" and isinstance(identyfikator, str) and identyfikator in zakonczone:
                continue
            if wpis.get("zdarzenie") == "wykonanie" and isinstance(identyfikator, str):
                zakonczone.add(identyfikator)
            dotyczace.append({
                "czas": wpis.get("czas"), "akcja": akcja, "wynik": cel.get("wynik") if z_elementu else wpis.get("wynik"), "zdarzenie": wpis.get("zdarzenie"),
                "komunikat": cel.get("komunikat") if z_elementu else wpis.get("komunikat"), "szczegoly": _szczegoly(akcja, cel),
            })
            if len(dotyczace) >= limit:
                return dotyczace
    return dotyczace
