"""Alias zgodności: moduł przeniesiony do `domeny/konfiguracja_code_cli/uruchomienia/zgodnosc.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.konfiguracja_code_cli.uruchomienia import zgodnosc as _modul

_sys.modules[__name__] = _modul
