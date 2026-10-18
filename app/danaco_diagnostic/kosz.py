"""Alias zgodności: moduł przeniesiony do `zbieracze/kosz.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import kosz as _modul

_sys.modules[__name__] = _modul
