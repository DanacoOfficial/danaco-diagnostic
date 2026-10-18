"""Alias zgodności: moduł przeniesiony do `domeny/pliki/eksplorator.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.pliki import eksplorator as _modul

_sys.modules[__name__] = _modul
