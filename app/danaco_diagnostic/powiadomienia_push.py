"""Alias zgodności: moduł przeniesiony do `domeny/wlasciciel/powiadomienia_push.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.wlasciciel import powiadomienia_push as _modul

_sys.modules[__name__] = _modul
