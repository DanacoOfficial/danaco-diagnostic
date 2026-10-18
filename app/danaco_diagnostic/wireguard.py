"""Alias zgodności: moduł przeniesiony do `wspolne/wireguard.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import wireguard as _modul

_sys.modules[__name__] = _modul
