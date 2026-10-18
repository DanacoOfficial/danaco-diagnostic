"""Alias zgodności: moduł przeniesiony do `wspolne/acl_posix.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import acl_posix as _modul

_sys.modules[__name__] = _modul
