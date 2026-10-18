"""Alias zgodności: moduł przeniesiony do `pomoce/stan_probny.py` (etap 1 migracji)."""
import sys as _sys

from .pomoce import stan_probny as _modul

_sys.modules[__name__] = _modul
