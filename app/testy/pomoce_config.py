"""Alias zgodności: moduł przeniesiony do `testy/pomoce/konfiguracja_code_cli.py` (etap 1 migracji)."""
import sys as _sys

from .pomoce import konfiguracja_code_cli as _modul

_sys.modules[__name__] = _modul
