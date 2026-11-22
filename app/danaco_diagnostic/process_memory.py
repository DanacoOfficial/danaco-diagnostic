# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pamięć procesu usługi: ograniczenie liczby aren malloc i oddawanie systemowi nieużywanych stron.

Serwery HTTP zakładają wątek na każde żądanie, a `glibc` daje każdemu wątkowi własną arenę (do ośmiu na rdzeń, na danaco-nexus do 256).
Wątki giną, areny zostają razem z pamięcią wolną w środku, bo tuż obok leży zajęty kawałek, więc zasób procesu rośnie mimo kilkudziesięciu
megabajtów obiektów Pythona (pomiar 11.10.2026: 300 MB zasobu przy 35 MB obiektów, kilkanaście aren po 20 MB; usługa dochodziła do limitu
768 MB i spowalniała cały serwer w pamięci zapasowej). Dwie areny i okresowe `malloc_trim` zatrzymują ten wzrost bez zmiany zachowania programu.
"""

import ctypes
import ctypes.util

M_ARENA_MAX = -8
LICZBA_AREN = 2

_libc: ctypes.CDLL | None = None
_wczytano = False


def _biblioteka() -> ctypes.CDLL | None:
    global _libc, _wczytano
    if not _wczytano:
        _wczytano = True
        try:
            _libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6")
        except OSError:
            _libc = None
    return _libc


def ogranicz_areny() -> bool:
    """Ustawia `M_ARENA_MAX`; wywołanie przed uruchomieniem wątków. Zwraca, czy `glibc` przyjęła ustawienie."""
    libc = _biblioteka()
    mallopt = getattr(libc, "mallopt", None)
    return bool(mallopt is not None and mallopt(M_ARENA_MAX, LICZBA_AREN) == 1)


def zwolnij_nieuzywana() -> bool:
    """Oddaje systemowi wolne strony ze wszystkich aren (`malloc_trim(0)`); zwraca, czy coś zostało oddane."""
    libc = _biblioteka()
    trim = getattr(libc, "malloc_trim", None)
    return bool(trim is not None and trim(0) == 1)
