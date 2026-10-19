"""Alias zgodności: moduł przeniesiony do `domeny/dostepy/model.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.dostepy import model as _modul

_sys.modules[__name__] = _modul
