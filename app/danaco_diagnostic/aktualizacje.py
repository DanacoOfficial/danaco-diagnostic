"""Alias zgodności: moduł przeniesiony do `zbieracze/aktualizacje.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import aktualizacje as _modul

_sys.modules[__name__] = _modul
