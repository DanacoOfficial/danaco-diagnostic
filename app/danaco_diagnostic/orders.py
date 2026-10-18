"""Alias zgodności: moduł przeniesiony do `domeny/zlecenia/zlecenia.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zlecenia import zlecenia as _modul

_sys.modules[__name__] = _modul
