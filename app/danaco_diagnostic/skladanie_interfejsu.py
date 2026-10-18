"""Alias zgodności: moduł przeniesiony do `interfejs/skladanie.py` (etap 1 migracji)."""
import sys as _sys

from .interfejs import skladanie as _modul

_sys.modules[__name__] = _modul
