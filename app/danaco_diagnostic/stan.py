"""Alias zgodności: moduł przeniesiony do `zbieracze/stan.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import stan as _modul

_sys.modules[__name__] = _modul
