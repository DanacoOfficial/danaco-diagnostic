"""Testy dokumentacji: podział README korzenia, tabele generowane z kontraktu, odsyłacze między dokumentami."""

import importlib.util
import unittest
from pathlib import Path
from types import ModuleType

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[3]
KATALOG_NARZEDZI = KORZEN_REPOZYTORIUM / "narzedzia" / "dokumentacja"


def load_tests(loader: unittest.TestLoader, testy: unittest.TestSuite, wzor: str | None) -> unittest.TestSuite:
    """`python3 -m unittest testy.dokumentacja` uruchamia wszystkie testy katalogu (jak `discover`), a odkrywanie z góry nie powiela ich."""
    testy.addTests(loader.discover(str(Path(__file__).resolve().parent), pattern=wzor or "test_*.py", top_level_dir=str(KORZEN_REPOZYTORIUM / "app")))
    return testy


def wczytaj_narzedzie(nazwa: str) -> ModuleType:
    """Skrypt z `narzedzia/dokumentacja/` załadowany po ścieżce pliku (katalog narzędzi nie jest pakietem Pythona)."""
    specyfikacja = importlib.util.spec_from_file_location(nazwa, KATALOG_NARZEDZI / f"{nazwa}.py")
    modul = importlib.util.module_from_spec(specyfikacja)
    specyfikacja.loader.exec_module(modul)
    return modul
