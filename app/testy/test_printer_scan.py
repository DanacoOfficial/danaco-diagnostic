"""Skanowanie przez eSCL (mock skanera na localhost): możliwości i stan, ustawienia skanowania, zadanie z kolejnymi stronami, błędy 409 i 503,
magazyn skanów (indeks, sanityzacja nazw, retencja, limit miejsca, kosz), trasy `/api/printer/scan*` i akcje `printer.scan.*`."""

import dataclasses
import hashlib
import json
import os
import stat
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ElementTree
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import akcje, printer_actions, printer_backup, printer_scan, printer_settings, printer_tasks
from danaco_diagnostic.dziennik import Dziennik
from danaco_diagnostic.printer_ews import PrinterUnavailable
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .mock_escl import JOB_ID, EsclState, jpeg_page, pdf_page, start_escl
from danaco_diagnostic.printer_status import PrinterMonitor

from .mock_printer import PRINTER_HOST, printer_settings_for
from .test_printer_actions import Kontekst, Ustawienia, inline_spawn
from .test_printer_routes import PodstawaTrasDrukarki
from .test_printer_status import START, KlientProbny, sample_attributes

NOW = datetime(2026, 10, 21, 8, 0, 0, tzinfo=timezone.utc)
FIRST_NAME = "scan-20261021-080000-001.pdf"
SECOND_NAME = "scan-20261021-080000-002.pdf"
PWG = "{http://www.pwg.org/schemas/2010/12/sm}"
SCAN = "{http://schemas.hp.com/imaging/escl/2011/05/03}"


