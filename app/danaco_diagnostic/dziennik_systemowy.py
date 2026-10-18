"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/dziennik_systemowy.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import dziennik_systemowy as _modul

_sys.modules[__name__] = _modul
