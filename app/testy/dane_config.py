"""Alias zgodności: moduł przeniesiony do `testy/pomoce/dane_config.py` (etap 1 migracji)."""
import sys as _sys

from .pomoce import dane_config as _modul

_sys.modules[__name__] = _modul
