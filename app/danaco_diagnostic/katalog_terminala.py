"""Alias zgodności: moduł przeniesiony do `domeny/pliki/katalog_terminala.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.pliki import katalog_terminala as _modul

_sys.modules[__name__] = _modul
