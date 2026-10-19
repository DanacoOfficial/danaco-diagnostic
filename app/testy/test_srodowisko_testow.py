"""Środowisko testów: łatka „usługa jako root” tylko tam, gdzie jest potrzebna, wybór modułów Node dla testów przeglądarkowych, spójność `package.json` z `package-lock.json` i pliki scenariuszy."""

import importlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic.domeny.serwery import sasiedzi

from . import rownolegle
from .pomoce import przegladarka, srodowisko
from .pomoce.podstawa import PrzypadekZKatalogiem

KATALOG_TESTOW = Path(__file__).resolve().parent
KORZEN_REPOZYTORIUM = KATALOG_TESTOW.parents[1]


def jest_atrapa(funkcja: object) -> bool:
    return isinstance(funkcja, mock.Mock)


class TestLatkiRoot(unittest.TestCase):
    """Dawna globalna łatka `_dziala_jako_root` z `testy/__init__.py` (A03-09, A10-06) nie działa już w całym procesie testów."""

    def test_import_pakietu_testow_nie_podstawia_latki_root(self) -> None:
        self.assertFalse(jest_atrapa(sasiedzi._dziala_jako_root))
        self.assertEqual(sasiedzi._dziala_jako_root(), os.geteuid() == 0)

    def test_udawaj_root_dziala_tylko_na_czas_kontekstu(self) -> None:
        with srodowisko.udawaj_root(False):
            self.assertIs(sasiedzi._dziala_jako_root(), False)
            self.assertEqual(sasiedzi.jako_konto("danaco-agent")[:2], ["sudo", "-n"])
        with srodowisko.udawaj_root():
            self.assertIs(sasiedzi._dziala_jako_root(), True)
            self.assertEqual(sasiedzi.jako_konto("danaco-agent")[0], "setpriv")
        self.assertFalse(jest_atrapa(sasiedzi._dziala_jako_root))

    def test_enter_context_w_setup_konczy_sie_razem_z_testem(self) -> None:
        class Probny(unittest.TestCase):
            widziane: list[bool] = []

            def setUp(self) -> None:
                self.enterContext(srodowisko.udawaj_root())

            def test_a(self) -> None:
                Probny.widziane.append(jest_atrapa(sasiedzi._dziala_jako_root))

        wynik = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Probny))
        self.assertTrue(wynik.wasSuccessful())
        self.assertEqual(Probny.widziane, [True])
        self.assertFalse(jest_atrapa(sasiedzi._dziala_jako_root))


class TestListyModulowZLatkaRoot(unittest.TestCase):
    """`MODULY_Z_LATKA_ROOT` to zapadka: cudze moduły testów, które czekają na wiersz z `udawaj_root()` (raport W18); lista tylko maleje."""

    LIMIT_WPISOW = 7

    def test_lista_nie_rosnie(self) -> None:
        self.assertLessEqual(len(srodowisko.MODULY_Z_LATKA_ROOT), self.LIMIT_WPISOW, "Nowy test potrzebuje łatki: wywołaj `self.enterContext(srodowisko.udawaj_root())` w `setUp`, zamiast dopisywać moduł do listy.")

    def test_kazdy_wpis_wskazuje_istniejacy_modul_testow(self) -> None:
        for modul in sorted(srodowisko.MODULY_Z_LATKA_ROOT):
            with self.subTest(modul):
                self.assertTrue(modul.startswith("testy.test_"), modul)
                self.assertTrue((KATALOG_TESTOW.parent / (modul.replace(".", "/") + ".py")).is_file(), f"Brak pliku modułu {modul}: usuń go z listy.")

    def test_modul_ktory_sam_wlacza_latke_nie_jest_na_liscie(self) -> None:
        for modul in sorted(srodowisko.MODULY_Z_LATKA_ROOT):
            zrodlo = (KATALOG_TESTOW.parent / (modul.replace(".", "/") + ".py")).read_text(encoding="utf-8")
            with self.subTest(modul):
                self.assertNotIn("udawaj_root", zrodlo, f"{modul} wywołuje `udawaj_root` sam — usuń go z MODULY_Z_LATKA_ROOT.")

    def test_modul_z_listy_dostaje_set_up_module_a_inne_nie(self) -> None:
        sasiedzi_testy = importlib.import_module("testy.test_sasiedzi")
        self.assertIs(sasiedzi_testy.setUpModule, srodowisko._wlacz_latke_root_na_czas_modulu)
        self.assertFalse(hasattr(importlib.import_module("testy.test_kopiowanie"), "setUpModule"))

    def test_set_up_module_wlacza_latke_na_czas_modulu_i_ja_zdejmuje(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pakiet = Path(tmp) / "pakiet_probny_latki"
            pakiet.mkdir()
            (pakiet / "__init__.py").write_text("", encoding="utf-8")
            (pakiet / "test_a.py").write_text(
                "import unittest\nfrom danaco_diagnostic.domeny.serwery import sasiedzi\nfrom unittest import mock\nWIDZIANE = []\n\n\nclass T(unittest.TestCase):\n"
                "    def test_x(self):\n        WIDZIANE.append(isinstance(sasiedzi._dziala_jako_root, mock.Mock))\n", encoding="utf-8")
            (pakiet / "test_b.py").write_text(
                "import unittest\nfrom danaco_diagnostic.domeny.serwery import sasiedzi\nfrom unittest import mock\nWIDZIANE = []\n\n\ndef setUpModule():\n    pass\n\n\nclass T(unittest.TestCase):\n"
                "    def test_x(self):\n        WIDZIANE.append(isinstance(sasiedzi._dziala_jako_root, mock.Mock))\n", encoding="utf-8")
            sys.path.insert(0, tmp)
            self.addCleanup(sys.path.remove, tmp)
            for nazwa in ("pakiet_probny_latki", "pakiet_probny_latki.test_a", "pakiet_probny_latki.test_b"):
                self.addCleanup(sys.modules.pop, nazwa, None)
            with mock.patch.object(srodowisko, "MODULY_Z_LATKA_ROOT", frozenset({"pakiet_probny_latki.test_a", "pakiet_probny_latki.test_b"})):
                test_a = importlib.import_module("pakiet_probny_latki.test_a")
                test_b = importlib.import_module("pakiet_probny_latki.test_b")
            self.assertIs(test_a.setUpModule, srodowisko._wlacz_latke_root_na_czas_modulu)
            self.assertIsNot(test_b.setUpModule, srodowisko._wlacz_latke_root_na_czas_modulu, "własny setUpModule modułu nie jest nadpisywany")
            wynik = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromModule(test_a))
        self.assertTrue(wynik.wasSuccessful())
        self.assertEqual(test_a.WIDZIANE, [True])
        self.assertFalse(jest_atrapa(sasiedzi._dziala_jako_root))


