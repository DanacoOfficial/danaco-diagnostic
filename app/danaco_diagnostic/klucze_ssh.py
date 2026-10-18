"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/klucze_ssh.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import klucze_ssh as _modul

_sys.modules[__name__] = _modul
