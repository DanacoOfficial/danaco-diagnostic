"""Alias zgodności: moduł przeniesiony do `zbieracze/procesy.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import procesy as _modul

_sys.modules[__name__] = _modul
