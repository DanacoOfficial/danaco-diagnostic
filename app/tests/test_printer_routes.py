# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy `/api/printer/*` przez prawdziwy serwer HTTP usługi: sesja, stan 200 i 503, historia, moduł wyłączony, druk bez łączności, błędy parametrów."""

import threading

from danaco_diagnostic import printer_print, printer_settings
from danaco_diagnostic.printer_ews import PrinterUnavailable
from danaco_diagnostic.printer_status import PrinterMonitor

from .mock_printer import printer_settings_for
from .test_printer_status import START, KlientProbny, sample_attributes
from .test_server import PodstawaSerwera

ODCZYTY_DRUKU = ("/api/printer/presets", "/api/printer/jobs?id=5")
ODCZYTY_POZOSTALE = ("/api/printer/backups", "/api/printer/backups/status", "/api/printer/restore-checklist", "/api/printer/config/groups", "/api/printer/config/page?path=/hp/device/DefaultPrintOptions/Index", "/api/printer/config/history",
               "/api/printer/password/status")


class PodstawaTrasDrukarki(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.addCleanup(printer_settings.configure, None)
        printer_print.reset_support_cache()
        self.addCleanup(printer_print.reset_support_cache)
        self.czas = [START]
        self.klient = KlientProbny(sample_attributes())
        self.ustawienia_drukarki = printer_settings_for(self.katalog)
        self.usluga.printer = PrinterMonitor(lambda: self.ustawienia_drukarki, threading.Event(), clock=lambda: self.czas[0], client_factory=self.klient)
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}


class TestTrasDrukarki(PodstawaTrasDrukarki):
    def test_kazda_trasa_wymaga_sesji(self) -> None:
        for sciezka in ("/api/printer/status", "/api/printer/status/history", *ODCZYTY_DRUKU, *ODCZYTY_POZOSTALE):
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("GET", sciezka, naglowki={"Origin": "null"})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("POST", "/api/printer/print/validate", {"file_id": "a", "preset": "a4-duplex"}, {"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.assertEqual(self.klient.wywolania, 0)

    def test_stan_z_odczytem_na_zadanie_i_z_pamieci(self) -> None:
        status, _, dane = self.json("GET", "/api/printer/status", naglowki=self.naglowki)
        self.assertEqual((status, dane["ok"], dane["online"], dane["state"]), (200, True, True, "idle"))
        self.assertEqual([a["id"] for a in dane["alerts"]], ["marker-low-black-drum", "paper-low-tray-3"])
        self.assertEqual({"name", "kind", "level", "low_level"} - set(dane["markers"][0]), set())
        self.assertEqual({"id", "name", "media", "type", "level_percent"} - set(dane["trays"][0]), set())
        self.json("GET", "/api/printer/status", naglowki=self.naglowki)
        self.assertEqual(self.klient.wywolania, 1, "świeży wynik monitora bez ponownego odczytu drukarki")
        self.czas[0] += 3 * 60
        self.json("GET", "/api/printer/status", naglowki=self.naglowki)
        self.assertEqual(self.klient.wywolania, 2)

    def test_brak_lacznosci_to_503_z_ostatnim_stanem(self) -> None:
        self.klient.blad = PrinterUnavailable("Komputer biurowy albo drukarka nie odpowiada (TimeoutError).")
        status, _, dane = self.json("GET", "/api/printer/status", naglowki=self.naglowki)
        self.assertEqual((status, dane["ok"], dane["error"], dane["kod"]), (503, False, "printer_unavailable", "printer_unavailable"))
        self.assertIn("nie odpowiada", dane["komunikat"])
        self.assertFalse(dane["status"]["online"])

    def test_historia_probek(self) -> None:
        self.json("GET", "/api/printer/status", naglowki=self.naglowki)
        status, _, dane = self.json("GET", "/api/printer/status/history?hours=24", naglowki=self.naglowki)
        self.assertEqual((status, dane["hours"], dane["samples"]), (200, 24, [{"ts": "2026-10-21T00:00:00Z", "online": True, "state": "idle",
                                                                             "min_marker_level": 4}]))
        for zle in ("0", "169", "x"):
            with self.subTest(zle=zle):
                status, _, dane = self.json("GET", f"/api/printer/status/history?hours={zle}", naglowki=self.naglowki)
                self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))

    def test_modul_wylaczony_to_503(self) -> None:
        self.ustawienia_drukarki = None
        for sciezka in ("/api/printer/status", "/api/printer/status/history"):
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("GET", sciezka, naglowki=self.naglowki)
                self.assertEqual((status, dane["error"]), (503, "printer_unavailable"))
                self.assertIn("nie jest włączony", dane["komunikat"])
        self.assertEqual(self.klient.wywolania, 0)

    def test_druk_bez_lacznosci_z_drukarka(self) -> None:
        status, _, dane = self.json("GET", "/api/printer/presets", naglowki=self.naglowki)
        self.assertEqual((status, len(dane["presets"])), (200, len(printer_print.PRESETS)))
        self.assertEqual({p["support_source"] for p in dane["presets"]}, {"snapshot"})
        status, _, dane = self.json("GET", "/api/printer/jobs?id=5", naglowki=self.naglowki)
        self.assertEqual((status, dane["error"]), (503, "printer_unavailable"))
        status, _, dane = self.json("POST", "/api/printer/print/validate", {"file_id": "plik-1", "preset": "a4-duplex", "copies": 1}, self.naglowki)
        self.assertEqual((status, dane["error"]), (400, "printer_form"))

    def test_odczyty_bez_drukarki_i_bledne_parametry(self) -> None:
        printer_settings.configure(self.ustawienia_drukarki)
        for sciezka in ("/api/printer/backups", "/api/printer/config/groups", "/api/printer/config/history", "/api/printer/password/status",
                        "/api/printer/restore-checklist"):
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("GET", sciezka, naglowki=self.naglowki)
                self.assertEqual((status, dane["ok"]), (200, True), dane)
        status, _, dane = self.json("GET", "/api/printer/config/page?path=/hp/device/DefaultPrintOptions/Index", naglowki=self.naglowki)
        self.assertEqual((status, dane["error"]), (503, "printer_unavailable"))
        status, _, dane = self.json("POST", "/api/printer/print/validate", {"file_id": "plik-1", "preset": "a4-duplex", "copies": 0}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))
        status, _, dane = self.json("GET", "/api/printer/config/page?path=bez-ukosnika", naglowki=self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))

    def test_metoda_niedozwolona(self) -> None:
        status, _, dane = self.json("POST", "/api/printer/status", {}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (405, "zla-metoda"))