class PodstawaSkanowania(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.katalog = Path(temp.name)
        self.escl = start_escl()
        self.addCleanup(self.escl.close)
        self.state: EsclState = self.escl.state
        self.settings = printer_settings_for(self.katalog, ews_port=self.escl.port)
        printer_settings.configure(self.settings)
        self.addCleanup(printer_settings.configure, None)
        self.pauses: list[float] = []
        for name, value in (("_sleep", self.pauses.append), ("_now", lambda: NOW)):
            patch = mock.patch.object(printer_scan, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def use(self, **changes: Any) -> None:
        self.settings = dataclasses.replace(self.settings, **changes)
        printer_settings.configure(self.settings)

    def calls(self, method: str) -> list[tuple[str, str, str, bytes]]:
        return [r for r in self.state.requests if r[0] == method]

    def scans_dir(self) -> Path:
        return self.settings.scans_dir

    def seed(self, *entries: tuple[str, int]) -> None:
        """Zapisane wcześniej skany: pliki o danym rozmiarze i wpisy w indeksie."""
        directory = printer_scan._scans_dir(self.settings)
        rows = []
        for name, size in entries:
            (directory / name).write_bytes(b"%PDF-" + b"x" * (size - 5))
            rows.append({"name": name, "created_at": "2026-01-01T00:00:00Z", "size": size, "sha256": "00" * 32, "format": "application/pdf",
                         "color_mode": "RGB24", "resolution_dpi": 300, "source": "platen", "duplex": False, "documents": 1, "job": name[5:20], "number": 1})
        printer_scan._write_index(self.settings, rows)

    def index_names(self) -> list[str]:
        return [e["name"] for e in printer_scan._read_index(self.settings)]


class TestMozliwosciIStanu(PodstawaSkanowania):
    def test_mozliwosci_z_odczytu_prawdziwej_drukarki(self) -> None:
        caps = printer_scan.capabilities()
        self.assertEqual((caps["version"], caps["model"]), ("2.9", "HP Color LaserJet Flow E87660"))
        self.assertEqual((caps["sources"], caps["duplex"], caps["feeder_capacity"]), (["platen", "adf"], True, 250))
        self.assertEqual(caps["color_modes"], ["RGB24", "Grayscale8", "BlackAndWhite1"])
        self.assertEqual(caps["document_formats"], ["image/jpeg", "application/pdf", "image/tiff"])
        self.assertEqual(caps["resolutions_dpi"], [75, 150, 200, 300, 400, 600])
        self.assertEqual(caps["max_area"], {"width": 3510, "height": 5160, "dpi": 300}, "największy obszar szyby, jak w odczycie drukarki")
        self.assertEqual((caps["inputs"]["platen"]["max_width"], caps["inputs"]["platen"]["max_height"]), (3510, 5160))
        self.assertEqual(caps["inputs"]["adf"]["intents"], ["Document", "TextAndGraphic", "Photo", "Preview"])
        self.assertIn("BusinessCard", caps["inputs"]["platen"]["intents"])
        self.assertNotIn("PROBNY-NUMER-SERYJNY", json.dumps(caps))
        self.assertEqual([(m, p, h) for m, p, h, _ in self.state.requests], [("GET", "/eSCL/ScannerCapabilities", PRINTER_HOST)])

    def test_mozliwosci_bez_podajnika(self) -> None:
        xml = (b'<?xml version="1.0"?><scan:ScannerCapabilities xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm" '
               b'xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03"><pwg:Version>2.0</pwg:Version><scan:Platen><scan:PlatenInputCaps>'
               b'<scan:MaxWidth>2550</scan:MaxWidth><scan:MaxHeight>3507</scan:MaxHeight><scan:SettingProfiles><scan:SettingProfile>'
               b'<scan:ColorModes><scan:ColorMode>Grayscale8</scan:ColorMode></scan:ColorModes><scan:DocumentFormats>'
               b'<pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat></scan:DocumentFormats><scan:SupportedResolutions><scan:ResolutionRange>'
               b'</scan:ResolutionRange><scan:XResolutionRange><scan:Min>100</scan:Min><scan:Max>600</scan:Max><scan:Step>1</scan:Step>'
               b'</scan:XResolutionRange></scan:SupportedResolutions></scan:SettingProfile></scan:SettingProfiles>'
               b'</scan:PlatenInputCaps></scan:Platen></scan:ScannerCapabilities>')
        caps = printer_scan.parse_capabilities(xml)
        self.assertEqual((caps["model"], caps["sources"], caps["duplex"], caps["resolutions_dpi"]), (None, ["platen"], False, []))
        self.assertEqual(caps["inputs"]["platen"]["resolution_range"], {"min": 100, "max": 600, "step": 1})
        self.assertEqual(caps["max_area"], {"width": 2550, "height": 3507, "dpi": 300})

    def test_niepoprawny_xml_i_obcy_dokument(self) -> None:
        for raw in (b"to nie xml", b"<inny/>"):
            with self.subTest(raw=raw), self.assertRaises(printer_scan.ScanError):
                printer_scan.parse_capabilities(raw)

    def test_stan_skanera(self) -> None:
        stan = printer_scan.status()
        self.assertEqual((stan["state"], stan["state_label"], stan["adf_state"], stan["adf_label"], stan["jobs"]),
                         ("Idle", "Gotowy", "ScannerAdfLoaded", "Dokumenty w podajniku", []))
        self.state.created, self.state.served, self.state.scanner_state = True, 1, "Processing"
        stan = printer_scan.status()
        self.assertEqual((stan["state_label"], stan["jobs"][0]["id"], stan["jobs"][0]["state_label"], stan["jobs"][0]["images_completed"]),
                         ("Skanuje", JOB_ID, "Zakończone", 1))
        self.assertEqual(stan["jobs"][0]["reasons"], ["JobCompletedSuccessfully"])

    def test_bledy_http_maja_komunikaty_po_polsku(self) -> None:
        przypadki = {409: (printer_scan.ScanBusy, "zajęty"), 503: (printer_scan.ScanUnavailable, "niedostępny"), 500: (printer_scan.ScanUnavailable, "błąd wewnętrzny"),
                     404: (printer_scan.ScanError, "nie udostępnia"), 403: (printer_scan.ScanError, "odmówił dostępu"), 400: (printer_scan.ScanError, "odrzucił żądanie")}
        for kod, (klasa, fragment) in przypadki.items():
            self.state.capabilities_status = kod
            with self.subTest(kod=kod), self.assertRaises(klasa) as blad:
                printer_scan.capabilities()
            self.assertIn(fragment, blad.exception.message)
            self.assertEqual(blad.exception.status, kod)

    def test_brak_lacznosci_to_niedostepna_drukarka(self) -> None:
        self.escl.close()
        with self.assertRaises(PrinterUnavailable) as blad:
            printer_scan.status()
        self.assertIn("nie odpowiada", blad.exception.message)

    def test_modul_wylaczony(self) -> None:
        printer_settings.configure(None)
        with self.assertRaises(printer_settings.PrinterSettingsError):
            printer_scan.capabilities()


class TestUstawienSkanowania(PodstawaSkanowania):
    def test_domyslne_i_aliasy_formatu(self) -> None:
        self.assertEqual(printer_scan.normalize_options(None), {**printer_scan.DEFAULT_OPTIONS, "intent": None, "area": None})
        opcje = printer_scan.normalize_options({"document_format": "JPEG", "resolution_dpi": 150, "source": "adf", "duplex": True, "color_mode": "Grayscale8"})
        self.assertEqual((opcje["document_format"], opcje["resolution_dpi"], opcje["source"], opcje["duplex"]), ("image/jpeg", 150, "adf", True))

    def test_niepoprawne_ustawienia(self) -> None:
        przypadki = [{"color_mode": "kolor"}, {"resolution_dpi": 50}, {"resolution_dpi": 2400}, {"resolution_dpi": True}, {"resolution_dpi": "300"},
                     {"document_format": "image/png"}, {"document_format": 5}, {"source": "tray"}, {"duplex": "tak"}, {"duplex": True},
                     {"intent": "Zdjecie"}, {"nieznane": 1}, {"area": {"width": 0, "height": 10}}, {"area": {"width": 10}}, {"area": {"width": 10, "height": 10, "z": 1}},
                     {"area": {"width": -1, "height": 10}}, [], "x"]
        for dane in przypadki:
            with self.subTest(dane=dane), self.assertRaises(printer_scan.ScanFormError):
                printer_scan.normalize_options(dane)

    def test_zgodnosc_z_mozliwosciami_skanera(self) -> None:
        caps = printer_scan.parse_capabilities(self.state.capabilities)
        wynik = printer_scan.resolve_options(printer_scan.normalize_options(None), caps)
        self.assertEqual((wynik["intent"], wynik["area"], wynik["use_ext_format"]), ("Document", {"x": 0, "y": 0, "width": 2480, "height": 3508}, True))
        zle = [{"resolution_dpi": 123}, {"intent": "BusinessCard", "source": "adf"}, {"area": {"width": 4000, "height": 100}}, {"area": {"width": 100, "height": 6000}}]
        for dane in zle:
            with self.subTest(dane=dane), self.assertRaises(printer_scan.ScanFormError):
                printer_scan.resolve_options(printer_scan.normalize_options(dane), caps)
        with self.assertRaises(printer_scan.ScanFormError) as jpeg:
            printer_scan.resolve_options(printer_scan.normalize_options({"color_mode": "BlackAndWhite1", "document_format": "jpeg"}), caps)
        self.assertIn("JPEG nie obsługuje trybu czarno-białego", jpeg.exception.message)
        for dobre in ({"color_mode": "BlackAndWhite1", "document_format": "pdf"}, {"color_mode": "BlackAndWhite1", "document_format": "tiff"},
                      {"color_mode": "Grayscale8", "document_format": "jpeg"}):
            printer_scan.resolve_options(printer_scan.normalize_options(dobre), caps)
        bez_podajnika = {**caps, "sources": ["platen"], "inputs": {"platen": caps["inputs"]["platen"]}, "duplex": False}
        with self.assertRaises(printer_scan.ScanFormError) as blad:
            printer_scan.resolve_options(printer_scan.normalize_options({"source": "adf"}), bez_podajnika)
        self.assertIn("nie ma źródła", blad.exception.message)
        with self.assertRaises(printer_scan.ScanFormError):
            printer_scan.resolve_options(printer_scan.normalize_options({"source": "adf", "duplex": True}), bez_podajnika)

    def test_xml_zadania(self) -> None:
        caps = printer_scan.parse_capabilities(self.state.capabilities)
        opcje = {"color_mode": "Grayscale8", "resolution_dpi": 200, "document_format": "image/tiff", "source": "adf", "duplex": True}
        xml = printer_scan.build_scan_settings(printer_scan.resolve_options(printer_scan.normalize_options(opcje), caps))
        root = ElementTree.fromstring(xml)
        tekst = {e.tag.rsplit("}", 1)[-1]: e.text for e in root.iter() if e.text and e.text.strip()}
        self.assertEqual((root.tag, root.find(PWG + "Version").text), (SCAN + "ScanSettings", "2.0"))
        self.assertEqual({k: tekst[k] for k in ("Intent", "InputSource", "ColorMode", "XResolution", "YResolution", "DocumentFormat", "DocumentFormatExt", "Duplex")},
                         {"Intent": "Document", "InputSource": "Feeder", "ColorMode": "Grayscale8", "XResolution": "200", "YResolution": "200",
                          "DocumentFormat": "image/tiff", "DocumentFormatExt": "image/tiff", "Duplex": "true"})
        self.assertEqual({k: tekst[k] for k in ("ContentRegionUnits", "XOffset", "YOffset", "Width", "Height")},
                         {"ContentRegionUnits": "escl:ThreeHundredthsOfInches", "XOffset": "0", "YOffset": "0", "Width": "2480", "Height": "3508"})
        platen = printer_scan.build_scan_settings(printer_scan.resolve_options(printer_scan.normalize_options(None), caps))
        self.assertIn(b"<pwg:InputSource>Platen</pwg:InputSource>", platen)
        self.assertNotIn(b"Duplex", platen)


class TestSkanowania(PodstawaSkanowania):
    def test_dwie_strony_pdf_do_magazynu(self) -> None:
        wynik = printer_scan.scan({"source": "adf", "resolution_dpi": 200, "color_mode": "Grayscale8"}, "danaco-official@10.77.0.2")
        self.assertEqual((wynik["job"], wynik["count"], wynik["job_state"], wynik["warnings"], wynik["removed_by_retention"]), ("20261021-080000", 2, "Completed", [], []))
        self.assertEqual(sorted(p.name for p in self.scans_dir().iterdir()), [FIRST_NAME, SECOND_NAME])
        self.assertEqual((self.scans_dir() / FIRST_NAME).read_bytes(), pdf_page(1))
        self.assertEqual((self.scans_dir() / SECOND_NAME).read_bytes(), pdf_page(2))
        self.assertEqual(stat.S_IMODE(self.scans_dir().stat().st_mode), 0o700)
        self.assertEqual({stat.S_IMODE(p.stat().st_mode) for p in self.scans_dir().iterdir()}, {0o600})
        wpis = wynik["documents"][1]
        self.assertEqual((wpis["name"], wpis["size"], wpis["sha256"], wpis["format"]), (SECOND_NAME, len(pdf_page(2)), hashlib.sha256(pdf_page(2)).hexdigest(), "application/pdf"))
        self.assertEqual((wpis["color_mode"], wpis["resolution_dpi"], wpis["source"], wpis["duplex"], wpis["documents"], wpis["number"], wpis["actor"]),
                         ("Grayscale8", 200, "adf", False, 2, 2, "danaco-official@10.77.0.2"))
        self.assertEqual((wpis["created_at"], wpis["job"]), ("2026-10-21T08:00:00Z", "20261021-080000"))
        zapisany = json.loads((self.settings.data_dir / "printer" / "scans.json").read_text(encoding="utf-8"))
        self.assertEqual([e["name"] for e in zapisany["scans"]], [SECOND_NAME, FIRST_NAME])
        self.assertEqual(stat.S_IMODE((self.settings.data_dir / "printer" / "scans.json").stat().st_mode), 0o600)

    def test_zadanie_idzie_przez_host_drukarki_i_pomija_obcy_adres_z_location(self) -> None:
        self.state.location = f"http://169.254.9.9/eSCL/ScanJobs/{JOB_ID}"
        printer_scan.scan({}, "x")
        self.assertEqual({h for _, _, h, _ in self.state.requests}, {PRINTER_HOST})
        sciezki = [(m, p) for m, p, _, _ in self.state.requests]
        self.assertEqual(sciezki, [("GET", "/eSCL/ScannerCapabilities"), ("POST", "/eSCL/ScanJobs"), ("GET", f"/eSCL/ScanJobs/{JOB_ID}/NextDocument"),
                                   ("GET", f"/eSCL/ScanJobs/{JOB_ID}/NextDocument"), ("GET", f"/eSCL/ScanJobs/{JOB_ID}/NextDocument"), ("GET", "/eSCL/ScannerStatus")])
        cialo = self.calls("POST")[0][3]
        self.assertIn(b"<scan:ColorMode>RGB24</scan:ColorMode>", cialo)
        self.assertIn(b"<pwg:InputSource>Platen</pwg:InputSource>", cialo)

    def test_zle_adresy_zadania_sa_odrzucane(self) -> None:
        for location in ("/inne/sciezka", "http://x/eSCL/ScanJobs/", "http://x/eSCL/ScanJobs/../ScannerStatus", "http://x/eSCL/ScanJobs/..", "http://x/eSCL/ScanJobs/a b"):
            self.state.location = location
            with self.subTest(location=location), self.assertRaises(printer_scan.ScanError) as blad:
                printer_scan.scan({}, "x")
            self.assertIn("nagłówek Location", blad.exception.message)
        self.assertEqual(self.calls("GET")[-1][1], "/eSCL/ScannerCapabilities")
        self.assertEqual(os.listdir(self.scans_dir()), [])

    def test_strony_jpeg_z_rozszerzeniem_jpg(self) -> None:
        self.state.documents = [jpeg_page(1), jpeg_page(2), jpeg_page(3)]
        wynik = printer_scan.scan({"document_format": "jpeg", "source": "adf", "duplex": True}, "x")
        self.assertEqual([d["name"] for d in wynik["documents"]], [f"scan-20261021-080000-00{n}.jpg" for n in (1, 2, 3)])
        self.assertEqual({d["format"] for d in wynik["documents"]}, {"image/jpeg"})
        self.assertTrue(all(d["duplex"] is True and d["documents"] == 3 for d in wynik["documents"]))
        self.assertIn(b"<scan:Duplex>true</scan:Duplex>", self.calls("POST")[0][3])

    def test_nazwa_wynika_z_zawartosci_a_nie_z_zadanego_formatu(self) -> None:
        self.state.documents = [b"II*\x00" + b"tiff"]
        wynik = printer_scan.scan({"document_format": "pdf"}, "x")
        self.assertEqual(wynik["documents"][0]["name"], "scan-20261021-080000-001.tiff")
        self.assertEqual(wynik["documents"][0]["format"], "image/tiff")

    def test_nieznany_format_dokumentu(self) -> None:
        self.state.documents = [b"GIF89a"]
        with self.assertRaises(printer_scan.ScanError) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("nieznanym formacie", blad.exception.message)
        self.assertEqual((os.listdir(self.scans_dir()), self.index_names(), self.state.canceled), ([], [], True))

    def test_dokument_ponad_limit(self) -> None:
        with mock.patch.object(printer_scan, "MAX_DOCUMENT_BYTES", 10), self.assertRaises(printer_scan.ScanError) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("przekracza limit", blad.exception.message)
        self.assertEqual(os.listdir(self.scans_dir()), [])

    def test_kolejna_nazwa_gdy_sekunda_zajeta(self) -> None:
        printer_scan.scan({}, "x")
        wynik = printer_scan.scan({}, "x")
        self.assertEqual(wynik["job"], "20261021-080001")
        self.assertEqual(len(os.listdir(self.scans_dir())), 4)
        self.assertEqual(self.index_names()[0], "scan-20261021-080001-002.pdf")

    def test_post_ma_osobny_limit_dluzszy_od_zwyklych_zapytan(self) -> None:
        """Skaner HP odpowiada 201 dopiero po zeskanowaniu strony: dłużej niż `timeout_s`, ale w granicach `scan_job_accept_timeout_s`."""
        self.state.post_delay_s = 2.6
        self.assertEqual(self.settings.timeout_s, 2.0)
        wynik = printer_scan.scan({}, "x")
        self.assertEqual(wynik["count"], 2)
        self.assertNotIn("/eSCL/ScannerStatus", [p for _, p, _, _ in self.state.requests[:3]], "bez odzyskiwania zadania")
        self.assertEqual(self.settings.scan_job_accept_timeout_s, 120)

    def test_brak_odpowiedzi_na_post_ale_zadanie_widoczne_w_statusie_konczy_sie_sukcesem(self) -> None:
        self.use(scan_job_accept_timeout_s=1)
        self.state.post_delay_s = 2.5
        wynik = printer_scan.scan({}, "x")
        self.assertEqual((wynik["count"], wynik["job_state"], self.state.canceled), (2, "Completed", False))
        sciezki = [(m, p) for m, p, _, _ in self.state.requests]
        self.assertEqual(sciezki[:4], [("GET", "/eSCL/ScannerCapabilities"), ("POST", "/eSCL/ScanJobs"), ("GET", "/eSCL/ScannerStatus"),
                                       ("GET", f"/eSCL/ScanJobs/{JOB_ID}/NextDocument")])
        self.assertEqual((self.scans_dir() / FIRST_NAME).read_bytes(), pdf_page(1))

    def test_brak_odpowiedzi_na_post_i_brak_zadania_w_statusie_to_blad(self) -> None:
        self.use(scan_job_accept_timeout_s=1)
        self.state.post_delay_s, self.state.post_creates_job = 2.5, False
        with self.assertRaises(printer_scan.PrinterUnavailable) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("nie odpowiada", blad.exception.message)
        self.assertIn("nie pokazuje też nowego zadania", blad.exception.message)
        self.assertEqual((os.listdir(self.scans_dir()), self.index_names()), ([], []))

    def test_stare_zadanie_w_statusie_nie_jest_przejmowane(self) -> None:
        self.use(scan_job_accept_timeout_s=1)
        self.state.post_delay_s, self.state.job_age_s = 2.5, 300
        with self.assertRaises(printer_scan.PrinterUnavailable) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("nie pokazuje też nowego zadania", blad.exception.message)
        self.assertEqual(self.index_names(), [])

    def test_zadanie_w_nieodpowiednim_stanie_w_statusie_nie_jest_przejmowane(self) -> None:
        self.use(scan_job_accept_timeout_s=1)
        self.state.post_delay_s, self.state.job_state = 2.5, "Aborted"
        with self.assertRaises(printer_scan.PrinterUnavailable):
            printer_scan.scan({}, "x")

    def test_odpowiedz_503_na_post_nie_uruchamia_odzyskiwania(self) -> None:
        self.state.create_status = 503
        with self.assertRaises(printer_scan.ScanUnavailable):
            printer_scan.scan({}, "x")
        self.assertNotIn("/eSCL/ScannerStatus", [p for _, p, _, _ in self.state.requests])

    def test_zajety_skaner_409_przy_tworzeniu_zadania(self) -> None:
        self.state.create_status = 409
        with self.assertRaises(printer_scan.ScanBusy) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("Skaner jest zajęty", blad.exception.message)
        self.assertEqual((os.listdir(self.scans_dir()), self.index_names()), ([], []))

    def test_niedostepny_skaner_503_przy_tworzeniu_zadania(self) -> None:
        self.state.create_status = 503
        with self.assertRaises(printer_scan.ScanUnavailable) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("chwilowo niedostępny", blad.exception.message)

    def test_dokument_jeszcze_nie_gotowy_503_z_ponowieniem(self) -> None:
        self.state.not_ready_replies = 2
        wynik = printer_scan.scan({}, "x")
        self.assertEqual((wynik["count"], self.pauses), (2, [1, 1]))

    def test_skaner_nie_oddaje_dokumentu_w_czasie(self) -> None:
        self.state.not_ready_replies = 10_000
        zegar = iter(range(0, 100_000, 400))
        with mock.patch.object(printer_scan, "_monotonic", lambda: next(zegar)), self.assertRaises(printer_scan.ScanTimeout) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("przekroczyło limit czasu 600 s", blad.exception.message)
        self.assertIn("zadanie zostało anulowane", blad.exception.message)
        self.assertTrue(self.state.canceled)
        self.assertEqual(self.index_names(), [])

    def test_laczny_budzet_czasu_zadania_przy_wolnych_dokumentach(self) -> None:
        zegar = [0.0]
        prawdziwa = printer_scan._next_document

        def wolny_dokument(*argumenty: Any) -> Any:
            zegar[0] += 300.0
            return prawdziwa(*argumenty)

        self.state.documents = [pdf_page(n) for n in range(1, 6)]
        with mock.patch.object(printer_scan, "_monotonic", lambda: zegar[0]), mock.patch.object(printer_scan, "_next_document", wolny_dokument), \
             self.assertRaises(printer_scan.ScanTimeout) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("limit czasu 600 s", blad.exception.message)
        self.assertIn("Przed błędem zapisano dokumenty: 1", blad.exception.message)
        self.assertEqual((os.listdir(self.scans_dir()), self.state.canceled), ([FIRST_NAME], True))

    def test_budzet_czasu_z_ustawien(self) -> None:
        self.use(scan_job_timeout_s=60)
        self.state.not_ready_replies = 10_000
        zegar = iter(range(0, 100_000, 40))
        with mock.patch.object(printer_scan, "_monotonic", lambda: next(zegar)), self.assertRaises(printer_scan.ScanTimeout) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("limit czasu 60 s", blad.exception.message)

    def test_limit_miejsca_w_trakcie_zadania_przerywa_i_anuluje(self) -> None:
        self.state.documents = [b"%PDF-" + b"x" * 100, b"%PDF-" + b"y" * 100, b"%PDF-" + b"z" * 100]
        self.use(scan_quota_bytes=150)
        with self.assertRaises(printer_scan.ScanLimitExceeded) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("przekraczają limit miejsca 150 B", blad.exception.message)
        self.assertIn("Przed błędem zapisano dokumenty: 1", blad.exception.message)
        self.assertEqual((os.listdir(self.scans_dir()), self.index_names(), self.state.canceled, self.state.served), ([FIRST_NAME], [FIRST_NAME], True, 2))

    def test_brak_wolnego_miejsca_przed_zadaniem(self) -> None:
        with mock.patch.object(printer_scan, "_free_bytes", return_value=100 * 1024 * 1024), self.assertRaises(printer_scan.ScanLimitExceeded) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("100 MiB wolnego miejsca", blad.exception.message)
        self.assertIn("256 MiB", blad.exception.message)
        self.assertEqual([m for m, _, _, _ in self.state.requests], ["GET"], "zadanie nie powstało w skanerze")

    def test_brak_wolnego_miejsca_przed_kolejnym_dokumentem(self) -> None:
        wolne = iter([10 ** 10, 10 ** 10, 50 * 1024 * 1024])
        with mock.patch.object(printer_scan, "_free_bytes", lambda directory: next(wolne)), self.assertRaises(printer_scan.ScanLimitExceeded):
            printer_scan.scan({}, "x")
        self.assertEqual((os.listdir(self.scans_dir()), self.index_names(), self.state.canceled), ([FIRST_NAME], [FIRST_NAME], True))

    def test_brak_wolnego_miejsca_w_trakcie_dokumentu_usuwa_plik_czesciowy(self) -> None:
        wolne = iter([10 ** 10, 10 ** 10, 50 * 1024 * 1024])
        with mock.patch.object(printer_scan, "DISK_CHECK_BYTES", 1), mock.patch.object(printer_scan, "_free_bytes", lambda directory: next(wolne)), \
             self.assertRaises(printer_scan.ScanLimitExceeded):
            printer_scan.scan({}, "x")
        self.assertEqual((os.listdir(self.scans_dir()), self.index_names(), self.state.canceled), ([], [], True))

    def test_piecset_dokumentow_z_podajnika(self) -> None:
        self.assertEqual(printer_scan.MAX_DOCUMENTS, 500)
        self.state.documents = [pdf_page(n % 9) for n in range(500)]
        wynik = printer_scan.scan({"source": "adf", "document_format": "pdf"}, "x")
        self.assertEqual((wynik["count"], wynik["documents"][-1]["name"], wynik["documents"][-1]["documents"], wynik["warnings"]), (500, "scan-20261021-080000-500.pdf", 500, []))
        self.assertEqual(len(os.listdir(self.scans_dir())), 500)
        self.assertEqual(self.index_names()[0], "scan-20261021-080000-500.pdf")
        self.assertFalse(self.state.canceled)

    def test_blad_dopiero_po_przekroczeniu_limitu_dokumentow(self) -> None:
        self.state.documents = [pdf_page(n) for n in range(1, 5)]
        with mock.patch.object(printer_scan, "MAX_DOCUMENTS", 3), self.assertRaises(printer_scan.ScanLimitExceeded) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("więcej niż 3 dokumentów", blad.exception.message)
        self.assertIn("Przed błędem zapisano dokumenty: 3", blad.exception.message)
        self.assertEqual((len(os.listdir(self.scans_dir())), self.state.canceled), (3, True))
        self.state.documents = [pdf_page(n) for n in range(1, 4)]
        with mock.patch.object(printer_scan, "MAX_DOCUMENTS", 3):
            self.assertEqual(printer_scan.scan({}, "x")["count"], 3)

    def test_katalog_skanow_od_razu_z_prawami_0700(self) -> None:
        with mock.patch.object(os, "chmod"):
            katalog = printer_scan._scans_dir(self.settings)
        self.assertEqual(stat.S_IMODE(katalog.stat().st_mode) & 0o777, 0o700)

    def test_brak_stron_to_blad_ze_stanem_zadania(self) -> None:
        self.state.documents = []
        self.state.job_state, self.state.job_reason = "Aborted", "NoPaper"
        with self.assertRaises(printer_scan.ScanError) as blad:
            printer_scan.scan({"source": "adf"}, "x")
        self.assertIn("nie zwrócił żadnej strony", blad.exception.message)
        self.assertIn("Przerwane", blad.exception.message)
        self.assertIn("NoPaper", blad.exception.message)
        self.assertEqual((os.listdir(self.scans_dir()), self.index_names(), self.state.canceled), ([], [], True))

    def test_blad_po_pierwszej_stronie_zachowuje_zapisane(self) -> None:
        self.state.fail_after = 1
        with self.assertRaises(printer_scan.ScanUnavailable) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("Przed błędem zapisano dokumenty: 1", blad.exception.message)
        self.assertEqual((os.listdir(self.scans_dir()), self.index_names(), self.state.canceled), ([FIRST_NAME], [FIRST_NAME], True))

    def test_ustawienia_niezgodne_ze_skanerem_nie_tworza_zadania(self) -> None:
        with self.assertRaises(printer_scan.ScanFormError):
            printer_scan.scan({"resolution_dpi": 123}, "x")
        self.assertEqual([m for m, _, _, _ in self.state.requests], ["GET"])

    def test_uszkodzony_indeks_wstrzymuje_skanowanie_przed_zadaniem(self) -> None:
        printer_scan._scans_dir(self.settings)
        (self.settings.data_dir / "printer" / "scans.json").write_text("{nie json", encoding="utf-8")
        with self.assertRaises(printer_scan.ScanError) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("nieczytelny", blad.exception.message)
        self.assertEqual(self.state.requests, [])

    def test_drugie_skanowanie_naraz(self) -> None:
        with printer_scan._scan_lock, self.assertRaises(printer_scan.ScanBusy):
            printer_scan.scan({}, "x")
        self.assertEqual(self.state.requests, [])


class TestMagazynuSkanow(PodstawaSkanowania):
    def test_sanityzacja_nazw(self) -> None:
        for dobra in (FIRST_NAME, "scan-20261021-080000-012.jpg", "scan-20261021-080000-001.tiff"):
            self.assertEqual(printer_scan.check_name(dobra), dobra)
        zle = ["../scan-20261021-080000-001.pdf", "/etc/passwd", "scan-20261021-080000-001.pdf/", "scan-20261021-080000-001.pdf\n", "scan-20261021-080000-1.pdf",
               "scan-20261021-080000-001.exe", ".scan-20261021-080000-001.pdf", "scan-20261021-080000-001.pdf.part", "scan-20261021-080000-001.PDF", "", None, 5,
               "scan-2026102-080000-01.pdf", "..", "scan-20261021-080000-001.pdf%00"]
        for nazwa in zle:
            with self.subTest(nazwa=nazwa), self.assertRaises(printer_scan.ScanNotFound):
                printer_scan.check_name(nazwa)

    def test_indeks_i_lista(self) -> None:
        self.assertEqual(printer_scan.list_scans()["scans"], [])
        printer_scan.scan({}, "x")
        lista = printer_scan.list_scans()
        self.assertEqual([s["name"] for s in lista["scans"]], [SECOND_NAME, FIRST_NAME])
        self.assertEqual(lista["usage"], {"count": 2, "bytes": len(pdf_page(1)) + len(pdf_page(2)), "quota_bytes": 2 * 1024 ** 3, "retention_days": 90,
                                          "dir": str(self.scans_dir())})
        (self.scans_dir() / FIRST_NAME).unlink()
        self.assertEqual([s["name"] for s in printer_scan.list_scans()["scans"]], [SECOND_NAME])
        self.assertEqual(printer_scan.get_scan(SECOND_NAME)["number"], 2)
        with self.assertRaises(printer_scan.ScanNotFound):
            printer_scan.get_scan("scan-20250101-000000-001.pdf")

    def test_otwarcie_pliku_sprawdza_indeks_rozmiar_i_dowiazania(self) -> None:
        printer_scan.scan({}, "x")
        with printer_scan.open_scan(FIRST_NAME)[0] as plik:
            self.assertEqual(plik.read(), pdf_page(1))
        (self.scans_dir() / FIRST_NAME).write_bytes(b"%PDF-inny rozmiar")
        with self.assertRaises(printer_scan.ScanNotFound):
            printer_scan.open_scan(FIRST_NAME)
        (self.scans_dir() / SECOND_NAME).unlink()
        (self.scans_dir() / SECOND_NAME).symlink_to(self.katalog / "admin.password")
        with self.assertRaises(printer_scan.ScanNotFound):
            printer_scan.open_scan(SECOND_NAME)

    def test_usuniecie_jest_trwale_bez_kosza(self) -> None:
        printer_scan.scan({}, "x")
        wynik = printer_scan.delete_scan(FIRST_NAME, "kto")
        self.assertEqual(wynik, {"name": FIRST_NAME, "actor": "kto"})
        self.assertEqual((os.listdir(self.scans_dir()), self.index_names()), ([SECOND_NAME], [SECOND_NAME]))
        self.assertFalse(hasattr(printer_scan, "TRASH_PROGRAM"), "konto usługi nie ma dostępu do kosza serwera, więc moduł go nie używa")
        for nazwa in (FIRST_NAME, "scan-20250101-000000-001.pdf", "../x"):
            with self.subTest(nazwa=nazwa), self.assertRaises(printer_scan.ScanNotFound):
                printer_scan.delete_scan(nazwa, "kto")

    def test_odmowa_usuniecia_pliku_zostawia_plik_i_wpis(self) -> None:
        printer_scan.scan({}, "x")
        odmowa = PermissionError(13, "Brak dostępu")
        with mock.patch.object(Path, "unlink", side_effect=odmowa), self.assertRaises(printer_scan.ScanError) as blad:
            printer_scan.delete_scan(FIRST_NAME, "kto")
        self.assertIn("Nie można usunąć pliku skanu", blad.exception.message)
        self.assertIn("Brak dostępu", blad.exception.message)
        self.assertEqual((sorted(os.listdir(self.scans_dir())), self.index_names()), ([FIRST_NAME, SECOND_NAME], [SECOND_NAME, FIRST_NAME]))

    def test_brak_pliku_przy_usuwaniu_nie_blokuje_wpisu(self) -> None:
        printer_scan.scan({}, "x")
        (self.scans_dir() / FIRST_NAME).unlink()
        printer_scan.delete_scan(FIRST_NAME, "kto")
        self.assertEqual(self.index_names(), [SECOND_NAME])

    def test_retencja_czasowa_przy_nowym_skanie(self) -> None:
        self.seed(("scan-20260601-100000-001.pdf", 100), ("scan-20260901-100000-001.pdf", 100), ("scan-20260725-100000-001.pdf", 100))
        wynik = printer_scan.scan({}, "x")
        self.assertEqual(wynik["removed_by_retention"], ["scan-20260601-100000-001.pdf"])
        self.assertEqual(self.index_names(), [SECOND_NAME, FIRST_NAME, "scan-20260901-100000-001.pdf", "scan-20260725-100000-001.pdf"])
        self.assertFalse((self.scans_dir() / "scan-20260601-100000-001.pdf").exists())
        self.use(scan_retention_days=30)
        self.assertEqual(printer_scan.cleanup()["removed"], ["scan-20260725-100000-001.pdf", "scan-20260901-100000-001.pdf"])
        self.assertEqual(self.index_names(), [SECOND_NAME, FIRST_NAME])

    def test_limit_miejsca_usuwa_najstarsze(self) -> None:
        self.seed(("scan-20260901-100000-001.pdf", 1000), ("scan-20260902-100000-001.pdf", 1000), ("scan-20260903-100000-001.pdf", 1000))
        limit = 2 * 1000 + len(pdf_page(1)) + len(pdf_page(2))
        self.use(scan_quota_bytes=limit)
        wynik = printer_scan.scan({}, "x")
        self.assertEqual(wynik["removed_by_retention"], ["scan-20260901-100000-001.pdf"])
        self.assertEqual(wynik["warnings"], [])
        self.assertEqual(self.index_names(), [SECOND_NAME, FIRST_NAME, "scan-20260903-100000-001.pdf", "scan-20260902-100000-001.pdf"])
        self.assertEqual(printer_scan.list_scans()["usage"]["bytes"], limit)

    def test_skany_chronione_ponad_limit_daja_ostrzezenie(self) -> None:
        """Ostrzeżenie zostaje na wypadek, gdy chronione (właśnie zapisane) wpisy same przekraczają limit; samo zadanie sprawdza limit już w pętli."""
        self.seed(("scan-20260901-100000-001.pdf", 1000))
        self.use(scan_quota_bytes=10)
        wpisy = printer_scan._read_index(self.settings)
        przetrwale, usuniete, ostrzezenia = printer_scan._retention(self.settings, wpisy, self.scans_dir(), {"scan-20260901-100000-001.pdf"})
        self.assertEqual(([e["name"] for e in przetrwale], usuniete), (["scan-20260901-100000-001.pdf"], []))
        self.assertIn("przekraczają limit", ostrzezenia[0])

    def test_retencja_usuwa_trwale_a_odmowa_zostawia_wpis(self) -> None:
        self.seed(("scan-20260601-100000-001.pdf", 100))
        with mock.patch.object(Path, "unlink", side_effect=PermissionError(13, "Brak dostępu")):
            wynik = printer_scan.cleanup()
        self.assertEqual(wynik["removed"], [])
        self.assertIn("Nie można usunąć pliku skanu", wynik["warnings"][0])
        self.assertEqual(self.index_names(), ["scan-20260601-100000-001.pdf"])
        self.assertEqual(printer_scan.cleanup()["removed"], ["scan-20260601-100000-001.pdf"])
        self.assertEqual((os.listdir(self.scans_dir()), self.index_names()), ([], []))

    def test_czyszczenie_bez_indeksu_niczego_nie_tworzy(self) -> None:
        wynik = printer_scan.cleanup()
        self.assertEqual((wynik["removed"], wynik["usage"]["count"]), ([], 0))
        self.assertFalse(self.settings.scans_dir.exists())

    def test_monitor_drukarki_wywoluje_czyszczenie_skanow_raz_na_dobe(self) -> None:
        self.seed(("scan-20260601-100000-001.pdf", 100))
        czas = [START]
        monitor = PrinterMonitor(lambda: self.settings, threading.Event(), clock=lambda: czas[0], client_factory=KlientProbny(sample_attributes()))
        with mock.patch.object(printer_scan, "cleanup", wraps=printer_scan.cleanup) as czyszczenie:
            monitor.poll_once()
            self.assertEqual((self.index_names(), czyszczenie.call_count), ([], 1))
            self.seed(("scan-20260601-100000-001.pdf", 100))
            czas[0] += 3600
            monitor.poll_once()
            self.assertEqual((self.index_names(), czyszczenie.call_count), (["scan-20260601-100000-001.pdf"], 1), "jeszcze nie minęła doba")
            czas[0] += 86400
            monitor.poll_once()
            self.assertEqual((self.index_names(), czyszczenie.call_count), ([], 2))

    def test_blad_czyszczenia_skanow_nie_zatrzymuje_monitora(self) -> None:
        monitor = PrinterMonitor(lambda: self.settings, threading.Event(), clock=lambda: START, client_factory=KlientProbny(sample_attributes()))
        with mock.patch.object(printer_scan, "cleanup", side_effect=printer_scan.ScanError("Indeks skanów jest uszkodzony.")):
            self.assertTrue(monitor.poll_once()["online"])

    def test_uszkodzony_indeks_nie_jest_nadpisywany(self) -> None:
        printer_scan._scans_dir(self.settings)
        sciezka = self.settings.data_dir / "printer" / "scans.json"
        for tresc in ("{nie json", json.dumps({"version": 1, "scans": [{"name": "../zly"}]}), json.dumps([])):
            sciezka.write_text(tresc, encoding="utf-8")
            with self.subTest(tresc=tresc), self.assertRaises(printer_scan.ScanError):
                printer_scan.list_scans()
            self.assertEqual(sciezka.read_text(encoding="utf-8"), tresc)

    def test_katalog_skanow_ma_prawa_0700_i_jest_poprawiany(self) -> None:
        directory = self.settings.scans_dir
        self.assertEqual(directory, self.settings.data_dir / "printer" / "scans")
        directory.mkdir(parents=True, mode=0o755)
        printer_scan.list_scans()
        printer_scan._write_index(self.settings, [])
        printer_scan.cleanup()
        self.assertEqual(stat.S_IMODE(directory.stat().st_mode) & 0o777, 0o700)


class TestUstawienSekcji(unittest.TestCase):
    def test_wartosci_domyslne_i_walidacja(self) -> None:
        s = printer_settings.from_dict({}, data_dir=Path("/srv/data"))
        self.assertEqual((s.scan_retention_days, s.scan_quota_bytes, s.scans_dir), (90, 2 * 1024 ** 3, Path("/srv/data/printer/scans")))
        self.assertEqual((s.scan_job_timeout_s, s.scan_job_accept_timeout_s), (600, 120))
        s = printer_settings.from_dict({"scan_retention_days": 7, "scan_quota_bytes": 5_000_000, "scan_job_timeout_s": 120, "scan_job_accept_timeout_s": 30})
        self.assertEqual((s.scan_retention_days, s.scan_quota_bytes, s.scan_job_timeout_s, s.scan_job_accept_timeout_s), (7, 5_000_000, 120, 30))
        for dane in ({"scan_job_accept_timeout_s": 14}, {"scan_job_accept_timeout_s": 601}, {"scan_job_accept_timeout_s": "120"},
                     {"scan_job_accept_timeout_s": True}, {"scan_job_accept_timeout_s": 15.5}):
            with self.subTest(dane=dane), self.assertRaises(printer_settings.PrinterSettingsError):
                printer_settings.from_dict(dane)
        for dane in ({"scan_retention_days": 0}, {"scan_retention_days": 4000}, {"scan_retention_days": "90"}, {"scan_retention_days": True},
                     {"scan_quota_bytes": 1000}, {"scan_quota_bytes": 1024 ** 5}, {"scan_quota_bytes": 1.5},
                     {"scan_job_timeout_s": 59}, {"scan_job_timeout_s": 3601}, {"scan_job_timeout_s": "600"}, {"scan_job_timeout_s": True},
                     {"scan_job_timeout_s": 60.5}):
            with self.subTest(dane=dane), self.assertRaises(printer_settings.PrinterSettingsError):
                printer_settings.from_dict(dane)


class PodstawaTrasSkanowania(PodstawaTrasDrukarki):
    def setUp(self) -> None:
        super().setUp()
        self.escl = start_escl()
        self.addCleanup(self.escl.close)
        self.state: EsclState = self.escl.state
        self.ustawienia_drukarki = printer_settings_for(self.katalog, ews_port=self.escl.port)
        printer_settings.configure(self.ustawienia_drukarki)
        printer_tasks.forget_cache()
        self.addCleanup(printer_tasks.forget_cache)
        for name, value in (("_sleep", lambda s: None), ("_now", lambda: NOW)):
            patch = mock.patch.object(printer_scan, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        dziennik_patch = mock.patch.object(printer_actions, "dziennik", Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t))))
        dziennik_patch.start()
        self.addCleanup(dziennik_patch.stop)

    def zaczekaj_na_zadanie(self, task_id: str) -> dict[str, Any]:
        for _ in range(500):
            stan = printer_tasks.get(self.ustawienia_drukarki, task_id)
            if stan["state"] != "running":
                return stan
            threading.Event().wait(0.01)
        self.fail("zadanie skanowania nie skończyło się w czasie")


