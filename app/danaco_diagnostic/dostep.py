"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/dostep.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import dostep as _modul

_sys.modules[__name__] = _modul
