"""Alias zgodności: moduł przeniesiony do `testy/pomoce/mmdb_probny.py` (etap 1 migracji)."""
import sys as _sys

from .pomoce import mmdb_probny as _modul

_sys.modules[__name__] = _modul
