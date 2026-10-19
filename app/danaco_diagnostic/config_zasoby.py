"""Alias zgodności: moduł przeniesiony do `domeny/konfiguracja_code_cli/zasoby/potok.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.konfiguracja_code_cli.zasoby import potok as _modul

_sys.modules[__name__] = _modul
