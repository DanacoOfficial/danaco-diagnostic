"""Alias zgodności: moduł przeniesiony do `domeny/odwiedziny/search_console.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.odwiedziny import search_console as _modul

_sys.modules[__name__] = _modul
