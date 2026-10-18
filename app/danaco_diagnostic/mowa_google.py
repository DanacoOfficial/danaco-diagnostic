"""Alias zgodności: moduł przeniesiony do `domeny/asystent/mowa_google.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.asystent import mowa_google as _modul

_sys.modules[__name__] = _modul
