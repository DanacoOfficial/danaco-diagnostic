"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/sesje_code_cli.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import sesje_code_cli as _modul

_sys.modules[__name__] = _modul
