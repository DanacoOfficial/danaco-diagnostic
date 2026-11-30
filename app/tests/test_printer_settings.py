# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Sekcja `printer` ustawień: wartości domyślne, walidacja, wpis w `settings.py`, odczyt sekretu i katalog danych modułu."""

from pathlib import Path

from danaco_diagnostic import printer_settings
from danaco_diagnostic.printer_settings import PrinterSettings, PrinterSettingsError
from danaco_diagnostic.settings import BladUstawien

from .base import PrzypadekZKatalogiem, ustawienia_probne


class TestSekcjiPrinter(PrzypadekZKatalogiem):
    def test_brak_sekcji_wylacza_modul(self) -> None:
        self.assertIsNone(printer_settings.from_dict(None))
        self.assertIsNone(ustawienia_probne(self.katalog).printer)

    def test_wartosci_domyslne(self) -> None:
        s = printer_settings.from_dict({}, data_dir=self.katalog / "data")
        self.assertEqual((s.host, s.ews_port, s.ipp_port, s.host_header, s.poll_interval_s), ("10.77.0.10", 8080, 631, "192.168.137.102", 60))
        self.assertEqual((s.marker_alert_percent, s.paper_alert_percent, s.offline_alert_s, s.timeout_s), (15, 10, 600, 10.0))
        self.assertEqual(s.admin_password_file, Path("/etc/danaco/secrets/hp-printer/admin.password"))
        self.assertEqual((s.backup_unc, s.backup_unc_domain, s.backup_unc_user, s.backup_sftp_dir), ("\\\\192.168.137.1\\HPBackup", "DANACO-OFFICIAL", "hpbackup", "files"))
        self.assertEqual((s.ipp_url, s.printer_uri, s.ews_base), ("http://10.77.0.10:631/ipp/print", "ipp://192.168.137.102/ipp/print", "http://10.77.0.10:8080"))
        self.assertEqual(s.max_print_bytes, 50_000_000)
        self.assertEqual(s.data_dir, self.katalog / "data")

    def test_wpis_w_ustawieniach_uslugi_z_katalogiem_danych(self) -> None:
        u = ustawienia_probne(self.katalog, printer={"host": "10.77.0.11", "poll_interval_s": 120})
        self.assertIsInstance(u.printer, PrinterSettings)
        self.assertEqual((u.printer.host, u.printer.poll_interval_s, u.printer.data_dir), ("10.77.0.11", 120, u.katalog_danych))

    def test_niepoprawne_wartosci_zatrzymuja_wczytanie_ustawien(self) -> None:
        przypadki = [{"nieznane": 1}, {"ews_port": 0}, {"ews_port": True}, {"host": "300.1.1.1"}, {"host": ""}, {"admin_password_file": "wzgledna"},
                     {"poll_interval_s": 5}, {"marker_alert_percent": 101}, {"backup_unc": "C:\\HPBackup"}, {"backup_sftp_dir": "../x"},
                     {"forbidden_config_paths": ["bez-ukosnika"]}, {"enabled": "tak"}, {"ipp_path": "ipp/print"}, {"timeout_s": 0}]
        for dane in przypadki:
            with self.subTest(dane=dane), self.assertRaises(BladUstawien) as blad:
                ustawienia_probne(self.katalog, printer=dane)
            self.assertIn("printer", str(blad.exception))
        with self.assertRaises(BladUstawien):
            ustawienia_probne(self.katalog, printer=[])

    def test_strony_zablokowane_do_edycji(self) -> None:
        s = PrinterSettings()
        self.assertTrue(s.is_forbidden_config_path("/hp/device/ResetFactoryDefaults"))
        self.assertTrue(s.is_forbidden_config_path("&#47;hp&#47;device&#47;ResetFactoryDefaults&#47;Save"))
        self.assertTrue(s.is_forbidden_config_path("/TCP_PARAM.htm"))
        self.assertFalse(s.is_forbidden_config_path("/hp/device/DefaultPrintOptions/Index"))


class TestSekretowIKataloguDanych(PrzypadekZKatalogiem):
    def tearDown(self) -> None:
        printer_settings.configure(None)
        super().tearDown()

    def test_odczyt_sekretu_bez_konca_wiersza_i_bez_wartosci_w_bledach(self) -> None:
        plik = self.katalog / "haslo"
        plik.write_text("TajneHaslo123\r\n", encoding="utf-8")
        self.assertEqual(printer_settings.read_secret(plik), "TajneHaslo123")
        plik.write_text("\n", encoding="utf-8")
        with self.assertRaises(PrinterSettingsError) as pusty:
            printer_settings.read_secret(plik)
        with self.assertRaises(PrinterSettingsError) as brak:
            printer_settings.read_secret(self.katalog / "brak")
        plik.write_bytes(b"\xff\xfe")
        with self.assertRaises(PrinterSettingsError):
            printer_settings.read_secret(plik)
        self.assertIn("pusty", str(pusty.exception))
        self.assertNotIn("TajneHaslo123", str(pusty.exception) + str(brak.exception))

    def test_katalog_danych_modulu(self) -> None:
        s = PrinterSettings(data_dir=self.katalog / "data")
        sciezka = printer_settings.printer_data_path(s, "backups.json")
        self.assertEqual(sciezka, self.katalog / "data" / "printer" / "backups.json")
        self.assertTrue(sciezka.parent.is_dir())
        for zla in ("../x", "/etc/passwd", ""):
            with self.subTest(zla=zla), self.assertRaises(PrinterSettingsError):
                printer_settings.printer_data_path(s, zla)

    def test_load_daje_biezace_ustawienia_albo_blad_gdy_modul_wylaczony(self) -> None:
        with self.assertRaises(PrinterSettingsError):
            printer_settings.load()
        s = PrinterSettings(data_dir=self.katalog)
        printer_settings.configure(s)
        self.assertIs(printer_settings.load(), s)
        printer_settings.configure(PrinterSettings(enabled=False))
        with self.assertRaises(PrinterSettingsError):
            printer_settings.load()
