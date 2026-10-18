"""Alias zgodności: moduł przeniesiony do `zbieracze/maszyny.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import maszyny as _modul

_sys.modules[__name__] = _modul
