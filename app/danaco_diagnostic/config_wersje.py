"""Alias zgodności: moduł przeniesiony do `domeny/konfiguracja_code_cli/uruchomienia/wersje.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.konfiguracja_code_cli.uruchomienia import wersje as _modul

_sys.modules[__name__] = _modul
