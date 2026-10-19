"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/zadania_szczegoly.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import zadania_szczegoly as _modul

_sys.modules[__name__] = _modul
