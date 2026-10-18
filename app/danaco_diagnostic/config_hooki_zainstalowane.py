"""Alias zgodności: moduł przeniesiony do `domeny/konfiguracja_code_cli/hooki/zainstalowane.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.konfiguracja_code_cli.hooki import zainstalowane as _modul

_sys.modules[__name__] = _modul
