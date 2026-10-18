"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/konta_bezpieczenstwo.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import konta_bezpieczenstwo as _modul

_sys.modules[__name__] = _modul
