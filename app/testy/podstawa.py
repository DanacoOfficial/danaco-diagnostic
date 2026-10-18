"""Alias zgodności: moduł przeniesiony do `pomoce/podstawa.py` (etap 1 migracji)."""
import sys as _sys

from .pomoce import podstawa as _modul

_sys.modules[__name__] = _modul
