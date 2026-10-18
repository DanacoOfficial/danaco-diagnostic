"""Alias zgodności: moduł przeniesiony do `zbieracze/wyciszenia_alarmow.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import wyciszenia_alarmow as _modul

_sys.modules[__name__] = _modul
