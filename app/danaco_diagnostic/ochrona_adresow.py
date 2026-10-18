"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/ochrona_adresow.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import ochrona_adresow as _modul

_sys.modules[__name__] = _modul
