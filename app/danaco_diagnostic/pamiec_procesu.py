"""Alias zgodności: moduł przeniesiony do `rdzen/pamiec_procesu.py` (etap 1 migracji)."""
import sys as _sys

from .rdzen import pamiec_procesu as _modul

_sys.modules[__name__] = _modul
