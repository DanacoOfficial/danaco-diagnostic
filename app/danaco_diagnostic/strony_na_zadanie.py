"""Alias zgodności: moduł przeniesiony do `domeny/strony/na_zadanie.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.strony import na_zadanie as _modul

_sys.modules[__name__] = _modul
