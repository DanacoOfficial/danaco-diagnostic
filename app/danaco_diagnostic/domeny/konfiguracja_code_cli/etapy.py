"""Etapy wersji Code CLI (staging i produkcja) w danych magazynu Code CLI.

Dane `danaco-code-cli` (stan automatu aktualizacji, programy `bin/claude-<etap>`, pole `wersja` pliku miejsca) nazywają staging dawnym słowem
„przedsionek”. Plan zmiany nazw zastępuje je w tych danych nazwą `staging` (a `produkcja` nazwą `production`) razem ze zmianą w `danaco-code-cli`.
Do tego czasu panel czyta obie nazwy, a zapisuje tę, którą przyjmuje składanie miejsc (`NAZWA_ZAPISU`); to jedyne miejsce programu, w którym
występuje dawna nazwa staging. Tu też leżą nazwy pliku stanu automatu aktualizacji (docelowa i dotychczasowa) oraz wartości i etykiety pola `wersja`
pliku miejsca, z których korzystają rejestr miejsc, katalog opcji i teksty dla właściciela.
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
NAZWY_PROGRAMOW = tuple(f"claude-{n}" for nazwy in NAZWY_ETAPU.values() for n in nazwy)
# Plik stanu automatu aktualizacji w magazynie Code CLI: nazwa docelowa pierwsza, dotychczasowa druga (czytane obie, dopóki danaco-code-cli zapisuje dawną).
PLIKI_STANU_AUTOMATU = ("autoupdate-state.json", "stan-automatu.json")
PLIK_STANU_AUTOMATU = PLIKI_STANU_AUTOMATU[1]
# Pole `wersja` pliku miejsca: wartości przyjmowane przez składanie (produkcja pierwsza) i etykiety etapów w tekstach dla właściciela.
WARTOSCI_POLA_WERSJI = (NAZWA_ZAPISU[PRODUKCJA], NAZWA_ZAPISU[STAGING])
ETYKIETY_ETAPOW = {NAZWA_ZAPISU[STAGING]: STAGING, NAZWA_ZAPISU[PRODUKCJA]: PRODUKCJA}
WZOR_PROGRAMU_ETAPU = re.compile(r"claude-(?:" + "|".join(n for nazwy in NAZWY_ETAPU.values() for n in nazwy) + r")")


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
    """Dowiązania `bin/claude-<etap>` magazynu Code CLI pod nową i dawną nazwą etapu: pary (nazwa programu, ścieżka)."""
    return [(n, magazyn / "bin" / n) for n in NAZWY_PROGRAMOW if (magazyn / "bin" / n).is_symlink()]
