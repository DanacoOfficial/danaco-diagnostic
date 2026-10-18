"""Alias zgodności: moduł przeniesiony do `domeny/odwiedziny/zbieranie.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.odwiedziny import zbieranie as _modul

_sys.modules[__name__] = _modul
