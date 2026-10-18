"""Alias zgodności: moduł przeniesiony do `domeny/zarzadzanie/fail2ban.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.zarzadzanie import fail2ban as _modul

_sys.modules[__name__] = _modul
