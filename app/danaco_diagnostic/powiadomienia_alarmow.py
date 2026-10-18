"""Alias zgodności: moduł przeniesiony do `domeny/alarmy/powiadomienia.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.alarmy import powiadomienia as _modul

_sys.modules[__name__] = _modul
