"""Alias zgodności: moduł przeniesiony do `zbieracze/alarmy.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import alarmy as _modul

_sys.modules[__name__] = _modul
