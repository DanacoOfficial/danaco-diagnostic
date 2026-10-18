"""Alias zgodności: moduł przeniesiony do `domeny/asystent/zalaczniki.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.asystent import zalaczniki as _modul

_sys.modules[__name__] = _modul
