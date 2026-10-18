"""Alias zgodności: moduł przeniesiony do `zbieracze/porzadek.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import porzadek as _modul

_sys.modules[__name__] = _modul
