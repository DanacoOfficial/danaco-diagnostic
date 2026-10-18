"""Alias zgodności: moduł przeniesiony do `wspolne/tokeny_kont.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import tokeny_kont as _modul

_sys.modules[__name__] = _modul
