"""Alias zgodności: moduł przeniesiony do `rdzen/dziennik.py` (etap 1 migracji)."""
import sys as _sys

from .rdzen import dziennik as _modul

_sys.modules[__name__] = _modul
