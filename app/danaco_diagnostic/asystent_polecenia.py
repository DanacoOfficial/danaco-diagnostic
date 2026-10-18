"""Alias zgodności: moduł przeniesiony do `domeny/asystent/polecenia.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.asystent import polecenia as _modul

_sys.modules[__name__] = _modul
