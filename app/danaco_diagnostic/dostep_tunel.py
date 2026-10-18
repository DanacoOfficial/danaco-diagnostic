"""Alias zgodności: moduł przeniesiony do `domeny/serwery/dostep_tunel.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.serwery import dostep_tunel as _modul

_sys.modules[__name__] = _modul
