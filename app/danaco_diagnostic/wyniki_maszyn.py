"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/wyniki_maszyn.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import wyniki_maszyn as _modul

_sys.modules[__name__] = _modul
