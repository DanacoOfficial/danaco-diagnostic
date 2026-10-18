"""Alias zgodności: moduł przeniesiony do `domeny/odwiedziny/weryfikacja_robotow.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.odwiedziny import weryfikacja_robotow as _modul

_sys.modules[__name__] = _modul
