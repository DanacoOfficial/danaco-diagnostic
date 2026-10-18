"""Alias zgodności: moduł przeniesiony do `domeny/pliki/kosz_wpisy.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.pliki import kosz_operacje as _operacje, kosz_wpisy as _modul

# Dawny moduł obejmował też operacje kosza (przywracanie, usuwanie, opróżnianie, `wykonaj`), dziś w `domeny/pliki/kosz_operacje.py`:
# do fali 3 dawna ścieżka udostępnia je jako atrybuty modułu wpisów (klienci przechodzą na `kosz_operacje`).
for _nazwa in _operacje.__all__:
    setattr(_modul, _nazwa, getattr(_operacje, _nazwa))
_sys.modules[__name__] = _modul
