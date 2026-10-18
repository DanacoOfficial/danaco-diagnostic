"""Alias zgodności: moduł przeniesiony do `domeny/strony/cele.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.strony import cele as _modul

_sys.modules[__name__] = _modul
