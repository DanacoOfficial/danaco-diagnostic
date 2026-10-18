"""Kontrakt kodów błędów API: każdy kod z `serwer.STATUSY_BLEDOW` ma zamrożony status HTTP w `kontrakt/kody-bledow.json`.

Zmiana statusu, nowy kod albo usunięcie kodu wymaga zmiany pliku kontraktu w tym samym commicie (strona i dokumentacja opierają się na tej tabeli)."""

import json
import unittest
from http import HTTPStatus
from pathlib import Path

from danaco_diagnostic import serwer

PLIK_KONTRAKTU = Path(__file__).resolve().parent / "kontrakt" / "kody-bledow.json"


def _pary_bez_scalania(pary: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Zachowuje powtórzone klucze pliku JSON, które `json.loads` po cichu scaliłby do ostatniej wartości."""
    return pary


class TestKodowBledow(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pary = json.loads(PLIK_KONTRAKTU.read_text(encoding="utf-8"), object_pairs_hook=_pary_bez_scalania)
        cls.kontrakt = dict(cls.pary)

    def test_zaden_kod_nie_ma_dwu_statusow(self) -> None:
        kody = [kod for kod, _ in self.pary]
        self.assertEqual(sorted(k for k in set(kody) if kody.count(k) > 1), [])

    def test_kody_sa_posortowane(self) -> None:
        self.assertEqual([kod for kod, _ in self.pary], sorted(self.kontrakt))

    def test_statusy_to_nazwy_z_http_status(self) -> None:
        for kod, status in self.pary:
            with self.subTest(kod=kod):
                self.assertIn(status, HTTPStatus.__members__)

    def test_kontrakt_rowna_sie_tablicy_programu(self) -> None:
        program = {kod: status.name for kod, status in serwer.STATUSY_BLEDOW.items()}
        self.assertEqual(self.kontrakt, program, "Zmiana kodów błędów wymaga zmiany kontrakt/kody-bledow.json w tym samym commicie.")

    def test_blad_json_uzywa_statusu_z_kontraktu(self) -> None:
        for kod, status in self.pary:
            with self.subTest(kod=kod):
                self.assertEqual(serwer._blad_json(kod, "x")[0], HTTPStatus[status])


if __name__ == "__main__":
    unittest.main()
