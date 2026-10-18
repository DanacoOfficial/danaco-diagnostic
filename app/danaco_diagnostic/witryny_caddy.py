"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/witryny_caddy.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import witryny_caddy as _modul

_sys.modules[__name__] = _modul
