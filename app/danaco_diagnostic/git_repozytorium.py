"""Alias zgodności: moduł przeniesiony do `wspolne/git_repozytorium.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import git_repozytorium as _modul

_sys.modules[__name__] = _modul
