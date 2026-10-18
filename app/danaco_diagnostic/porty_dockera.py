"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/porty_dockera.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import porty_dockera as _modul

_sys.modules[__name__] = _modul
