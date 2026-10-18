"""Alias zgodności: moduł przeniesiony do `domeny/konfiguracja_code_cli/miejsca/nowe_miejsce.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.konfiguracja_code_cli.miejsca import nowe_miejsce as _modul

_sys.modules[__name__] = _modul
