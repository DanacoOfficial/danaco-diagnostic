"""Alias zgodności: moduł przeniesiony do `rdzen/oczyszczanie.py` (etap 1 migracji)."""
import sys as _sys

from .rdzen import oczyszczanie as _modul

_sys.modules[__name__] = _modul
