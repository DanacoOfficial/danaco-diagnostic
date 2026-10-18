"""Alias zgodności: moduł przeniesiony do `domeny/konta_modelu/akcje.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.konta_modelu import akcje as _modul

_sys.modules[__name__] = _modul
