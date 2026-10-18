"""Alias zgodności: moduł przeniesiony do `domeny/pliki/punkty_kopii.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.pliki import punkty_kopii as _modul

_sys.modules[__name__] = _modul
