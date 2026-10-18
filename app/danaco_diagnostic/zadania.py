"""Alias zgodności: moduł przeniesiony do `zbieracze/zadania.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import zadania as _modul

_sys.modules[__name__] = _modul
