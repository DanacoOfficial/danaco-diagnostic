"""Alias zgodności: moduł przeniesiony do `domeny/odwiedziny/usluga.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.odwiedziny import usluga as _modul

_sys.modules[__name__] = _modul
