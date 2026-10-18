"""Alias zgodności: moduł przeniesiony do `domeny/wlasciciel/logowanie.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.wlasciciel import logowanie as _modul

_sys.modules[__name__] = _modul
