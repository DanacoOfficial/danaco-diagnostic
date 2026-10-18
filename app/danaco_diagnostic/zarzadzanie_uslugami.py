"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/uslugi_akcje.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import uslugi_akcje as _modul

_sys.modules[__name__] = _modul
