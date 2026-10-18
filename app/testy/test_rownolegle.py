import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import rownolegle


class TestProcesowPrzegladarki(unittest.TestCase):
    def procesy(self, watki: int, obciazenie: float, grupy: int = 24) -> int:
        with mock.patch.object(rownolegle.os, "cpu_count", return_value=watki), \
                mock.patch.object(rownolegle.os, "getloadavg", return_value=(obciazenie, 0.0, 0.0)):
            return rownolegle.procesy_przegladarki(grupy)

    def test_wolny_serwer_uruchamia_grupy_wedlug_wolnych_watkow(self) -> None:
        self.assertEqual(self.procesy(32, 0.0), 16)

    def test_bez_grup_ponad_ich_liczbe(self) -> None:
        self.assertEqual(self.procesy(64, 0.0, grupy=5), 5)

    def test_obciazony_serwer_zostaje_przy_minimum(self) -> None:
        self.assertEqual(self.procesy(32, 120.0), rownolegle.MIN_PROCESOW_PRZEGLADARKI)

    def test_jedna_grupa(self) -> None:
        self.assertEqual(self.procesy(32, 120.0, grupy=1), 1)


class TestWykazuProcesowPrzegladarki(unittest.TestCase):
    """`PROCESY_PRZEGLADARKI` ma wskazywać istniejące pliki; literówka po zmianie nazwy pliku po cichu wyłączyłaby podział na procesy."""

    katalog = rownolegle.KATALOG_TESTOW

    def test_kazdy_klucz_wskazuje_istniejacy_plik_przegladarkowy(self) -> None:
        for klucz in rownolegle.PROCESY_PRZEGLADARKI:
            with self.subTest(klucz):
                self.assertTrue(klucz.startswith("test_") and klucz.endswith("_przegladarka"), klucz)
                self.assertTrue((self.katalog / f"{klucz}.py").is_file(), f"Brak pliku {klucz}.py w {self.katalog}.")

    def test_liczby_procesow_sa_dodatnie(self) -> None:
        for klucz, liczba in rownolegle.PROCESY_PRZEGLADARKI.items():
            with self.subTest(klucz):
                self.assertGreaterEqual(liczba, 1)

    def test_plik_ze_scenariuszami_z_kolejki_ma_wpis(self) -> None:
        """Scenariusze `przegladarka/*.cjs` wołające `przejmij(` dzielą się między procesy; plik testów, który je uruchamia, musi mieć wpis (choćby 1)."""
        z_kolejka = {
            plik.name for plik in (self.katalog / "przegladarka").glob("*.cjs") if plik.name != "kolejka.cjs" and "przejmij(" in plik.read_text(encoding="utf-8")
        }
        self.assertTrue(z_kolejka)
        sprawdzone = 0
        for plik in sorted(self.katalog.glob("test_*_przegladarka.py")):
            uzywane = set(re.findall(r'"przegladarka"\s*/\s*"([\w-]+\.cjs)"', plik.read_text(encoding="utf-8")))
            if uzywane & z_kolejka:
                sprawdzone += 1
                with self.subTest(plik.stem):
                    self.assertIn(plik.stem, rownolegle.PROCESY_PRZEGLADARKI, f"{plik.name} uruchamia scenariusze z kolejki, ale nie ma wpisu w PROCESY_PRZEGLADARKI.")
        self.assertGreater(sprawdzone, 0)

    def test_grupy_przegladarkowe_odpowiadaja_wykazowi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            grupy = rownolegle.grupy_przegladarkowe(Path(tmp))
        liczba_modulow = len(list(self.katalog.glob("test_*_przegladarka.py")))
        self.assertEqual(len({g.cel for g in grupy}), liczba_modulow)
        for grupa in grupy:
            modul = grupa.cel.removeprefix("testy.")
            liczba = rownolegle.PROCESY_PRZEGLADARKI.get(modul, 1)
            with self.subTest(grupa.nazwa):
                self.assertEqual(sum(1 for g in grupy if g.cel == grupa.cel), liczba)
