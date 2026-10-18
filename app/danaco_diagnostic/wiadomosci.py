"""Alias zgodności: moduł przeniesiony do `wspolne/wiadomosci_email.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import wiadomosci_email as _modul

_sys.modules[__name__] = _modul
