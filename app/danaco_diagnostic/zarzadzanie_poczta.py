"""Alias zgodności: moduł przeniesiony do `domeny/poczta/zarzadzanie.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.poczta import zarzadzanie as _modul

_sys.modules[__name__] = _modul
