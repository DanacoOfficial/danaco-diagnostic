# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kodowanie i dekodowanie IPP (RFC 8010) oraz klient IPP na mocku serwera IPP."""

import struct
import unittest

from danaco_diagnostic import printer_ipp
from danaco_diagnostic.printer_ews import PrinterFormError, PrinterUnavailable
from danaco_diagnostic.printer_ipp import IppClient, IppError, IppValue

from .mock_printer import PRINTER_HOST, IppState, encode_ipp_response, printer_settings_for, start_ipp
from .base import PrzypadekZKatalogiem


class TestKodowania(unittest.TestCase):
    def test_naglowek_i_atrybut_w_bajtach(self) -> None:
        dane = printer_ipp.encode_request(printer_ipp.OP_GET_PRINTER_ATTRIBUTES, 7, [("requested-attributes", ["printer-state"])])
        self.assertEqual(dane[:8], bytes([2, 0, 0, 0x0B, 0, 0, 0, 7]))
        self.assertEqual(dane[8], printer_ipp.TAG_OPERATION)
        self.assertTrue(dane[9:].startswith(b"\x47\x00\x12attributes-charset\x00\x05utf-8"))
        self.assertIn(b"\x44\x00\x14requested-attributes\x00\x0dprinter-state", dane)
        self.assertEqual(dane[-1], printer_ipp.TAG_END)

    def test_typy_wartosci_wedlug_nazwy_i_typu(self) -> None:
        przypadki = {
            ("copies", 2): (printer_ipp.TAG_INTEGER, b"\x00\x00\x00\x02"),
            ("finishings", 4): (printer_ipp.TAG_ENUM, b"\x00\x00\x00\x04"),
            ("ipp-attribute-fidelity", True): (printer_ipp.TAG_BOOLEAN, b"\x01"),
            ("job-name", "Faktura"): (printer_ipp.TAG_NAME, b"Faktura"),
            ("document-format", "application/pdf"): (printer_ipp.TAG_MIME_TYPE, b"application/pdf"),
            ("sides", "two-sided-long-edge"): (printer_ipp.TAG_KEYWORD, b"two-sided-long-edge"),
            ("page-ranges", (1, 3)): (printer_ipp.TAG_RANGE, struct.pack(">ii", 1, 3)),
        }
        for (nazwa, wartosc), (znacznik, surowe) in przypadki.items():
            with self.subTest(nazwa=nazwa):
                zakodowane = printer_ipp.encode_attribute(nazwa, wartosc)
                self.assertEqual(zakodowane[0], znacznik)
                self.assertTrue(zakodowane.endswith(struct.pack(">H", len(surowe)) + surowe))

    def test_kolekcja_zagniezdzona_i_wiele_wartosci_w_obie_strony(self) -> None:
        wykonczenie = {"finishing-template": "staple", "stitching": {"stitching-locations": [1, 2], "stitching-reference-edge": "left"}}
        zadanie = printer_ipp.encode_request(printer_ipp.OP_VALIDATE_JOB, 1, [("job-name", "x")],
                                             [("finishings-col", [wykonczenie, {"finishing-template": "punch"}]), ("finishings", [4, 5])])
        odczyt, dokument = printer_ipp.decode_message(zadanie + b"%PDF-1.7")
        zlecenie = odczyt.group("job")
        self.assertEqual(dokument, b"%PDF-1.7")
        self.assertEqual(zlecenie["finishings"], [4, 5])
        self.assertEqual(zlecenie["finishings-col"], [
            {"finishing-template": ["staple"], "stitching": [{"stitching-locations": [1, 2], "stitching-reference-edge": ["left"]}]},
            {"finishing-template": ["punch"]}])
        self.assertIn(bytes([printer_ipp.TAG_MEMBER_NAME]) + b"\x00\x00\x00\x09stitching", zadanie)

    def test_dekodowanie_typow_odpowiedzi(self) -> None:
        data = struct.pack(">HBBBBBBcBB", 2026, 10, 21, 4, 30, 15, 0, b"+", 2, 0)
        odpowiedz = encode_ipp_response(0x0001, 9, [(printer_ipp.TAG_PRINTER, [
            ("printer-state-message", IppValue(printer_ipp.TAG_TEXT_WITH_LANGUAGE, ("pl", "Gotów"))),
            ("printer-current-time", IppValue(printer_ipp.TAG_DATE_TIME, data)),
            ("copies-supported", (1, 999)), ("printer-resolution-default", IppValue(printer_ipp.TAG_RESOLUTION, (600, 600, 3))),
            ("printer-alert", IppValue(printer_ipp.TAG_NO_VALUE, None)), ("color-supported", True),
        ])])
        wynik = printer_ipp.decode_response(odpowiedz)
        drukarka = wynik.group("printer")
        self.assertTrue(wynik.successful)
        self.assertEqual(wynik.request_id, 9)
        self.assertEqual(drukarka["printer-state-message"], ["Gotów"])
        self.assertEqual(drukarka["printer-current-time"], ["2026-10-21T04:30:15+02:00"])
        self.assertEqual((drukarka["copies-supported"], drukarka["printer-resolution-default"]), ([(1, 999)], [(600, 600, 3)]))
        self.assertEqual((drukarka["printer-alert"], drukarka["color-supported"]), ([None], [True]))

    def test_odpowiedz_ucieta_jest_bledem(self) -> None:
        pelna = encode_ipp_response(0, 1, [(printer_ipp.TAG_PRINTER, [("printer-state", IppValue(printer_ipp.TAG_ENUM, 3))])])
        for dlugosc in (5, 12, len(pelna) - 1):
            with self.subTest(dlugosc=dlugosc), self.assertRaises(ValueError):
                printer_ipp.decode_response(pelna[:dlugosc])

    def test_rozpoznanie_formatu_dokumentu(self) -> None:
        self.assertEqual(printer_ipp.detect_document_format(b"%PDF-1.4"), "application/pdf")
        self.assertEqual(printer_ipp.detect_document_format(b"\xff\xd8\xff\xe0"), "image/jpeg")
        self.assertEqual(printer_ipp.detect_document_format(b"II*\x00"), "image/tiff")
        self.assertIsNone(printer_ipp.detect_document_format(b"tekst"))


