"""Usługa próbna testu e2e: asystent ma uruchamiać testowany kod, a nie program zainstalowany na produkcji."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic.ustawienia import wczytaj
from testy.e2e import usluga_probna


class TestUstawienStaging(unittest.TestCase):
    def test_asystent_probny_uruchamia_kod_z_katalogu_wersji_i_miejsce_z_ustawien(self) -> None:
        wynik = usluga_probna.ustawienia_asystenta_probnego({"wlaczony": True, "program": ["/usr/local/sbin/danaco-diagnostic"], "miejsce": "diagnostic/asystent"}, Path("/tmp/probny"))
        self.assertEqual(wynik["program"][:3], ["/usr/bin/env", f"PYTHONPATH={usluga_probna.KATALOG_APLIKACJI}", "PYTHONDONTWRITEBYTECODE=1"])
        self.assertNotIn("/usr/local/sbin/danaco-diagnostic", wynik["program"])
        self.assertEqual(wynik["program"][-2:], ["-m", "danaco_diagnostic"])
        self.assertEqual(wynik["miejsce"], "diagnostic/asystent")
        self.assertEqual(wynik["katalog_roboczy"], "/tmp/probny/asystent")
        self.assertTrue(wynik["wlaczony"])

    def test_usluga_probna_sama_wydaje_polecenia_gdy_produkcja_tego_serwera_tylko_odczytuje(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            produkcja = Path(tmp) / "produkcja.json"
            produkcja.write_text(json.dumps({"serwer": "danaco-nexus", "wyjscie": "/danaco-nexus/danaco-services/danaco-diagnostic", "serwer_akcji": "danaco-server",
                                             "sasiedzi": [{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "danaco-official"}]}), encoding="utf-8")
            with mock.patch.object(usluga_probna, "USTAWIENIA_PRODUKCYJNE", produkcja):
                plik = usluga_probna.przygotuj(Path(tmp) / "probny", 19195)
            dane = json.loads(plik.read_text(encoding="utf-8"))
            self.assertEqual((dane["serwer"], dane["serwer_akcji"]), ("danaco-nexus", "danaco-nexus"))
            self.assertEqual(dane["port"], 19195)
            self.assertEqual(json.loads(produkcja.read_text(encoding="utf-8"))["serwer_akcji"], "danaco-server")

    def test_dziennik_akcji_probnej_uslugi_zostaje_w_jej_katalogu_roboczym(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            produkcja = Path(tmp) / "produkcja.json"
            produkcja.write_text(json.dumps({"serwer": "danaco-nexus", "wyjscie": "/danaco-nexus/danaco-services/danaco-diagnostic",
                                             "katalog_logow": "/danaco-nexus/danaco-services/logs/danaco-diagnostic/production",
                                             "sasiedzi": [{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "danaco-official"}]}), encoding="utf-8")
            with mock.patch.object(usluga_probna, "USTAWIENIA_PRODUKCYJNE", produkcja):
                plik = usluga_probna.przygotuj(Path(tmp) / "probny", 19195)
            ustawienia = wczytaj(plik)
            self.assertEqual(ustawienia.katalog_logow, Path(tmp) / "probny" / "wyjscie" / "logs")
            self.assertEqual(json.loads(produkcja.read_text(encoding="utf-8"))["katalog_logow"], "/danaco-nexus/danaco-services/logs/danaco-diagnostic/production")

    def test_kopia_testowa_nie_dostaje_dziennika_akcji_produkcji_z_pliku_startowego(self) -> None:
        """Instalator wpisuje `katalog_logow` do ustawień produkcji; test sprzed instalacji nie może go przejąć z pliku startowego (zapis utworzyłby katalog produkcji)."""
        with tempfile.TemporaryDirectory() as tmp:
            produkcja = Path(tmp) / "produkcja.json"
            produkcja.write_text(json.dumps({"serwer": "danaco-nexus", "wyjscie": "/danaco-nexus/danaco-diagnostic"}), encoding="utf-8")
            with mock.patch.object(usluga_probna, "USTAWIENIA_PRODUKCYJNE", produkcja):
                dane = usluga_probna.ustawienia_wersji()
        self.assertNotIn("katalog_logow", dane)
        self.assertIn("sasiedzi", dane)


if __name__ == "__main__":
    unittest.main()
