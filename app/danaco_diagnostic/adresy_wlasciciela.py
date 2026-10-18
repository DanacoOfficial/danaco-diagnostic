"""Alias zgodności: moduł przeniesiony do `domeny/wlasciciel/adresy_wlasciciela.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.wlasciciel import adresy_wlasciciela as _modul

_sys.modules[__name__] = _modul
