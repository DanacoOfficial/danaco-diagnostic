"""Alias zgodności: moduł przeniesiony do `wspolne/dns_publiczny.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import dns_publiczny as _modul

_sys.modules[__name__] = _modul