class TestTrasSkanowania(PodstawaTrasSkanowania):
    TRASY = ("/api/printer/scan/capabilities", "/api/printer/scan/status", "/api/printer/scan/tasks", "/api/printer/scans", f"/api/printer/scans/{FIRST_NAME}")

    def test_kazda_trasa_wymaga_sesji(self) -> None:
        for sciezka in self.TRASY:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("GET", sciezka, naglowki={"Origin": "null"})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.assertEqual(self.state.requests, [])

    def test_mozliwosci_i_stan(self) -> None:
        status, _, dane = self.json("GET", "/api/printer/scan/capabilities", naglowki=self.naglowki)
        self.assertEqual((status, dane["ok"], dane["capabilities"]["sources"], dane["capabilities"]["resolutions_dpi"]), (200, True, ["platen", "adf"], [75, 150, 200, 300, 400, 600]))
        status, _, dane = self.json("GET", "/api/printer/scan/status", naglowki=self.naglowki)
        self.assertEqual((status, dane["scanner"]["state_label"], dane["running"], dane["tasks"]), (200, "Gotowy", None, []))

    def test_bledy_skanera_w_odpowiedziach(self) -> None:
        przypadki = {409: (409, "printer_scan_busy"), 503: (503, "printer_unavailable"), 404: (502, "printer_scan"), 400: (502, "printer_scan")}
        for kod, (http_status, error) in przypadki.items():
            self.state.capabilities_status = kod
            with self.subTest(kod=kod):
                status, _, dane = self.json("GET", "/api/printer/scan/capabilities", naglowki=self.naglowki)
                self.assertEqual((status, dane["ok"], dane["error"], dane["kod"]), (http_status, False, error, error))
                self.assertTrue(dane["komunikat"])

    def test_stan_skanera_niedostepny_zachowuje_zadania_w_tle(self) -> None:
        self.escl.close()
        status, _, dane = self.json("GET", "/api/printer/scan/status", naglowki=self.naglowki)
        self.assertEqual((status, dane["error"], dane["running"], dane["tasks"]), (503, "printer_unavailable", None, []))

    def test_modul_wylaczony_to_503(self) -> None:
        printer_settings.configure(None)
        for sciezka in self.TRASY:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("GET", sciezka, naglowki=self.naglowki)
                self.assertEqual((status, dane["error"]), (503, "printer_unavailable"))

    def test_lista_i_pobranie_pliku(self) -> None:
        status, _, dane = self.json("GET", "/api/printer/scans", naglowki=self.naglowki)
        self.assertEqual((status, dane["scans"], dane["usage"]["count"]), (200, [], 0))
        self.state.documents = [pdf_page(1), jpeg_page(2)]
        printer_scan.scan({"source": "adf"}, "x")
        status, _, dane = self.json("GET", "/api/printer/scans", naglowki=self.naglowki)
        self.assertEqual((status, [s["name"] for s in dane["scans"]], dane["usage"]["count"]), (200, ["scan-20261021-080000-002.jpg", FIRST_NAME], 2))
        status, naglowki, tresc = self.zapytanie("GET", f"/api/printer/scans/{FIRST_NAME}", naglowki=self.naglowki)
        self.assertEqual((status, tresc), (200, pdf_page(1)))
        self.assertEqual((naglowki["content-type"], naglowki["content-disposition"], naglowki["content-length"]),
                         ("application/pdf", f'attachment; filename="{FIRST_NAME}"', str(len(pdf_page(1)))))
        self.assertEqual((naglowki["x-content-type-options"], naglowki["cache-control"]), ("nosniff", "no-store"))
        status, naglowki, tresc = self.zapytanie("GET", "/api/printer/scans/scan-20261021-080000-002.jpg", naglowki=self.naglowki)
        self.assertEqual((status, tresc, naglowki["content-type"]), (200, jpeg_page(2), "image/jpeg"))

    def test_pobranie_nieistniejacego_i_niepoprawnej_nazwy(self) -> None:
        status, _, dane = self.json("GET", "/api/printer/scans/scan-20250101-000000-001.pdf", naglowki=self.naglowki)
        self.assertEqual((status, dane["error"]), (404, "printer_scan_not_found"))
        zle = ["..%2F..%2Fetc%2Fpasswd", "scan-20261021-080000-001.pdf%2F..", "x.pdf", "scan-20261021-080000-001.exe", "..", "", "a/b.pdf",
               "scan-20261021-080000-001.pdf/extra"]
        for nazwa in zle:
            with self.subTest(nazwa=nazwa):
                status, _, dane = self.json("GET", f"/api/printer/scans/{nazwa}", naglowki=self.naglowki)
                self.assertIn(status, (404, 405))
                self.assertFalse(dane["ok"])

    def test_pobranie_wymaga_pliku_z_indeksu(self) -> None:
        printer_scan._scans_dir(self.ustawienia_drukarki)
        (self.ustawienia_drukarki.scans_dir / FIRST_NAME).write_bytes(pdf_page(1))
        status, _, dane = self.json("GET", f"/api/printer/scans/{FIRST_NAME}", naglowki=self.naglowki)
        self.assertEqual((status, dane["error"]), (404, "printer_scan_not_found"))

    def test_metody_niedozwolone(self) -> None:
        status, _, dane = self.json("POST", "/api/printer/scans", {}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (405, "zla-metoda"))
        status, _, dane = self.json("POST", f"/api/printer/scans/{FIRST_NAME}", {}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (404, "nie-ma"))

    def test_stan_zadania_w_tle(self) -> None:
        status, _, dane = self.json("GET", "/api/printer/scan/tasks", naglowki=self.naglowki)
        self.assertEqual((status, dane["running"], dane["tasks"]), (200, None, []))
        with mock.patch.object(printer_tasks, "_spawn", lambda target, name: target()):
            zadanie = printer_tasks.start(self.ustawienia_drukarki, printer_actions.SCAN_START, printer_actions.SCAN_GROUP, "x", {}, lambda: {"count": 1})
        status, _, dane = self.json("GET", f"/api/printer/scan/tasks?id={zadanie['id']}", naglowki=self.naglowki)
        self.assertEqual((status, dane["task"]["state"], dane["task"]["result"]), (200, "succeeded", {"count": 1}))
        status, _, dane = self.json("GET", "/api/printer/scan/status", naglowki=self.naglowki)
        self.assertEqual([t["id"] for t in dane["tasks"]], [zadanie["id"]])
        status, _, dane = self.json("GET", "/api/printer/scan/tasks?id=nie-ma", naglowki=self.naglowki)
        self.assertEqual((status, dane["error"]), (400, "printer_form"))


