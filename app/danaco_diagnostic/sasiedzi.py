"""Alias zgodności: moduł przeniesiony do `domeny/serwery/sasiedzi.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.serwery import sasiedzi as _modul

_sys.modules[__name__] = _modul
