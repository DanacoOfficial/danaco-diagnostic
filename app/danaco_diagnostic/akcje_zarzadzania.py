"""Alias zgodności: moduł przeniesiony do `akcje/rejestr.py` (etap 1 migracji)."""
import sys as _sys

from .akcje import rejestr as _modul

_sys.modules[__name__] = _modul
