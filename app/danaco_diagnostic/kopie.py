"""Alias zgodności: moduł przeniesiony do `zbieracze/kopie.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import kopie as _modul

_sys.modules[__name__] = _modul
