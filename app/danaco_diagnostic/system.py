"""Alias zgodności: moduł przeniesiony do `zbieracze/zasoby.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import zasoby as _modul

_sys.modules[__name__] = _modul
