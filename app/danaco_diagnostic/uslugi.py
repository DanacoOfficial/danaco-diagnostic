"""Alias zgodności: moduł przeniesiony do `zbieracze/uslugi.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import uslugi as _modul

_sys.modules[__name__] = _modul
