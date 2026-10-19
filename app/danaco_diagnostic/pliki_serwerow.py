"""Alias zgodności: moduł przeniesiony do `domeny/pliki/serwerow.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.pliki import serwerow as _modul

_sys.modules[__name__] = _modul
