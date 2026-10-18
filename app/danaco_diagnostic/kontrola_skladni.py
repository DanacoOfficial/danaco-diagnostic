"""Alias zgodności: moduł przeniesiony do `wspolne/kontrola_skladni.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import kontrola_skladni as _modul

_sys.modules[__name__] = _modul
