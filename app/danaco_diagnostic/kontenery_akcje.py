"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/kontenery_akcje.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import kontenery_akcje as _modul

_sys.modules[__name__] = _modul
