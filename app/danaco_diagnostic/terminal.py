"""Alias zgodności: moduł przeniesiony do `domeny/terminal/terminal.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.terminal import terminal as _modul

_sys.modules[__name__] = _modul
