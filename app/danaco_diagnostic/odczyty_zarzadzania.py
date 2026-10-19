"""Alias zgodności: moduł przeniesiony do `akcje/odczyty.py` (etap 1 migracji)."""
import sys as _sys

from .akcje import odczyty as _modul

_sys.modules[__name__] = _modul
