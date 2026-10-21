"""Kontrakt weryfikacji skutku napraw: wynik `skutek` akcji, zapis wyniku w historii i weryfikator akcji.

Każda akcja, która może trafić do kolejki napraw, ma weryfikator `verify(kontekst, przebieg) → WynikWeryfikacji`. Stan „zweryfikowana”
powstaje wyłącznie po `passed=True`. Sama akcja zgłasza dodatkowo `skutek` (`ok`, `czesciowo`, `brak`) znany w chwili jej końca, żeby
w historii nie pojawiało się fałszywe „ok” przy naprawie, która nic nie naprawiła (audyt napraw, rozdz. 5.1 W1 i 5.3).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

SKUTEK_OK = "ok"
SKUTEK_CZESCIOWO = "czesciowo"
SKUTEK_BRAK = "brak"
SKUTKI = (SKUTEK_OK, SKUTEK_CZESCIOWO, SKUTEK_BRAK)
# Zapis w dzienniku akcji: `ok`, `czesciowo` albo `blad:<kod>`; brak skutku jest błędem naprawy, a nie odmową.
KOD_BRAKU_SKUTKU = "brak-skutku"
# Kody `BladAkcji`, które oznaczają naprawę wykonaną, ale nieudaną; pozostałe kody to odmowy (zła walidacja, zmiana celu, brak uprawnienia).
KODY_BLEDOW_WYKONANIA = frozenset({"blad-wykonania"})


def skutek_z_wyniku(wynik: dict[str, Any] | None) -> str | None:
    """Skutek zgłoszony przez akcję; wartość spoza słownika jest ignorowana (nieznany skutek nie może udawać sukcesu)."""
    skutek = wynik.get("skutek") if isinstance(wynik, dict) else None
    return skutek if skutek in SKUTKI else None


def wynik_zapisu(wynik: dict[str, Any] | None) -> str:
    """Wartość pola `wynik` wpisu `wykonanie`: `ok` (także gdy akcja nie zgłasza skutku), `czesciowo` albo `blad:brak-skutku`."""
    skutek = skutek_z_wyniku(wynik)
    if skutek == SKUTEK_CZESCIOWO:
        return "czesciowo"
    if skutek == SKUTEK_BRAK:
        return f"blad:{KOD_BRAKU_SKUTKU}"
    return "ok"


def wynik_odmowy(kod: str) -> str:
    """Zapis nieudanego wykonania: `blad:<kod>` dla błędu wykonania (W5), `odmowa:<kod>` dla odmowy."""
    return f"blad:{kod}" if kod in KODY_BLEDOW_WYKONANIA else f"odmowa:{kod}"


def skutek_z_liczb(wymagane: int, osiagniete: int) -> str:
    """`ok` gdy osiągnięto wszystko, `czesciowo` gdy coś, `brak` gdy nic (przy zerze wymaganych — `ok`)."""
    if wymagane <= 0 or osiagniete >= wymagane:
        return SKUTEK_OK
    return SKUTEK_CZESCIOWO if osiagniete > 0 else SKUTEK_BRAK


@dataclass(frozen=True)
class Kontrola:
    """Jedna kontrola skutku: nazwa, oczekiwana i zaobserwowana wartość, wynik."""

    nazwa: str
    oczekiwane: str
    zaobserwowane: str
    ok: bool

    def jako_slownik(self) -> dict[str, Any]:
        return {"nazwa": self.nazwa, "oczekiwane": self.oczekiwane, "zaobserwowane": self.zaobserwowane, "ok": self.ok}


@dataclass
class WynikWeryfikacji:
    """Wynik weryfikatora. `trwa=True` oznacza, że kontrole jeszcze nie osiągnęły stanu końcowego (np. czekanie do `deadline_s`)."""

    passed: bool
    checks: list[Kontrola] = field(default_factory=list)
    trwa: bool = False

    def jako_slownik(self) -> dict[str, Any]:
        return {"passed": self.passed, "trwa": self.trwa, "checks": [c.jako_slownik() for c in self.checks]}


@dataclass
class Przebieg:
    """Co wykonano: dane dla weryfikatora (akcja, cel, serwer, chwila startu i wynik akcji)."""

    akcja: str
    serwer: str
    cel: dict[str, Any]
    start_unix: float
    wynik: dict[str, Any] = field(default_factory=dict)
    kolejka: str | None = None


@dataclass(frozen=True)
class Okno:
    """Czas ustalenia i termin kontroli: weryfikacja zaczyna się po `settle_s`, a ostatecznie kończy po `deadline_s` od końca akcji."""

    settle_s: float = 60.0
    deadline_s: float = 180.0


Weryfikator = Callable[[Any, Przebieg], WynikWeryfikacji]
REJESTR_WERYFIKATOROW: dict[str, Weryfikator] = {}
OKNA_WERYFIKACJI: dict[str, Okno] = {}
