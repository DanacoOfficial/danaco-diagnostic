"""Alias zgodności: moduł przeniesiony do `rdzen/opis_akcji.py` (etap 1 migracji)."""
import sys as _sys

from .rdzen import opis_akcji as _modul

_sys.modules[__name__] = _modul
