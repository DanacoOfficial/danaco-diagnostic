"""Alias zgodności: moduł przeniesiony do `pomoce/atrapa_stalwart.py` (etap 1 migracji)."""
import sys as _sys

from .pomoce import atrapa_stalwart as _modul

_sys.modules[__name__] = _modul
