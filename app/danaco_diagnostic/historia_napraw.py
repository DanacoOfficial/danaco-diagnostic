"""Alias zgodności: moduł przeniesiony do `akcje/historia_napraw.py` (etap 1 migracji)."""
import sys as _sys

from .akcje import historia_napraw as _modul

_sys.modules[__name__] = _modul
