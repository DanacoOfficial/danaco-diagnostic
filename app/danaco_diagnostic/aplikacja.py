"""Alias zgodności: moduł przeniesiony do `interfejs/aplikacja.py` (etap 1 migracji)."""
import sys as _sys

from .interfejs import aplikacja as _modul

_sys.modules[__name__] = _modul
