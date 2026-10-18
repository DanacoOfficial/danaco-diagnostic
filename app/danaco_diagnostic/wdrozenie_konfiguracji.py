"""Alias zgodności: moduł przeniesiony do `domeny/repozytorium_konfiguracji/wdrozenie.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.repozytorium_konfiguracji import wdrozenie as _modul

_sys.modules[__name__] = _modul
