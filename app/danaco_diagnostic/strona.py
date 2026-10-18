"""Alias zgodności: moduł przeniesiony do `interfejs/strona.py` (etap 1 migracji)."""
import sys as _sys

from .interfejs import strona as _modul

_sys.modules[__name__] = _modul
