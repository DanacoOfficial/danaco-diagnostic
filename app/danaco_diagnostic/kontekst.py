"""Alias zgodności: moduł przeniesiony do `rdzen/kontekst.py` (etap 1 migracji)."""
import sys as _sys

from .rdzen import kontekst as _modul

_sys.modules[__name__] = _modul
