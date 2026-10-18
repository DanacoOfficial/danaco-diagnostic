"""Alias zgodności: moduł przeniesiony do `zbieracze/kontenery.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import kontenery as _modul

_sys.modules[__name__] = _modul
