"""Wspólne dla wszystkich akcji: dane zlecenia widoczne dla modułów akcji na czas wywołania, skracanie wartości do dziennika i zamiana opisu akcji
na odpowiedź dla strony.

Walidatory celu poszczególnych akcji leżą w modułach domen (`waliduj_cel`); tu jest tylko ten dla akcji wewnętrznej, która nie ma modułu.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from ..rdzen.opis_akcji import OpisAkcji
from ..uwierzytelnianie import BladAkcji

ZRODLO_ZADANIA: ContextVar[str | None] = ContextVar("zrodlo_zadania", default=None)
SEKRET_ZADANIA: ContextVar[str | None] = ContextVar("sekret_zadania", default=None)
ETYKIETY_RYZYKA = {"niskie": "Niskie ryzyko", "srednie": "Średnie ryzyko", "wysokie": "Wysokie ryzyko"}
MAKS_DLUGOSC_WARTOSCI_W_DZIENNIKU = 200


def zle_zadanie(opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", opis)


def do_dziennika(wartosc: Any) -> Any:
    """Wartość z żądania, które nie przeszło walidacji, do wpisu w dzienniku; zbyt długa zostaje skrócona do tekstu."""
    tekst = wartosc if isinstance(wartosc, str) else json.dumps(wartosc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return wartosc if len(tekst) <= MAKS_DLUGOSC_WARTOSCI_W_DZIENNIKU else tekst[:MAKS_DLUGOSC_WARTOSCI_W_DZIENNIKU]


def cel_pusty(cel: Any) -> dict[str, Any]:
    if cel not in ({}, None):
        raise zle_zadanie("Ta akcja nie przyjmuje żadnych parametrów.")
    return {}


@contextmanager
def dane_zadania(zrodlo: str | None, sekret: str | None = None) -> Iterator[None]:
    """Adres zlecenia i sekret akcji (np. nowe hasło) dostępne dla modułów akcji tylko na czas jednego wywołania."""
    znacznik_zrodla, znacznik_sekretu = ZRODLO_ZADANIA.set(zrodlo), SEKRET_ZADANIA.set(sekret)
    try:
        yield
    finally:
        SEKRET_ZADANIA.reset(znacznik_sekretu)
        ZRODLO_ZADANIA.reset(znacznik_zrodla)


def opis_odpowiedzi(opis: OpisAkcji) -> dict[str, Any]:
    """Opis akcji z modułu domeny w kształcie odpowiedzi `POST /api/akcje/przygotuj` (okno potwierdzenia na stronie); to jedyne miejsce, które go składa."""
    return {
        "opis": opis.opis,
        "skutek": " ".join(opis.ostrzezenia),
        "ostrzezenia": opis.ostrzezenia,
        "ryzyko": opis.ryzyko,
        "ryzyko_opis": f"{ETYKIETY_RYZYKA[opis.ryzyko]} — {opis.ryzyko_powod}",
        "odwracalne": opis.odwracalne,
        "cofniecie": opis.cofniecie,
        "szczegoly": [{"etykieta": etykieta, "wartosc": wartosc} for etykieta, wartosc in opis.szczegoly],
        "krytyczne": opis.krytyczne,
        "wymaga_hasla": opis.wymaga_hasla,
    }


def opis_z_pol(
    opis: str, ostrzezenia: list[str], ryzyko: str, ryzyko_powod: str, odwracalne: str, cofniecie: str,
    szczegoly: list[tuple[str, str]], krytyczne: str | None = None, wymaga_hasla: bool = False,
) -> dict[str, Any]:
    """`opis_odpowiedzi` dla opisu podanego polami po kolei (`opis_z_pol(*opis_akcji)`); tak wołają go jeszcze pomoce testów."""
    return opis_odpowiedzi(OpisAkcji(opis, ostrzezenia, ryzyko, ryzyko_powod, odwracalne, cofniecie, szczegoly, krytyczne, wymaga_hasla))
