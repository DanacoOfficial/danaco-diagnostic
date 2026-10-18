"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/tokeny_github.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import tokeny_github as _modul

_sys.modules[__name__] = _modul
