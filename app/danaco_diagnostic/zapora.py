"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/zapora.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import zapora as _modul

_sys.modules[__name__] = _modul
