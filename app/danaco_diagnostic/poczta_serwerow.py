"""Alias zgodności: moduł przeniesiony do `domeny/poczta/serwerow.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.poczta import serwerow as _modul

_sys.modules[__name__] = _modul
