"""Alias zgodności: moduł przeniesiony do `wspolne/poza_sandbox.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import poza_sandbox as _modul

_sys.modules[__name__] = _modul
