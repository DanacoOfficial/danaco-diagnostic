import contextlib
import io
import threading
import time
import unittest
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


class TestGrupSekwencyjnych(unittest.TestCase):
    """Grupy z atrybutem `SEKWENCYJNA` (testy, których kontraktem jest czas) działają kolejno, dopiero po części równoległej."""

    def uruchom(self, grupy: list[rownolegle.Grupa], procesy: int = 4) -> tuple[list[str], int, bool]:
        kolejnosc: list[str] = []
        stan = {"aktywne": 0, "maks": 0}
        blokada = threading.Lock()

        def udawana(grupa: rownolegle.Grupa) -> rownolegle.Wynik:
            with blokada:
                kolejnosc.append(grupa.nazwa)
                stan["aktywne"] += 1
                stan["maks"] = max(stan["maks"], stan["aktywne"])
            time.sleep(0.05)
            with blokada:
                stan["aktywne"] -= 1
            return rownolegle.Wynik(grupa, 0, "Ran 1 test in 0.050s\n\nOK", 0.05)

        with mock.patch.object(rownolegle, "uruchom_grupe", udawana), contextlib.redirect_stdout(io.StringIO()):
            ok = rownolegle.uruchom(grupy, procesy, "Testy")
        return kolejnosc, stan["maks"], ok

    def test_sekwencyjne_dzialaja_po_rownoleglych_i_pojedynczo(self) -> None:
        grupy = [rownolegle.Grupa("a", "a"), rownolegle.Grupa("czas-1", "czas-1", sekwencyjna=True), rownolegle.Grupa("b", "b"),
                 rownolegle.Grupa("c", "c"), rownolegle.Grupa("czas-2", "czas-2", sekwencyjna=True), rownolegle.Grupa("d", "d")]
        kolejnosc, _, ok = self.uruchom(grupy)
        self.assertTrue(ok)
        self.assertEqual(sorted(kolejnosc[:4]), ["a", "b", "c", "d"])
        self.assertEqual(kolejnosc[4:], ["czas-1", "czas-2"])

    def test_same_sekwencyjne_nie_nakladaja_sie(self) -> None:
        grupy = [rownolegle.Grupa(f"czas-{n}", f"czas-{n}", sekwencyjna=True) for n in range(4)]
        _, maks, ok = self.uruchom(grupy, procesy=4)
        self.assertTrue(ok)
        self.assertEqual(maks, 1)

    def test_klasy_testow_czasu_sa_oznaczone(self) -> None:
        from . import test_first_page_time
        for klasa in (test_first_page_time.TestZimnegoSkladaniaStrony, test_first_page_time.TestPierwszejStronyUslugi):
            self.assertTrue(getattr(klasa, rownolegle.ATRYBUT_SEKWENCYJNY, False), klasa.__name__)
