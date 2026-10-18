"""Alias zgodności: moduł przeniesiony do `domeny/asystent/ustawienia.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.asystent import ustawienia as _modul

_sys.modules[__name__] = _modul
