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