class PodstawaIpp(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.ipp = start_ipp()
        self.addCleanup(self.ipp.close)
        self.klient = IppClient(printer_settings_for(self.katalog, ipp_port=self.ipp.port))

    @property
    def stan(self) -> IppState:
        return self.ipp.state


class TestKlientaIpp(PodstawaIpp):
    def test_odczyt_atrybutow_z_naglowkiem_host_i_adresem_drukarki(self) -> None:
        atrybuty = self.klient.get_attributes(["printer-state", "marker-levels"])
        self.assertEqual(atrybuty["printer-state"], [3])
        self.assertEqual(atrybuty["marker-levels"][7], 5)
        zadanie, _, naglowki = self.stan.requests[-1]
        operacja = zadanie.group("operation")
        self.assertEqual(naglowki["Host"], PRINTER_HOST)
        self.assertEqual(operacja["printer-uri"], [f"ipp://{PRINTER_HOST}/ipp/print"])
        self.assertEqual(operacja["requested-attributes"], ["printer-state", "marker-levels"])
        self.assertEqual(zadanie.status_code, printer_ipp.OP_GET_PRINTER_ATTRIBUTES)

    def test_sprawdzenie_zlecenia_bez_druku(self) -> None:
        wynik = self.klient.validate_job(b"%PDF-1.7 ...", {"media": "iso_a4_210x297mm", "sides": "two-sided-long-edge", "copies": 1})
        self.assertEqual((wynik["ok"], wynik["status"]), (True, "successful-ok"))
        zadanie, dokument, _ = self.stan.requests[-1]
        self.assertEqual(dokument, b"", "Validate-Job nie przesyła danych dokumentu")
        self.assertEqual(zadanie.group("operation")["document-format"], ["application/pdf"])
        self.assertEqual(zadanie.group("job")["sides"], ["two-sided-long-edge"])
        self.stan.validate_status = 0x040B
        odrzucone = self.klient.validate_job(None, {"finishings": 99})
        self.assertEqual((odrzucone["ok"], odrzucone["status"], odrzucone["unsupported"]), (False, "client-error-attributes-or-values-not-supported", {"finishings": [99]}))
        self.assertEqual(odrzucone["message"], "Unsupported finishings")

    def test_druk_zwraca_numer_zlecenia_i_stan(self) -> None:
        numer = self.klient.print_job(b"%PDF-1.7 tresc", {"job-name": "Test", "requesting-user-name": "wlasciciel", "print-color-mode": "color"})
        self.assertEqual(numer, 42)
        zadanie, dokument, _ = self.stan.requests[-1]
        self.assertEqual(dokument, b"%PDF-1.7 tresc")
        self.assertEqual(zadanie.group("operation")["requesting-user-name"], ["wlasciciel"])
        self.assertEqual(zadanie.group("job")["print-color-mode"], ["color"])
        stan = self.klient.get_job(42)
        self.assertEqual((stan["job-state"], stan["job-state-reasons"], stan["job-impressions-completed"]), ("completed", ["job-completed-successfully"], 2))
        with self.assertRaises(PrinterFormError):
            self.klient.get_job(0)

    def test_odrzucenie_druku_i_bledy_serwera(self) -> None:
        self.stan.print_status = 0x040A
        with self.assertRaises(IppError) as blad:
            self.klient.print_job(b"%PDF-1.7", {})
        self.assertEqual((blad.exception.ipp_status, blad.exception.code), (0x040A, "printer_form"))
        self.stan.print_status = 0x0507
        with self.assertRaises(PrinterUnavailable):
            self.klient.print_job(b"%PDF-1.7", {})
        with self.assertRaises(PrinterFormError):
            self.klient.print_job(b"", {})

    def test_limit_rozmiaru_dokumentu(self) -> None:
        klient = IppClient(printer_settings_for(self.katalog, ipp_port=self.ipp.port, max_print_bytes=10))
        with self.assertRaises(PrinterFormError):
            klient.print_job(b"%PDF-" + b"x" * 20, {})
        self.assertEqual(self.stan.requests, [])

    def test_blad_http_odpowiedz_nieczytelna_i_brak_polaczenia(self) -> None:
        self.stan.http_status = 400
        with self.assertRaises(PrinterUnavailable) as blad:
            self.klient.get_attributes(["printer-state"])
        self.assertEqual(blad.exception.status, 400)
        self.stan.http_status, self.stan.raw_reply = 200, b"\x02\x00\x00"
        with self.assertRaises(PrinterUnavailable):
            self.klient.get_attributes(["printer-state"])
        self.ipp.close()
        with self.assertRaises(PrinterUnavailable):
            self.klient.get_attributes(["printer-state"])
