"""Moment ostatniej udanej weryfikacji hasła Danaco Official w bieżącym wykonaniu akcji.

Akcje, które przekazują dowód weryfikacji dalej (podpisane żądanie przełącznika połączenia bezpośredniego), czytają go stąd. Wartość istnieje
tylko na czas jednego wywołania `Akcje.wykonaj` i tylko po tym, jak `sprawdz_haslo` przeszło bez wyjątku; sesja zalogowana bez ponownego hasła jej nie ustawia.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

VERIFIED_AT: ContextVar[int | None] = ContextVar("password_verified_at", default=None)


def current() -> int | None:
    """Czas (epoka, sekundy) weryfikacji hasła w tym wykonaniu albo `None`."""
    return VERIFIED_AT.get()


@contextmanager
def scope(verified_at: int | None) -> Iterator[None]:
    marker = VERIFIED_AT.set(verified_at)
    try:
        yield
    finally:
        VERIFIED_AT.reset(marker)
