"""Alias zgodności: moduł przeniesiony do `testy/pomoce/zarzadzanie.py` (etap 1 migracji)."""
import sys as _sys

from .pomoce import zarzadzanie as _modul

_sys.modules[__name__] = _modul
