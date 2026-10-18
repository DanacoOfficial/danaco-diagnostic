"""Alias zgodności: moduł przeniesiony do `wspolne/opisy_uslug.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import opisy_uslug as _modul

_sys.modules[__name__] = _modul
