"""Alias zgodności: moduł przeniesiony do `domeny/wlasciciel/klucze_dostepu.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.wlasciciel import klucze_dostepu as _modul

_sys.modules[__name__] = _modul
