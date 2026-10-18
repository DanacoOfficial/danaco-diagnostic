"""Alias zgodności: moduł przeniesiony do `wspolne/krytyczne.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import krytyczne as _modul

_sys.modules[__name__] = _modul
