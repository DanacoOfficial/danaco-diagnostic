"""Alias zgodności: moduł przeniesiony do `domeny/konfiguracja_code_cli/git_zapis.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.konfiguracja_code_cli import git_zapis as _modul

_sys.modules[__name__] = _modul
