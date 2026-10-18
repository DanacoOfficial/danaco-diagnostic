"""Aliasy zgodności po przeniesieniach modułów (etap 1 migracji; plan naprawy §2.3): w dawnej ścieżce zostaje plik o stałej treści, który
podmienia się w `sys.modules` na moduł przeniesiony, więc `from . import kontekst`, `mock.patch("danaco_diagnostic.kontekst.x")`
i `import danaco_diagnostic.kontekst` działają bez zmian. Aliasy znikną w etapie 5; do tego czasu w korzeniu pakietu nie powstają nowe moduły."""

import importlib
import re
import unittest
from pathlib import Path

from .test_warstwy import wczytaj_narzedzie

KATALOG_TESTOW = Path(__file__).resolve().parents[1]
ZNACZNIK = "Alias zgodności"
SZABLON = '''"""Alias zgodności: moduł przeniesiony do `{sciezka}.py` (etap 1 migracji)."""
import sys as _sys

from .{pakiet} import {modul} as _modul

_sys.modules[__name__] = _modul
'''
WZOR_CELU_W_TESTACH = re.compile(r"^from \.(?P<pakiet>[\w.]+) import (?P<modul>\w+) as _modul$", re.MULTILINE)


def tresc_aliasu(cel: str) -> str:
    """Dokładna treść pliku-aliasu dla modułu docelowego o nazwie kropkowej `cel` (np. `domeny.serwery.sasiedzi`)."""
    pakiet, _, modul = cel.rpartition(".")
    return SZABLON.format(sciezka=cel.replace(".", "/"), pakiet=pakiet, modul=modul)


class TestAliasowPakietu(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.g = wczytaj_narzedzie()
        cls.moduly = cls.g.wczytaj_moduly()
        cls.aliasy = {n: m for n, m in cls.moduly.items() if m.alias_dla}

    def test_alias_jest_tym_samym_obiektem_co_modul_docelowy(self) -> None:
        for nazwa, modul in sorted(self.aliasy.items()):
            with self.subTest(alias=nazwa):
                dawny = importlib.import_module(f"danaco_diagnostic.{nazwa}")
                nowy = importlib.import_module(f"danaco_diagnostic.{modul.alias_dla}")
                self.assertIs(dawny, nowy)

    def test_tresc_aliasu_jest_zgodna_ze_wzorem(self) -> None:
        for nazwa, modul in sorted(self.aliasy.items()):
            with self.subTest(alias=nazwa):
                self.assertEqual(modul.sciezka.read_text(encoding="utf-8"), tresc_aliasu(modul.alias_dla))

    def test_cel_aliasu_istnieje_i_sam_nie_jest_aliasem(self) -> None:
        for nazwa, modul in sorted(self.aliasy.items()):
            with self.subTest(alias=nazwa):
                self.assertIn(modul.alias_dla, self.moduly)
                self.assertFalse(self.moduly[modul.alias_dla].alias_dla)

    def test_w_korzeniu_pakietu_tylko_aliasy_i_moduly_jeszcze_nieprzeniesione(self) -> None:
        """Nowy moduł w korzeniu pakietu to błąd: nowa logika trafia do podpakietu (rdzen, ustawienia, wspolne, zbieracze, domeny…)."""
        dozwolone_moduly = set(self.g.DOCELOWE_SCIEZKI) | {"__main__"}
        obce = []
        for nazwa, modul in sorted(self.moduly.items()):
            if "." in nazwa or modul.alias_dla:
                continue
            jest_pakietem = modul.sciezka.name == "__init__.py"
            if nazwa not in (self.g.WARSTWY_PAKIETOW if jest_pakietem else dozwolone_moduly):
                obce.append(nazwa)
        self.assertEqual(obce, [], "Nowy moduł albo pakiet w korzeniu `danaco_diagnostic`; umieść go w podpakiecie według warstw (rozdz. C.2 projektu architektury).")

    def test_wzor_aliasu_dla_modulu_w_glebszym_podpakiecie(self) -> None:
        oczekiwana = ('"""Alias zgodności: moduł przeniesiony do `domeny/serwery/sasiedzi.py` (etap 1 migracji)."""\n'
                      "import sys as _sys\n\nfrom .domeny.serwery import sasiedzi as _modul\n\n_sys.modules[__name__] = _modul\n")
        self.assertEqual(tresc_aliasu("domeny.serwery.sasiedzi"), oczekiwana)


class TestAliasowTestow(unittest.TestCase):
    def aliasy(self) -> dict[str, tuple[str, str]]:
        wynik = {}
        for plik in sorted(KATALOG_TESTOW.glob("*.py")):
            tekst = plik.read_text(encoding="utf-8")
            if ZNACZNIK in tekst.splitlines()[0]:
                trafienie = WZOR_CELU_W_TESTACH.search(tekst)
                self.assertIsNotNone(trafienie, f"{plik.name}: alias bez instrukcji `from .<pakiet> import <moduł> as _modul`")
                wynik[plik.stem] = (trafienie["pakiet"], trafienie["modul"])
        return wynik

    def test_pomoce_testow_przeniesione_do_pomoce_sa_dostepne_pod_dawna_nazwa(self) -> None:
        aliasy = self.aliasy()
        self.assertIn("podstawa", aliasy)
        for alias, (pakiet, modul) in aliasy.items():
            with self.subTest(alias=alias):
                self.assertIs(importlib.import_module(f"testy.{alias}"), importlib.import_module(f"testy.{pakiet}.{modul}"))
                tresc = (KATALOG_TESTOW / f"{alias}.py").read_text(encoding="utf-8")
                self.assertEqual(tresc, tresc_aliasu(f"{pakiet}.{modul}"))


if __name__ == "__main__":
    unittest.main()
