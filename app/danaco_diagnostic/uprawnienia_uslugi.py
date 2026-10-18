"""Alias zgodności: moduł przeniesiony do `rdzen/uprawnienia_uslugi.py` (etap 1 migracji)."""
import sys as _sys

from .rdzen import uprawnienia_uslugi as _modul

_sys.modules[__name__] = _modul
