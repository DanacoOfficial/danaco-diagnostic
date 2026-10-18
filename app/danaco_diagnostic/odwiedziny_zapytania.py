"""Alias zgodności: moduł przeniesiony do `domeny/odwiedziny/zapytania.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.odwiedziny import zapytania as _modul

_sys.modules[__name__] = _modul
