"""Alias zgodności: moduł przeniesiony do `domeny/aktualizacje/wstrzymanie_pakietow.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.aktualizacje import wstrzymanie_pakietow as _modul

_sys.modules[__name__] = _modul
