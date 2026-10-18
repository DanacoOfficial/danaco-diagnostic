"""Testy jednostkowe warstwy 0 (`danaco_diagnostic/rdzen/`): dziennik, kontekst, czas, teksty, polecenia, wyjątki, wersja, adresy IP."""

import unittest as _unittest
from pathlib import Path as _Path


def load_tests(loader: _unittest.TestLoader, standardowe: _unittest.TestSuite, wzorzec: str | None) -> _unittest.TestSuite:
    """`python3 -m unittest testy.jednostkowe.<warstwa>` wykonuje testy całego podpakietu (pakiet sam w sobie nie ma klas testów)."""
    katalog = _Path(__file__).resolve().parent
    standardowe.addTests(loader.discover(str(katalog), pattern=wzorzec or "test_*.py", top_level_dir=str(katalog.parents[2])))
    return standardowe
