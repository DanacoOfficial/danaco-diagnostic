"""Alias zgodności: moduł przeniesiony do `domeny/wydania/wydania.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.wydania import wydania as _modul

_sys.modules[__name__] = _modul
