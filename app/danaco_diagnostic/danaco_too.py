"""Alias zgodności: moduł przeniesiony do `domeny/danaco_too/danaco_too.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.danaco_too import danaco_too as _modul

_sys.modules[__name__] = _modul
