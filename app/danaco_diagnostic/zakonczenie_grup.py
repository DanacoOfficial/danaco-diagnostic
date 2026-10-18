"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/zakonczenie_grup.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import zakonczenie_grup as _modul

_sys.modules[__name__] = _modul
