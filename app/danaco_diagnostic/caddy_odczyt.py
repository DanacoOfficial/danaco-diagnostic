"""Alias zgodności: moduł przeniesiony do `wspolne/caddy_odczyt.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import caddy_odczyt as _modul

_sys.modules[__name__] = _modul
