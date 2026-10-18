"""Alias zgodności: moduł przeniesiony do `wspolne/harmonogram.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import harmonogram as _modul

_sys.modules[__name__] = _modul
