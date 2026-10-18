"""Alias zgodności: moduł przeniesiony do `domeny/pliki/podglady_uprawnien.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.pliki import podglady_uprawnien as _modul

_sys.modules[__name__] = _modul
