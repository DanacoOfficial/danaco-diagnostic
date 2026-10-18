"""Alias zgodności: moduł przeniesiony do `testy/pomoce/odwiedziny.py` (etap 1 migracji)."""
import sys as _sys

from .pomoce import odwiedziny as _modul

_sys.modules[__name__] = _modul
