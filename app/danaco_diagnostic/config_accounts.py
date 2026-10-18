"""Alias zgodności: moduł przeniesiony do `domeny/konta_modelu/konta.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.konta_modelu import konta as _modul

_sys.modules[__name__] = _modul
