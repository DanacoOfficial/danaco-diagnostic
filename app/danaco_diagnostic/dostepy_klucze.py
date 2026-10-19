"""Alias zgodności: moduł przeniesiony do `domeny/dostepy/klucze.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.dostepy import klucze as _modul

_sys.modules[__name__] = _modul
