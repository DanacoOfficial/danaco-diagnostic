"""Alias zgodności: moduł przeniesiony do `zbieracze/kontrole_zewnetrzne.py` (etap 1 migracji)."""
import sys as _sys

from .zbieracze import kontrole_zewnetrzne as _modul

_sys.modules[__name__] = _modul
