# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Etapy wersji Code CLI (staging i produkcja) w danych magazynu Code CLI.

Dane `danaco-code-cli` (stan automatu aktualizacji, pole `wersja` pliku miejsca) nazywają staging dawnym słowem
„przedsionek”. Plan zmiany nazw zastępuje je w tych danych nazwą `staging` (a `produkcja` nazwą `production`) razem ze zmianą w `danaco-code-cli`.
Do tego czasu panel czyta obie nazwy, a zapisuje tę, którą przyjmuje składanie miejsc (`NAZWA_ZAPISU`); to jedyne miejsce programu, w którym
występuje dawna nazwa staging.
"""

import re
from pathlib import Path
from typing import Any

STAGING = "staging"
PRODUKCJA = "produkcja"
# Nazwy etapu w danych Code CLI: nowa pierwsza, dawna druga.
NAZWY_ETAPU = {STAGING: ("staging", "przedsionek"), PRODUKCJA: ("production", "produkcja")}
# Nazwa, którą składanie miejsc przyjmuje dziś w polu `wersja` miejsca.
NAZWA_ZAPISU = {STAGING: "przedsionek", PRODUKCJA: "produkcja"}
# Dowiązania etapów w `bin/` magazynu: `danaco-official-engine-<staging|production>` (dawne `claude-<etap>` usunięte w etapie g2z).
PRZEDROSTEK_PROGRAMU = "danaco-official-engine-"
NAZWY_PROGRAMOW = tuple(f"{PRZEDROSTEK_PROGRAMU}{nazwy[0]}" for nazwy in NAZWY_ETAPU.values())
WZOR_PROGRAMU_ETAPU = re.compile(re.escape(PRZEDROSTEK_PROGRAMU) + r"(?:" + "|".join(nazwy[0] for nazwy in NAZWY_ETAPU.values()) + r")")


def kanoniczny(nazwa: Any) -> str | None:
    """Etap (`staging` albo `produkcja`) nazwany w danych Code CLI dowolną ze znanych nazw; `None` dla nazwy nieznanej."""
    return next((etap for etap, nazwy in NAZWY_ETAPU.items() if nazwa in nazwy), None)


def odczyt(dane: dict[str, Any] | None, etap: str) -> Any:
    """Wartość etapu w obiekcie danych Code CLI pod nową albo dawną nazwą etapu (nowa ma pierwszeństwo); `None`, gdy nie ma żadnej."""
    for nazwa in NAZWY_ETAPU.get(etap, ()):
        if isinstance(dane, dict) and dane.get(nazwa) is not None:
            return dane[nazwa]
    return None


def dowiazania_programow(magazyn: Path) -> list[tuple[str, Path]]:
    """Dowiązania `bin/danaco-official-engine-<etap>` magazynu Code CLI: pary (nazwa programu, ścieżka)."""
    return [(n, magazyn / "bin" / n) for n in NAZWY_PROGRAMOW if (magazyn / "bin" / n).is_symlink()]
