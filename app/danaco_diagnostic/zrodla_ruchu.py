"""Alias zgodności: moduł przeniesiony do `domeny/odwiedziny/zrodla_ruchu.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.odwiedziny import zrodla_ruchu as _modul

_sys.modules[__name__] = _modul
