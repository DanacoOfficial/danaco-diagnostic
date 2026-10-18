"""Alias zgodności: moduł przeniesiony do `pomoce/repozytorium_probne.py` (etap 1 migracji)."""
import sys as _sys

from .pomoce import repozytorium_probne as _modul

_sys.modules[__name__] = _modul
