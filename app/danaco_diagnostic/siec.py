"""Alias zgodności: moduł przeniesiony do `zbieracze/siec.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import siec as _modul

_sys.modules[__name__] = _modul
