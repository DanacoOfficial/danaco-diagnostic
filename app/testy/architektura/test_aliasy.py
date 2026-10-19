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
# Aliasy modułów pakietu, które poza podmianą w `sys.modules` dokładają do modułu docelowego nazwy z sąsiedniego modułu (podział modułu
# w etapie 1, a klienci dawnej ścieżki jeszcze nie przeszli na nowe moduły): nazwa aliasu → powód. Lista nie rośnie i znika razem z aliasem.
ALIASY_Z_DOLOZONYMI_NAZWAMI = {
    "kosz_wpisy": "dawny moduł obejmował też operacje kosza (przywracanie, usuwanie, opróżnianie), dziś w `domeny/pliki/kosz_operacje.py` (W05)",
}
# Aliasy pomocy testów z opisem, który podaje ścieżkę od katalogu `app/` (`testy/pomoce/…`) zamiast od `testy/` (`pomoce/…`): zamrożone,
# bo pakiety fali 1 zapisały je w obu postaciach; nowy alias ma opis od `testy/`. Normalizuje je usunięcie aliasów w etapie 5.
ALIASY_TESTOW_Z_PREFIKSEM_APP = frozenset({"dane_config", "mmdb_probny", "odwiedziny_pomoc", "pomoce_config", "pomoce_zarzadzania"})


def tresc_aliasu(cel: str) -> str:
    """Dokładna treść pliku-aliasu dla modułu docelowego o nazwie kropkowej `cel` (np. `domeny.serwery.sasiedzi`)."""
    pakiet, _, modul = cel.rpartition(".")
    return SZABLON.format(sciezka=cel.replace(".", "/"), pakiet=pakiet, modul=modul)


def jest_wariantem_z_dolozonymi_nazwami(tresc: str, wzor: str) -> bool:
    """Alias o wzorcowym opisie, wzorcowym imporcie sys i wzorcowej podmianie modułu, który w instrukcji importu bierze obok modułu
    docelowego jeszcze sąsiedni i dokłada jego nazwy (między importem a podmianą)."""
    wiersze, wiersze_wzoru = tresc.splitlines(), wzor.splitlines()
    poczatek_importu, _, koniec_importu = wiersze_wzoru[3].partition(" import ")
    return (wiersze[:2] == wiersze_wzoru[:2] and wiersze[-1] == wiersze_wzoru[-1]
            and any(w.startswith(poczatek_importu + " import ") and w.endswith(koniec_importu) for w in wiersze))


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
                tresc, wzor = modul.sciezka.read_text(encoding="utf-8"), tresc_aliasu(modul.alias_dla)
                if nazwa in ALIASY_Z_DOLOZONYMI_NAZWAMI:
                    self.assertTrue(jest_wariantem_z_dolozonymi_nazwami(tresc, wzor), tresc)
                else:
                    self.assertEqual(tresc, wzor)

    def test_aliasy_poza_wzorem_to_tylko_zamrozona_lista_z_powodem(self) -> None:
        poza_wzorem = {n for n, m in self.aliasy.items() if m.sciezka.read_text(encoding="utf-8") != tresc_aliasu(m.alias_dla)}
        self.assertEqual(poza_wzorem - set(ALIASY_Z_DOLOZONYMI_NAZWAMI), set(), "Alias poza wzorem: użyj wzoru z `tresc_aliasu` albo uzasadnij wyjątek na liście.")
        for nazwa, powod in ALIASY_Z_DOLOZONYMI_NAZWAMI.items():
            with self.subTest(alias=nazwa):
                self.assertIn(nazwa, self.aliasy, "alias już nie istnieje — usuń go z listy")
                self.assertTrue(powod.strip())
                self.assertIn(nazwa, poza_wzorem, "alias ma już wzorcową treść — usuń go z listy")

    def test_wariant_z_dolozonymi_nazwami_nie_przepuszcza_innych_odchylen(self) -> None:
        wzor = tresc_aliasu("domeny.pliki.kosz_wpisy")
        dobry = wzor.replace("import kosz_wpisy as _modul", "import kosz_operacje as _operacje, kosz_wpisy as _modul").replace(
            "\n\n_sys", "\nfor _n in _operacje.__all__:\n    setattr(_modul, _n, getattr(_operacje, _n))\n_sys")
        self.assertTrue(jest_wariantem_z_dolozonymi_nazwami(dobry, wzor))
        for zly in (dobry.replace("Alias zgodności", "Moduł"), dobry.replace("= _modul\n", "= _operacje\n"), dobry.replace("kosz_wpisy as _modul", "inny as _modul"),
                    dobry + "print(1)\n", dobry.replace("import sys as _sys", "import os")):
            with self.subTest(zly=zly):
                self.assertFalse(jest_wariantem_z_dolozonymi_nazwami(zly, wzor))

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
                wzor = tresc_aliasu(f"{pakiet}.{modul}")
                if alias in ALIASY_TESTOW_Z_PREFIKSEM_APP:
                    wzor = wzor.replace(f"`{pakiet}/", f"`testy/{pakiet}/", 1)
                self.assertEqual(tresc, wzor)

    def test_aliasy_testow_z_prefiksem_to_tylko_zamrozona_lista(self) -> None:
        for alias, (pakiet, modul) in self.aliasy().items():
            if alias not in ALIASY_TESTOW_Z_PREFIKSEM_APP:
                continue
            with self.subTest(alias=alias):
                self.assertIn(f"`testy/{pakiet}/{modul}.py`", (KATALOG_TESTOW / f"{alias}.py").read_text(encoding="utf-8"), "opis już jest od `testy/` — usuń alias z listy")
        self.assertEqual(ALIASY_TESTOW_Z_PREFIKSEM_APP - set(self.aliasy()), set(), "alias już nie istnieje — usuń go z listy")


if __name__ == "__main__":
    unittest.main()
