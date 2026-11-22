# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Monitor drukarki: stan z atrybutów IPP, alarmy D5, plik kontroli w formacie `kontrole_zewnetrzne`, historia próbek, brak łączności."""
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Monitor drukarki: stan z atrybutów IPP, alarmy progów tonera, bębna i papieru, plik kontroli w formacie `kontrole_zewnetrzne`, historia próbek, brak łączności."""

import json
import os
import threading
from typing import Any
from unittest import mock

from danaco_diagnostic import external_checks, printer_ipp, printer_settings, printer_status
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.context import unix_z_iso
from danaco_diagnostic.printer_ews import PrinterUnavailable
from danaco_diagnostic.printer_status import PrinterMonitor

from .mock_printer import SAMPLE_PRINTER_ATTRIBUTES, encode_ipp_response, printer_settings_for, start_ipp
from .base import LIMIT_AWARYJNY_S, PrzypadekZKatalogiem

START = 1_792_540_800.0


def sample_attributes(**zmiany: Any) -> dict[str, list[Any]]:
    """Atrybuty mocka po zakodowaniu i zdekodowaniu IPP (ten sam kształt, który daje klient)."""
    odpowiedz = printer_ipp.decode_response(encode_ipp_response(0, 1, [(printer_ipp.TAG_PRINTER, SAMPLE_PRINTER_ATTRIBUTES)]))
    atrybuty = dict(odpowiedz.group("printer"))
    atrybuty.update(zmiany)
    return atrybuty


class KlientProbny:
    def __init__(self, atrybuty: dict[str, list[Any]] | None, blad: Exception | None = None) -> None:
        self.atrybuty, self.blad, self.wywolania = atrybuty, blad, 0

    def __call__(self, _settings: Any) -> "KlientProbny":
        return self

    def get_attributes(self, names: list[str]) -> dict[str, list[Any]]:
        self.wywolania += 1
        if self.blad is not None:
            raise self.blad
        assert self.atrybuty is not None
        return self.atrybuty


class TestBudowyStanu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.settings = printer_settings_for(self.katalog)
        self.stan = printer_status.build_status(sample_attributes(), START)

    def test_stan_materialy_i_rodzaje(self) -> None:
        self.assertEqual((self.stan["online"], self.stan["state"], self.stan["state_reasons"]), (True, "idle", ["none"]))
        materialy = {m["name"]: m for m in self.stan["markers"]}
        self.assertEqual(len(materialy), 16)
        self.assertEqual({nazwa: m["kind"] for nazwa, m in materialy.items() if "Black" in nazwa or "Transfer" in nazwa or "Fuser" in nazwa}, {
            "Black Cartridge": "toner", "Black Drum": "drum", "Black Developer Unit": "developer", "Transfer Belt": "belt",
            "Transfer Cleaning Unit": "cleaning", "Fuser Kit": "fuser", "Transfer Rollers": "rollers"})
        self.assertEqual((materialy["Black Drum"]["level"], materialy["Black Cartridge"]["low_level"]), (5, 5))
        self.assertEqual(self.stan["printer"]["model"], "HP Color LaserJet Flow E87660")
        self.assertEqual(self.stan["counters"], {"pages_total": None})

    def test_podajniki_z_papierem_i_poziomem(self) -> None:
        podajniki = {p["id"]: p for p in self.stan["trays"]}
        self.assertEqual(list(podajniki), ["tray-1", "tray-2", "tray-3", "tray-4", "tray-5"])
        self.assertEqual(podajniki["tray-1"], {"id": "tray-1", "name": "Podajnik 1", "media": "iso_c5_162x229mm", "type": "envelope",
                                               "level_percent": None, "capacity": 100})
        self.assertEqual((podajniki["tray-2"]["media"], podajniki["tray-3"]["level_percent"], podajniki["tray-5"]["level_percent"]),
                         ("custom_tray-2_229x324mm", 5, 100))

    def test_alarmy_progow_d5(self) -> None:
        alarmy = printer_status.compute_alerts(self.stan, self.settings, None)
        self.assertEqual([a["id"] for a in alarmy], ["marker-low-black-drum", "paper-low-tray-3"])
        self.assertTrue(all(a["severity"] == "warning" for a in alarmy))
        self.assertIn("5% (próg 15%)", alarmy[0]["message"])
        self.assertIn("Podajnik 3: papier 5% (próg 10%)", alarmy[1]["message"])

    def test_bez_alarmu_dla_zespolow_innych_niz_toner_i_beben(self) -> None:
        nazwy = [a["id"] for a in printer_status.compute_alerts(self.stan, self.settings, None)]
        self.assertNotIn("marker-low-black-developer-unit", nazwy, "zespół wywołujący na 4% nie jest objęty progiem alarmu")

    def test_przyczyny_stanu_i_zatrzymanie(self) -> None:
        stan = printer_status.build_status(sample_attributes(**{"printer-state": [5], "printer-state-reasons": ["media-jam-error", "door-open-report"]}), START)
        alarmy = {a["id"]: a for a in printer_status.compute_alerts(stan, self.settings, None)}
        self.assertIn("state-stopped", alarmy)
        self.assertIn("zacięcie papieru", alarmy["state-media-jam-error"]["message"])
        self.assertIn("otwarte drzwiczki", alarmy["state-door-open-report"]["message"])

    def test_brak_lacznosci_dopiero_po_progu(self) -> None:
        self.assertEqual(printer_status.compute_alerts({}, self.settings, 599), [])
        alarm = printer_status.compute_alerts({}, self.settings, 600)
        self.assertEqual([(a["id"], a["severity"]) for a in alarm], [("offline", "warning")])
        self.assertIn("od 10 min", alarm[0]["message"])

    def test_dokument_kontroli_jest_czytelny_dla_diagnostic(self) -> None:
        alarmy = [{**a, "since": "2026-10-21T04:00:00Z"} for a in printer_status.compute_alerts(self.stan, self.settings, None)]
        sciezka = self.katalog / "printer.json"
        sciezka.write_text(json.dumps(printer_status.control_document(alarmy, START, self.settings, True)), encoding="utf-8")
        os.chmod(sciezka, 0o644)
        wynik = external_checks.wczytaj(sciezka, START + 60)
        self.assertIsNone(wynik["blad"])
        self.assertFalse(wynik["nieswieze"])
        self.assertEqual([(k["klucz"], k["stan"]) for k in wynik["kontrole"]], [("marker-low-black-drum", "uwaga"), ("paper-low-tray-3", "uwaga")])
        pusty = printer_status.control_document([], START, self.settings, True)
        self.assertEqual([(k["key"], k["state"]) for k in pusty["checks"]], [("printer", "ok")])


class PodstawaMonitora(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.wpisy: list[str] = []
        zalozenie = mock.patch("danaco_diagnostic.printer_status.dziennik", Dziennik(wyslij=lambda _p, tekst: self.wpisy.append(tekst)))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.addCleanup(printer_settings.configure, None)
        self.settings = printer_settings_for(self.katalog)
        self.czas = [START]
        self.klient = KlientProbny(sample_attributes())

    def monitor(self, settings: Any = None) -> PrinterMonitor:
        ustawienia = self.settings if settings is None else settings
        return PrinterMonitor(lambda: ustawienia, threading.Event(), clock=lambda: self.czas[0], client_factory=self.klient)

    def kontrola(self) -> dict[str, Any]:
        return json.loads((self.katalog / "data" / "checks" / "printer.json").read_text(encoding="utf-8"))


class TestMonitora(PodstawaMonitora):
    def test_odczyt_zapisuje_kontrole_historie_i_ustawienia_modulu(self) -> None:
        monitor = self.monitor()
        stan = monitor.poll_once()
        self.assertTrue(stan["online"])
        self.assertIs(printer_settings.load(), self.settings)
        kontrola = self.kontrola()
        self.assertEqual((kontrola["source"], kontrola["valid_s"]), ("printer", 600))
        self.assertEqual([k["key"] for k in kontrola["checks"]], ["marker-low-black-drum", "paper-low-tray-3"])
        self.assertEqual(oct((self.katalog / "data" / "checks" / "printer.json").stat().st_mode & 0o777), "0o644")
        self.assertEqual(monitor.history(24), [{"ts": "2026-10-21T00:00:00Z", "online": True, "state": "idle", "min_marker_level": 4}])

    def test_poczatek_alarmu_zostaje_miedzy_odczytami_i_po_ponownym_uruchomieniu(self) -> None:
        self.monitor().poll_once()
        self.czas[0] += 600
        stan = self.monitor().poll_once()
        self.assertEqual({a["id"]: a["since"] for a in stan["alerts"]}["marker-low-black-drum"], "2026-10-21T00:00:00Z")
        self.klient.atrybuty = sample_attributes(**{"marker-levels": [80] * 16})
        self.czas[0] += 60
        stan = self.monitor().poll_once()
        self.assertEqual([a["id"] for a in stan["alerts"]], ["paper-low-tray-3"])

    def test_brak_lacznosci_alarm_po_dziesieciu_minutach_z_ostatnim_stanem(self) -> None:
        monitor = self.monitor()
        monitor.poll_once()
        self.klient.blad = PrinterUnavailable("Komputer biurowy albo drukarka nie odpowiada (TimeoutError).")
        self.czas[0] += 60
        stan = monitor.poll_once()
        self.assertEqual((stan["online"], stan["alerts"], stan["offline_since"]), (False, [], "2026-10-21T00:01:00Z"))
        self.assertEqual(len(stan["markers"]), 16, "ostatni znany stan materiałów zostaje w odpowiedzi")
        self.assertEqual([k["state"] for k in self.kontrola()["checks"]], ["ok"])
        self.czas[0] += 600
        stan = monitor.poll_once()
        self.assertEqual([a["id"] for a in stan["alerts"]], ["offline"])
        self.assertEqual([(k["key"], k["state"]) for k in self.kontrola()["checks"]], [("offline", "warning")])
        self.klient.blad = None
        self.czas[0] += 60
        self.assertTrue(monitor.poll_once()["online"])
        self.assertEqual([s["online"] for s in monitor.history(1)], [True, False, False, True])

    def test_historia_filtr_godzin_i_przyciecie_starszych_niz_tydzien(self) -> None:
        monitor = self.monitor()
        monitor.poll_once()
        self.czas[0] += 8 * 86400
        for _ in range(printer_status.HISTORY_PRUNE_EVERY):
            monitor.poll_once()
        historia = (self.katalog / "data" / "printer" / printer_status.HISTORY_FILE).read_text(encoding="utf-8").splitlines()
        self.assertTrue(all(unix_z_iso(json.loads(w)["ts"]) >= START + 86400 for w in historia), "próbki starsze niż 7 dni usunięte")
        self.assertEqual(len(monitor.history(1)), printer_status.HISTORY_PRUNE_EVERY)

    def test_modul_wylaczony_nie_odpytuje(self) -> None:
        monitor = self.monitor(settings=None)
        monitor._settings_source = lambda: None
        self.assertIsNone(monitor.poll_once())
        self.assertFalse(monitor.enabled())
        self.assertEqual(self.klient.wywolania, 0)
        with self.assertRaises(printer_settings.PrinterSettingsError):
            printer_settings.load()

    def test_petla_konczy_sie_na_zatrzymanie_i_przezywa_blad(self) -> None:
        zatrzymanie = threading.Event()
        self.klient.blad = RuntimeError("nieoczekiwany")
        monitor = PrinterMonitor(lambda: self.settings, zatrzymanie, clock=lambda: self.czas[0], client_factory=self.klient)
        watek = threading.Thread(target=monitor.loop)
        watek.start()
        zatrzymanie.set()
        watek.join(LIMIT_AWARYJNY_S)
        self.assertFalse(watek.is_alive())
        self.assertTrue(any("printer-status" in w for w in self.wpisy))


class TestMonitoraNaMockuIpp(PodstawaMonitora):
    def test_pelny_przebieg_przez_klienta_ipp(self) -> None:
        ipp = start_ipp()
        self.addCleanup(ipp.close)
        monitor = PrinterMonitor(lambda: printer_settings_for(self.katalog, ipp_port=ipp.port), threading.Event(), clock=lambda: self.czas[0])
        stan = monitor.poll_once()
        self.assertEqual((stan["online"], len(stan["markers"]), len(stan["trays"])), (True, 16, 5))
        zadanie, _, _ = ipp.state.requests[-1]
        self.assertEqual(zadanie.group("operation")["requested-attributes"], printer_status.STATUS_ATTRIBUTES)
