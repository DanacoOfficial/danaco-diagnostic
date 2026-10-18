"""Alias zgodności: moduł przeniesiony do `domeny/konfiguracja_code_cli/uruchomienia/dziennik_uruchomien.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.konfiguracja_code_cli.uruchomienia import dziennik_uruchomien as _modul

_sys.modules[__name__] = _modul
