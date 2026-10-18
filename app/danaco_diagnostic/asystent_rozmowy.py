"""Alias zgodności: moduł przeniesiony do `domeny/asystent/rozmowy.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.asystent import rozmowy as _modul

_sys.modules[__name__] = _modul
