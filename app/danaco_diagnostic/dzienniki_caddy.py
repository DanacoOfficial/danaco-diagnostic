"""Alias zgodności: moduł przeniesiony do `domeny/odwiedziny/dzienniki_caddy.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.odwiedziny import dzienniki_caddy as _modul

_sys.modules[__name__] = _modul
