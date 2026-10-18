"""Alias zgodności: moduł przeniesiony do `domeny/pliki/historia_sciezki.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.pliki import historia_sciezki as _modul

_sys.modules[__name__] = _modul
