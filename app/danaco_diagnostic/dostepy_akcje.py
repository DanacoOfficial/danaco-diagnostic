"""Alias zgodności: moduł przeniesiony do `domeny/dostepy/akcje.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.dostepy import akcje as _modul

_sys.modules[__name__] = _modul
