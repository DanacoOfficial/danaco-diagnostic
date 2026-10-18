"""Alias zgodności: moduł przeniesiony do `domeny/koszty/limity.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.koszty import limity as _modul

_sys.modules[__name__] = _modul
