# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wspólne porcje list: parametry `limit`, `offset` i `before` dla list Kosza, Dzienników i Historii logowań.

Bez `limit` i `offset` lista działa jak dotąd (`read_window` zwraca None). Gdy podano któryś z nich, odpowiedź obejmuje okno
`[offset, offset + limit)` listy ułożonej od najnowszych. `before` to chwila odniesienia (zapis 2026-10-07T12:30:00Z): wpisy
nowsze od niej nie wchodzą do listy, więc nowe zdarzenia nie przesuwają kolejnych porcji. Moduł nie zależy od reszty usługi,
żeby mogły z niego korzystać także polecenia uruchamiane na pozostałych serwerach.
"""

from typing import Any

from .context import unix_z_iso

PARAMETERS = ("limit", "offset", "before")


class PagingError(ValueError):
    """Niepoprawny parametr porcji; treść jest komunikatem po polsku dla użytkownika."""


def _integer(value: Any, name: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise PagingError(f"Pole {name} musi być liczbą całkowitą od {minimum} do {maximum}.")
    return value


def read_window(params: dict[str, Any] | None, *, max_limit: int, max_end: int, default_limit: int) -> tuple[int, int] | None:
    """Para `(limit, offset)` albo None, gdy żądanie nie prosi o porcję. Sam `offset` daje porcję o domyślnym rozmiarze, sam `limit` — porcję od początku.
    Koniec okna (`offset + limit`) nie może przekroczyć `max_end`, bo dalej lista nie sięga."""
    p = params or {}
    if p.get("limit") is None and p.get("offset") is None:
        return None
    limit = default_limit if p.get("limit") is None else _integer(p["limit"], "limit", 1, max_limit)
    offset = 0 if p.get("offset") is None else _integer(p["offset"], "offset", 0, max_end)
    if offset + limit > max_end:
        raise PagingError(f"Suma pól offset i limit nie może przekraczać {max_end}; zawęź filtry, żeby dojść do starszych wpisów.")
    return limit, offset


def read_before(value: Any) -> float | None:
    """Chwila odniesienia `before` jako sekundy od 1970 albo None, gdy jej nie podano."""
    if value in (None, ""):
        return None
    moment = unix_z_iso(value) if isinstance(value, str) else None
    if moment is None:
        raise PagingError("Pole before musi być datą w zapisie 2026-10-07T12:30:00Z.")
    return moment
