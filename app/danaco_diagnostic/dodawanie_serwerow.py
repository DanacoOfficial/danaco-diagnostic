"""Alias zgodności: moduł przeniesiony do `domeny/serwery/dodawanie_serwerow.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.serwery import dodawanie_serwerow as _modul

_sys.modules[__name__] = _modul
