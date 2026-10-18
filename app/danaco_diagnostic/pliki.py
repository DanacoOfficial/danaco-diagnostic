"""Alias zgodności: moduł przeniesiony do `rdzen/pliki.py` (etap 1 migracji)."""
import sys as _sys

from .rdzen import pliki as _modul

_sys.modules[__name__] = _modul
