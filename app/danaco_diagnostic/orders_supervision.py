"""Alias zgodności: moduł przeniesiony do `domeny/zlecenia/nadzor.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zlecenia import nadzor as _modul

_sys.modules[__name__] = _modul
