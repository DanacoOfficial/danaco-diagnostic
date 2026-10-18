"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/konta_serwera.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import konta_serwera as _modul

_sys.modules[__name__] = _modul
