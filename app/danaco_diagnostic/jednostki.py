"""Alias zgodności: moduł przeniesiony do `wspolne/jednostki_systemd.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import jednostki_systemd as _modul

_sys.modules[__name__] = _modul
