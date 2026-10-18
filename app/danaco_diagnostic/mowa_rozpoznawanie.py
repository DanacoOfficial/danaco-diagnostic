"""Alias zgodności: moduł przeniesiony do `domeny/asystent/mowa_rozpoznawanie.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.asystent import mowa_rozpoznawanie as _modul

_sys.modules[__name__] = _modul
