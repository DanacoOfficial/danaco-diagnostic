"""Wersja programu z pliku `app/WERSJA`, reeksport w pakiecie i stałe kontraktu."""

import unittest
from pathlib import Path
from unittest import mock

import danaco_diagnostic
from danaco_diagnostic.rdzen import wersja


class TestWersji(unittest.TestCase):
    def test_pakiet_reeksportuje_stale_rdzenia(self) -> None:
        self.assertIs(danaco_diagnostic.wersja_programu, wersja.wersja_programu)
        self.assertEqual((danaco_diagnostic.NAZWA_USLUGI, danaco_diagnostic.WERSJA_KONTRAKTU), (wersja.NAZWA_USLUGI, wersja.WERSJA_KONTRAKTU))
        self.assertEqual(danaco_diagnostic.WERSJA_KONTRAKTU, 1)

    def test_plik_wersji_lezy_w_katalogu_app_obok_pakietu(self) -> None:
        self.assertEqual(wersja.plik_wersji(), Path(danaco_diagnostic.__file__).resolve().parents[1] / "WERSJA")

    def test_wersja_z_pliku_albo_nieznana(self) -> None:
        with mock.patch.object(wersja, "plik_wersji", return_value=Path("/nie/ma/takiego/pliku")):
            self.assertEqual(wersja.wersja_programu(), "nieznana")
        plik = mock.Mock()
        plik.read_text.return_value = " abc1234 \n"
        with mock.patch.object(wersja, "plik_wersji", return_value=plik):
            self.assertEqual(wersja.wersja_programu(), "abc1234")
        plik.read_text.return_value = "\n"
        with mock.patch.object(wersja, "plik_wersji", return_value=plik):
            self.assertEqual(wersja.wersja_programu(), "nieznana")


if __name__ == "__main__":
    unittest.main()
