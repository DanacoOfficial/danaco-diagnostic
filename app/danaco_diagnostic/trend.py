"""Alias zgodności: moduł przeniesiony do `zbieracze/trend.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import trend as _modul

_sys.modules[__name__] = _modul
