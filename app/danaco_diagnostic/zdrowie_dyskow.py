"""Alias zgodności: moduł przeniesiony do `zbieracze/zdrowie_dyskow.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import zdrowie_dyskow as _modul

_sys.modules[__name__] = _modul
