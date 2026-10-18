"""Alias zgodności: moduł przeniesiony do `domeny/odwiedziny/hierarchia_domen.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.odwiedziny import hierarchia_domen as _modul

_sys.modules[__name__] = _modul