class TestAkcjiSkanowania(PodstawaTrasSkanowania):
    def test_akcje_na_zamknietej_liscie(self) -> None:
        self.assertLessEqual({printer_actions.SCAN_START, printer_actions.SCAN_DELETE}, set(akcje.AKCJE))
        self.assertEqual((printer_actions.SCAN_START, printer_actions.SCAN_DELETE), ("printer.scan.start", "printer.scan.delete"))
        self.assertIn(printer_actions.SCAN_START, printer_actions.BACKGROUND)

    def test_walidacja_celu(self) -> None:
        domyslny = {"color_mode": "RGB24", "resolution_dpi": 300, "document_format": "application/pdf", "source": "platen", "duplex": False}
        self.assertEqual(printer_actions.waliduj_cel(printer_actions.SCAN_START, None), domyslny)
        self.assertEqual(printer_actions.waliduj_cel(printer_actions.SCAN_START, {"document_format": "tiff", "source": "adf", "duplex": True, "resolution_dpi": 200,
                                                                              "color_mode": "BlackAndWhite1"}),
                         {"color_mode": "BlackAndWhite1", "resolution_dpi": 200, "document_format": "image/tiff", "source": "adf", "duplex": True})
        self.assertEqual(printer_actions.waliduj_cel(printer_actions.SCAN_DELETE, {"name": FIRST_NAME}), {"name": FIRST_NAME})
        zle = [(printer_actions.SCAN_START, {"area": {"width": 1, "height": 1}}), (printer_actions.SCAN_START, {"intent": "Photo"}),
               (printer_actions.SCAN_START, {"resolution_dpi": 5}), (printer_actions.SCAN_START, {"duplex": True}), (printer_actions.SCAN_START, {"source": "x"}),
               (printer_actions.SCAN_START, {"color_mode": "kolor"}), (printer_actions.SCAN_START, {"document_format": "png"}),
               (printer_actions.SCAN_DELETE, {}), (printer_actions.SCAN_DELETE, {"name": "../x.pdf"}), (printer_actions.SCAN_DELETE, {"name": FIRST_NAME, "x": 1}),
               (printer_actions.SCAN_DELETE, {"name": 5})]
        for akcja, cel in zle:
            with self.subTest(akcja=akcja, cel=cel), self.assertRaises(BladAkcji) as blad:
                printer_actions.waliduj_cel(akcja, cel)
            self.assertEqual(blad.exception.kod, "zle-zadanie")

    def test_opis_skanowania_i_modul_wylaczony(self) -> None:
        cel = printer_actions.waliduj_cel(printer_actions.SCAN_START, {"source": "adf", "duplex": True})
        opis = printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.SCAN_START, cel)
        self.assertEqual((opis.ryzyko, opis.odwracalne), ("niskie", "tak"))
        self.assertIn("podajnika", opis.ostrzezenia[0])
        szczegoly = dict(opis.szczegoly)
        self.assertEqual((szczegoly["Źródło"], szczegoly["Dwustronnie"], szczegoly["Rozdzielczość"]), ("podajnik dokumentów", "tak", "300 dpi"))
        self.assertIn("szybie", printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.SCAN_START, printer_actions.waliduj_cel(printer_actions.SCAN_START, {})).ostrzezenia[0])
        self.assertEqual(self.state.requests, [], "przygotowanie nie dotyka skanera")
        printer_settings.configure(None)
        for funkcja in (printer_actions.przygotuj, printer_actions.wykonaj):
            with self.subTest(funkcja=funkcja.__name__), self.assertRaises(BladAkcji) as blad:
                funkcja(Kontekst(), Ustawienia(), printer_actions.SCAN_START, cel)
            self.assertEqual(blad.exception.kod, "cel-niedozwolony")

    def test_skanowanie_w_tle_ze_stanem_i_dziennikiem(self) -> None:
        cel = printer_actions.waliduj_cel(printer_actions.SCAN_START, {"source": "adf", "resolution_dpi": 150})
        with mock.patch.object(printer_tasks, "_spawn", inline_spawn):
            wynik = printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.SCAN_START, cel)
        self.assertIn("w tle", wynik["komunikat"])
        stan = self.zaczekaj_na_zadanie(wynik["szczegoly"]["id"])
        self.assertEqual((stan["state"], stan["kind"], stan["group"], stan["actor"]), ("succeeded", "printer.scan.start", "scan", "danaco-official@10.77.0.2"))
        self.assertEqual((stan["result"]["count"], [d["name"] for d in stan["result"]["documents"]], stan["params"]["resolution_dpi"]), (2, [FIRST_NAME, SECOND_NAME], 150))
        self.assertEqual(stan["result"]["documents"][0]["actor"], "danaco-official@10.77.0.2")
        self.assertTrue(any(f"akcja={printer_actions.SCAN_START}" in t and "wynik=ok" in t and "zdarzenie=zadanie-w-tle" in t for _, t in self.wpisy))

    def test_blad_skanera_w_zadaniu_w_tle(self) -> None:
        self.state.create_status = 409
        with mock.patch.object(printer_tasks, "_spawn", inline_spawn):
            wynik = printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.SCAN_START, printer_actions.waliduj_cel(printer_actions.SCAN_START, {}))
        stan = printer_tasks.get(self.ustawienia_drukarki, wynik["szczegoly"]["id"])
        self.assertEqual((stan["state"], stan["error"]["code"]), ("failed", "printer_scan_busy"))
        self.assertIn("zajęty", stan["error"]["message"])
        self.assertTrue(any("wynik=blad:printer_scan_busy" in t and "zdarzenie=zadanie-w-tle" in t for _, t in self.wpisy))

    def test_drugie_skanowanie_w_trakcie_jest_odrzucone(self) -> None:
        cel = printer_actions.waliduj_cel(printer_actions.SCAN_START, {})
        with mock.patch.object(printer_tasks, "_spawn", lambda target, name: None):
            printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.SCAN_START, cel)
        for funkcja in (printer_actions.przygotuj, printer_actions.wykonaj):
            with self.subTest(funkcja=funkcja.__name__), self.assertRaises(BladAkcji) as blad:
                funkcja(Kontekst(), Ustawienia(), printer_actions.SCAN_START, cel)
            self.assertEqual(blad.exception.kod, "cel-niedozwolony")
            self.assertIn("Trwa skanowanie", blad.exception.komunikat)
        for akcja, cel_kopii in ((printer_actions.BACKUP_CREATE, {}), (printer_actions.BACKUP_RESTORE, {"id": "20261021-060000"})):
            with self.subTest(akcja=akcja), self.assertRaises(BladAkcji) as blad:
                printer_actions.wykonaj(Kontekst(), Ustawienia(), akcja, cel_kopii)
            self.assertEqual(blad.exception.kod, "cel-niedozwolony")
            self.assertIn("Trwa skanowanie", blad.exception.komunikat)

    def test_skanowanie_nie_rusza_w_trakcie_kopii_albo_przywracania(self) -> None:
        with mock.patch.object(printer_tasks, "_spawn", lambda target, name: None):
            printer_tasks.start(self.ustawienia_drukarki, printer_actions.BACKUP_RESTORE, printer_actions.BACKUP_GROUP, "x", {}, lambda: {})
        cel = printer_actions.waliduj_cel(printer_actions.SCAN_START, {})
        for funkcja in (printer_actions.przygotuj, printer_actions.wykonaj):
            with self.subTest(funkcja=funkcja.__name__), self.assertRaises(BladAkcji) as blad:
                funkcja(Kontekst(), Ustawienia(), printer_actions.SCAN_START, cel)
            self.assertEqual(blad.exception.kod, "cel-niedozwolony")
            self.assertIn("Trwa zadanie kopii", blad.exception.komunikat)
        self.assertEqual(self.state.requests, [])

    def test_blokada_kopii_zatrzymuje_skanowanie_z_jasnym_komunikatem(self) -> None:
        with printer_backup.exclusive(self.ustawienia_drukarki), self.assertRaises(printer_scan.ScanBusy) as blad:
            printer_scan.scan({}, "x")
        self.assertIn("kopia albo przywracanie konfiguracji", blad.exception.message)
        self.assertEqual((self.state.requests, blad.exception.code), ([], "printer_scan_busy"))
        self.assertEqual(printer_scan.scan({}, "x")["count"], 2, "po zwolnieniu blokady skanowanie działa")

    def test_skanowanie_trzyma_blokade_kopii(self) -> None:
        trzymana = []
        prawdziwa = printer_scan._run_scan

        def zajmij(settings: Any, options: Any, actor: str) -> Any:
            with self.assertRaises(printer_backup.BackupBusy):
                with printer_backup.exclusive(settings):
                    pass
            trzymana.append(True)
            return prawdziwa(settings, options, actor)

        with mock.patch.object(printer_scan, "_run_scan", zajmij):
            printer_scan.scan({}, "x")
        self.assertEqual(trzymana, [True])

    def test_usuniecie_skanu_przez_akcje(self) -> None:
        printer_scan.scan({}, "x")
        cel = printer_actions.waliduj_cel(printer_actions.SCAN_DELETE, {"name": FIRST_NAME})
        opis = printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.SCAN_DELETE, cel)
        self.assertEqual((opis.ryzyko, opis.odwracalne), ("srednie", "nie"))
        self.assertIn("Plik zostanie usunięty trwale; nie da się tego cofnąć", opis.ostrzezenia[0])
        self.assertNotIn("przywrócić z kosza", " ".join(opis.ostrzezenia) + opis.cofniecie)
        self.assertEqual(dict(opis.szczegoly)["Skan"], FIRST_NAME)
        wynik = printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.SCAN_DELETE, cel)
        self.assertEqual((wynik["szczegoly"]["name"], wynik["szczegoly"]["actor"]), (FIRST_NAME, "danaco-official@10.77.0.2"))
        self.assertEqual([s["name"] for s in printer_scan.list_scans()["scans"]], [SECOND_NAME])
        with self.assertRaises(BladAkcji) as blad:
            printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.SCAN_DELETE, cel)
        self.assertEqual(blad.exception.kod, "cel-zmienil-sie")
        with self.assertRaises(BladAkcji) as blad:
            printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.SCAN_DELETE, cel)
        self.assertEqual(blad.exception.kod, "printer_scan_not_found")

    def test_akcje_przez_okno_potwierdzenia(self) -> None:
        zadanie = {"serwer": self.u.serwer, "akcja": printer_actions.SCAN_START, "cel": {"resolution_dpi": 150}}
        status, _, opis = self.json("POST", "/api/akcje/przygotuj", zadanie, self.naglowki)
        self.assertEqual((status, opis["ryzyko"]), (200, "niskie"), opis)
        with mock.patch.object(printer_tasks, "_spawn", inline_spawn):
            status, _, wynik = self.json("POST", "/api/akcje/wykonaj", {"token": opis["token"]}, self.naglowki)
        self.assertEqual((status, wynik["ok"]), (200, True), wynik)
        stan = self.zaczekaj_na_zadanie(wynik["szczegoly"]["id"])
        self.assertEqual(stan["state"], "succeeded")
        status, _, dane = self.json("GET", "/api/printer/scans", naglowki=self.naglowki)
        self.assertEqual((status, len(dane["scans"])), (200, 2))
        status, _, opis = self.json("POST", "/api/akcje/przygotuj", {**zadanie, "akcja": printer_actions.SCAN_DELETE, "cel": {"name": FIRST_NAME}}, self.naglowki)
        self.assertEqual((status, opis["ryzyko"]), (200, "srednie"), opis)
        status, _, wynik = self.json("POST", "/api/akcje/wykonaj", {"token": opis["token"]}, self.naglowki)
        self.assertEqual((status, wynik["ok"]), (200, True), wynik)
        status, _, dane = self.json("GET", "/api/printer/scans", naglowki=self.naglowki)
        self.assertEqual([s["name"] for s in dane["scans"]], [SECOND_NAME])
        status, _, odmowa = self.json("POST", "/api/akcje/przygotuj", {**zadanie, "cel": {"area": {"width": 1, "height": 1}}}, self.naglowki)
        self.assertEqual((status, odmowa["kod"]), (400, "zle-zadanie"))


if __name__ == "__main__":
    unittest.main()