class TestModulowNodeTestowPrzegladarkowych(unittest.TestCase):
    """Katalog z modułami Node: instalacja z `package.json` w `app/testy`, potem `NODE_PATH`, na końcu katalog serwera (A10-05)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.korzen = Path(tmp.name)
        self.lokalne = self.korzen / "lokalne"
        self.z_zmiennej = self.korzen / "z_zmiennej"
        self.serwer = self.korzen / "serwer"

    def instaluj(self, katalog: Path, *moduly: str) -> Path:
        for modul in moduly:
            (katalog / modul).mkdir(parents=True)
        return katalog

    def rozstrzygnij(self, node_path: str = "") -> Path | None:
        with mock.patch.object(przegladarka, "LOKALNE_MODULY_NODE", self.lokalne), mock.patch.object(przegladarka, "MODULY_SERWERA", str(self.serwer)), \
                mock.patch.dict(os.environ, {"NODE_PATH": node_path}):
            return przegladarka.moduly_node()

    def test_lokalna_instalacja_ma_pierwszenstwo_przed_node_path_i_serwerem(self) -> None:
        self.instaluj(self.lokalne, "playwright")
        self.instaluj(self.z_zmiennej, "playwright")
        self.instaluj(self.serwer, "playwright")
        self.assertEqual(self.rozstrzygnij(str(self.z_zmiennej)), self.lokalne)

    def test_node_path_z_kilkoma_wpisami_wybiera_pierwszy_z_playwrightem(self) -> None:
        bez = self.instaluj(self.korzen / "bez", "axe-core")
        self.instaluj(self.z_zmiennej, "playwright")
        self.assertEqual(self.rozstrzygnij(os.pathsep.join([str(bez), str(self.z_zmiennej)])), self.z_zmiennej)

    def test_katalog_serwera_jest_zapasem_a_brak_modulu_daje_none(self) -> None:
        self.assertIsNone(self.rozstrzygnij())
        self.instaluj(self.serwer, "playwright")
        self.assertEqual(self.rozstrzygnij(), self.serwer)

    def test_srodowisko_node_podaje_axe_core_gdy_jest_i_nie_nadpisuje_jawnego(self) -> None:
        moduly = self.instaluj(self.korzen / "moduly", "playwright", "axe-core")
        (moduly / "axe-core" / "axe.min.js").write_text("", encoding="utf-8")
        with mock.patch.dict(os.environ, clear=False):
            os.environ.pop("AXE_CORE", None)
            srodowisko_procesu = przegladarka.srodowisko_node(moduly)
            self.assertEqual(srodowisko_procesu["NODE_PATH"], str(moduly))
            self.assertEqual(srodowisko_procesu["AXE_CORE"], str(moduly / "axe-core" / "axe.min.js"))
            self.assertIn("PLAYWRIGHT_BROWSERS_PATH", srodowisko_procesu)
            os.environ["AXE_CORE"] = "/inny/axe.min.js"
            self.assertEqual(przegladarka.srodowisko_node(moduly)["AXE_CORE"], "/inny/axe.min.js")

    def test_bez_axe_core_zmienna_nie_jest_ustawiana(self) -> None:
        moduly = self.instaluj(self.korzen / "moduly", "playwright")
        with mock.patch.dict(os.environ, clear=False):
            os.environ.pop("AXE_CORE", None)
            self.assertNotIn("AXE_CORE", przegladarka.srodowisko_node(moduly))

    def test_pominiecia_bez_zmiennej_wlaczajacej_bez_node_i_bez_modulu(self) -> None:
        przypadek = unittest.TestCase()
        with mock.patch.dict(os.environ, {przegladarka.ZMIENNA_WLACZAJACA: "0"}), self.assertRaises(unittest.SkipTest) as kontekst:
            przegladarka.wymagaj_przegladarki(przypadek)
        self.assertIn(przegladarka.ZMIENNA_WLACZAJACA, str(kontekst.exception))
        with mock.patch.dict(os.environ, {przegladarka.ZMIENNA_WLACZAJACA: "1"}), mock.patch.object(przegladarka.shutil, "which", return_value=None), \
                self.assertRaises(unittest.SkipTest) as kontekst:
            przegladarka.wymagaj_przegladarki(przypadek)
        self.assertIn("node", str(kontekst.exception))
        with mock.patch.dict(os.environ, {przegladarka.ZMIENNA_WLACZAJACA: "1"}), mock.patch.object(przegladarka, "moduly_node", return_value=None), \
                self.assertRaises(unittest.SkipTest):
            przegladarka.wymagaj_przegladarki(przypadek)

    def test_uruchomienie_procesu_zwraca_kod_i_wyjscie_a_przekroczenie_czasu_konczy_proces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            kod, wyjscie = przegladarka.uruchom_proces_scenariuszy([sys.executable, "-c", "print('gotowe'); raise SystemExit(3)"], dict(os.environ), Path(tmp))
            self.assertEqual((kod, wyjscie.strip()), (3, "gotowe"))
            with mock.patch.object(przegladarka, "LIMIT_SCENARIUSZY_S", 1), self.assertRaises(przegladarka.subprocess.TimeoutExpired):
                przegladarka.uruchom_proces_scenariuszy([sys.executable, "-c", "import time; time.sleep(60)"], dict(os.environ), Path(tmp))


class TestPaczkiNode(unittest.TestCase):
    """`package.json` i `package-lock.json` w `app/testy` (A10-05): dokładne wersje, zgodność z blokadą, `node_modules/` poza repozytorium."""

    def setUp(self) -> None:
        self.paczka = json.loads((KATALOG_TESTOW / "package.json").read_text(encoding="utf-8"))
        self.blokada = json.loads((KATALOG_TESTOW / "package-lock.json").read_text(encoding="utf-8"))

    def test_moduly_testow_przegladarkowych_sa_przypiete_do_dokladnych_wersji(self) -> None:
        zaleznosci = self.paczka["devDependencies"]
        self.assertTrue({"playwright", "axe-core"} <= set(zaleznosci), zaleznosci)
        for nazwa, wersja in zaleznosci.items():
            with self.subTest(nazwa):
                self.assertRegex(wersja, r"^\d+\.\d+\.\d+$", "wersja ma być dokładna (bez ^ i ~), żeby `npm ci` odtwarzał to samo")

    def test_blokada_zgadza_sie_z_paczka(self) -> None:
        korzen = self.blokada["packages"][""]
        self.assertEqual(korzen["devDependencies"], self.paczka["devDependencies"])
        for nazwa, wersja in self.paczka["devDependencies"].items():
            with self.subTest(nazwa):
                self.assertEqual(self.blokada["packages"][f"node_modules/{nazwa}"]["version"], wersja)

    def test_wersje_modulow_to_te_z_pomocy_przegladarkowych(self) -> None:
        self.assertEqual(przegladarka.wymagane_moduly_node(), self.paczka["devDependencies"])

    def test_node_modules_jest_poza_repozytorium(self) -> None:
        wzorce = (KORZEN_REPOZYTORIUM / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("node_modules/", wzorce)


class TestPlikowScenariuszy(unittest.TestCase):
    """Każdy test przeglądarkowy wskazuje istniejący plik scenariuszy, a ten — istniejące pliki pomocnicze (`require("./…")`), więc literówka albo zmiana nazwy
    pliku `.cjs` wychodzi w zwykłym przebiegu, bez Chromium."""

    katalog = KATALOG_TESTOW / "przegladarka"

    def scenariusze(self) -> dict[str, str]:
        wynik = {}
        for plik in rownolegle.pliki_przegladarkowe(KATALOG_TESTOW):
            for nazwa in re.findall(r'scenariusz\s*=\s*"([\w.-]+)"', plik.read_text(encoding="utf-8")):
                wynik[plik.stem] = nazwa
        return wynik

    def test_kazda_klasa_przegladarkowa_ma_scenariusz(self) -> None:
        brakujace = [plik.stem for plik in rownolegle.pliki_przegladarkowe(KATALOG_TESTOW)
                     if plik.stem not in self.scenariusze() and plik.stem not in {"test_pomiar_przegladarka", "test_zrzuty_ekranu_przegladarka"}]
        self.assertEqual(brakujace, [], "Plik testów przeglądarkowych bez atrybutu `scenariusz` (i bez własnego uruchomienia).")

    def test_pliki_scenariuszy_i_ich_zaleznosci_istnieja(self) -> None:
        for modul, scenariusz in self.scenariusze().items():
            with self.subTest(modul):
                zrodlo = self.katalog / scenariusz
                self.assertTrue(zrodlo.is_file(), f"{modul}: brak pliku scenariuszy {scenariusz}")
                for zalezny in re.findall(r'require\("\./([\w.-]+\.cjs)"\)', zrodlo.read_text(encoding="utf-8")):
                    self.assertTrue((self.katalog / zalezny).is_file(), f"{scenariusz} wymaga nieistniejącego pliku {zalezny}")

    def test_serwer_probny_ma_swoje_atrapy(self) -> None:
        zrodlo = (self.katalog / "stub-api.cjs").read_text(encoding="utf-8")
        for zalezny in re.findall(r'require\("\./([\w.-]+\.cjs)"\)', zrodlo):
            with self.subTest(zalezny):
                self.assertTrue((self.katalog / zalezny).is_file(), zalezny)


class TestSzczelnosciLatek(unittest.TestCase):
    """Test na `PrzypadekZKatalogiem`, który włącza łatkę przez `start()` i jej nie zatrzymuje, kończy się niepowodzeniem (A10-08), a łatka nie przeżywa testu."""

    def uruchom(self, klasa: type[unittest.TestCase]) -> unittest.TestResult:
        return unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(klasa))

    def test_zapomniane_stop_to_blad_testu_a_latka_jest_zatrzymana(self) -> None:
        class Przecieka(PrzypadekZKatalogiem):
            def test_a(self) -> None:
                mock.patch.object(sasiedzi, "_dziala_jako_root", return_value=True).start()

        przed = srodowisko.aktywne_latki()
        wynik = self.uruchom(Przecieka)
        self.assertEqual(len(wynik.failures), 1, wynik.failures)
        self.assertIn("zostawił aktywne łatki", wynik.failures[0][1])
        self.assertIn("_dziala_jako_root", wynik.failures[0][1])
        self.assertEqual(srodowisko.aktywne_latki(), przed)
        self.assertFalse(jest_atrapa(sasiedzi._dziala_jako_root))

    def test_latka_z_add_cleanup_albo_w_kontekscie_nie_jest_przeciekiem(self) -> None:
        class Szczelna(PrzypadekZKatalogiem):
            def test_a(self) -> None:
                latka = mock.patch.object(sasiedzi, "_dziala_jako_root", return_value=True)
                latka.start()
                self.addCleanup(latka.stop)

            def test_b(self) -> None:
                with mock.patch.object(sasiedzi, "_dziala_jako_root", return_value=True):
                    pass
                self.enterContext(mock.patch.object(sasiedzi, "_dziala_jako_root", return_value=False))

        self.assertTrue(self.uruchom(Szczelna).wasSuccessful())

    def test_latka_klasy_zatrzymana_w_tear_down_class_nie_jest_przeciekiem(self) -> None:
        class ZLatkaKlasy(PrzypadekZKatalogiem):
            @classmethod
            def setUpClass(cls) -> None:
                cls.latka = mock.patch.object(sasiedzi, "_dziala_jako_root", return_value=True)
                cls.latka.start()

            @classmethod
            def tearDownClass(cls) -> None:
                cls.latka.stop()

            def test_a(self) -> None:
                self.assertTrue(jest_atrapa(sasiedzi._dziala_jako_root))

            def test_b(self) -> None:
                self.assertTrue(jest_atrapa(sasiedzi._dziala_jako_root))

        self.assertTrue(self.uruchom(ZLatkaKlasy).wasSuccessful())
        self.assertFalse(jest_atrapa(sasiedzi._dziala_jako_root))

    def test_zaden_test_z_pakietu_nie_zostawia_latek_po_swoim_module(self) -> None:
        self.assertEqual(srodowisko.aktywne_latki(), [], "Któryś z wcześniejszych testów tego procesu zostawił aktywną łatkę.")
