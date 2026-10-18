"""Alias zgodności: moduł przeniesiony do `domeny/odwiedziny/sieci_centrow_danych.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.odwiedziny import sieci_centrow_danych as _modul

_sys.modules[__name__] = _modul
