"""Alias zgodności: moduł przeniesiony do `domeny/pliki/archiwum_zip.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.pliki import archiwum_zip as _modul

_sys.modules[__name__] = _modul
