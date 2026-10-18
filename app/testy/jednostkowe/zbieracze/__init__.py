"""Testy jednostkowe warstwy zbieraczy (`danaco_diagnostic/zbieracze/`): tablica `SEKCJE` i nowe testy zbieraczy; 17 testów zbieraczy z `testy/` wraca tu w fali 3."""

import os
import unittest


def load_tests(loader: unittest.TestLoader, testy: unittest.TestSuite, wzor: str | None) -> unittest.TestSuite:
    """`python3 -m unittest <ten pakiet>` uruchamia wszystkie testy katalogu (jak `discover`), a odkrywanie z góry nie powiela ich."""
    katalog_aplikacji = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))  # katalog `app`
    testy.addTests(loader.discover(os.path.dirname(os.path.abspath(__file__)), pattern=wzor or "test_*.py", top_level_dir=katalog_aplikacji))
    return testy
