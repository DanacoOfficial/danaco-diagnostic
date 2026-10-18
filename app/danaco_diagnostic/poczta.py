"""Alias zgodności: moduł przeniesiony do `wspolne/email_smtp.py` (etap 1 migracji)."""
import sys as _sys

from .wspolne import email_smtp as _modul

_sys.modules[__name__] = _modul
