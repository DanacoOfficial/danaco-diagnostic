"""Alias zgodności: moduł przeniesiony do `domeny/konta_modelu/oauth.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.konta_modelu import oauth as _modul

_sys.modules[__name__] = _modul
