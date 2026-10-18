"""Alias zgodności: moduł przeniesiony do `wspolne/caddy_walidacja.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import caddy_walidacja as _modul

_sys.modules[__name__] = _modul
