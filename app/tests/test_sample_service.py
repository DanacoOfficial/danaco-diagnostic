# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Usługa próbna testu e2e: asystent ma uruchamiać testowany kod, a nie program zainstalowany na produkcji."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic.settings import wczytaj
from tests.e2e import sample_service as usluga_probna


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
                                             "sasiedzi": [{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "admin"}]}), encoding="utf-8")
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
                                             "sasiedzi": [{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "admin"}]}), encoding="utf-8")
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

    def test_kopia_wersji_na_drugim_serwerze_laczy_sie_kontem_testu_a_nie_kontem_z_poleceniem_wymuszonym(self) -> None:
        """Staging 19.10.2026: konto danaco-diagnostic-remote przepuszcza tylko nakładkę produkcji (danaco-remote-command), więc testowaną
        kopię z DANACO_E2E_ZDALNY uruchamia na drugim serwerze konto testu (właściciel katalogu roboczego), które ją tam zainstalowało."""
        with tempfile.TemporaryDirectory() as tmp:
            produkcja = Path(tmp) / "produkcja.json"
            produkcja.write_text(json.dumps({"serwer": "danaco-nexus", "wyjscie": "/danaco-nexus/danaco-services/danaco-diagnostic", "sasiedzi": [
                {"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "danaco-diagnostic-remote", "ssh_konfiguracja": "/etc/x/ssh_config"},
                {"serwer": "danaco-web", "adresy": [], "ssh": "danaco-web", "ssh_konto": "danaco-diagnostic-remote", "wylaczony": True}]}), encoding="utf-8")
            konto_testu = usluga_probna.pwd.getpwuid(os.getuid()).pw_name
            with mock.patch.object(usluga_probna, "USTAWIENIA_PRODUKCYJNE", produkcja):
                with mock.patch.dict(os.environ, {"DANACO_E2E_ZDALNY": "/tmp/danaco-staging-x"}):
                    zdalnie = {s["serwer"]: s for s in json.loads(usluga_probna.przygotuj(Path(tmp) / "zdalnie", 19196).read_text(encoding="utf-8"))["sasiedzi"]}
                with mock.patch.dict(os.environ, {}, clear=False):
                    os.environ.pop("DANACO_E2E_ZDALNY", None)
                    lokalnie = {s["serwer"]: s for s in json.loads(usluga_probna.przygotuj(Path(tmp) / "lokalnie", 19197).read_text(encoding="utf-8"))["sasiedzi"]}
            self.assertEqual(zdalnie["danaco-server"]["ssh_konto"], konto_testu)
            self.assertNotIn("ssh_konfiguracja", zdalnie["danaco-server"])
            self.assertEqual(zdalnie["danaco-server"]["ssh"], "danaco-server")
            self.assertEqual(zdalnie["danaco-web"]["ssh_konto"], "danaco-diagnostic-remote")
            self.assertEqual((lokalnie["danaco-server"]["ssh_konto"], lokalnie["danaco-server"]["ssh_konfiguracja"]), ("danaco-diagnostic-remote", "/etc/x/ssh_config"))
            ustawienia = wczytaj(Path(tmp) / "zdalnie" / "settings.json")
            # Produkcja bez konta dodawania serwerów (dodawanie wyłączone): próba dodaje serwer kontem testu, żeby sprawdzić przebieg ssh.
            self.assertEqual(ustawienia.konto_dodawania_serwerow, konto_testu)

    def test_konto_dodawania_serwerow_z_produkcji_zostaje(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            produkcja = Path(tmp) / "produkcja.json"
            produkcja.write_text(json.dumps({"serwer": "danaco-nexus", "wyjscie": "/danaco-nexus/danaco-services/danaco-diagnostic",
                                             "konto_dodawania_serwerow": "danaco-official"}), encoding="utf-8")
            with mock.patch.object(usluga_probna, "USTAWIENIA_PRODUKCYJNE", produkcja):
                plik = usluga_probna.przygotuj(Path(tmp) / "probny", 19198)
            self.assertEqual(wczytaj(plik).konto_dodawania_serwerow, "danaco-official")


if __name__ == "__main__":
    unittest.main()
