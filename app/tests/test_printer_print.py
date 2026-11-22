# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Testy drukowania z presetami (`printer_print.py`) na mocku klienta IPP, bez prawdziwej drukarki."""

import dataclasses
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import printer_print
from danaco_diagnostic.printer_ews import PrinterFormError, PrinterUnavailable
from danaco_diagnostic.printer_ipp import JOB_STATES, IppError
from danaco_diagnostic.printer_presets import A3, A4, PRESETS, PRINTER_SNAPSHOT, VALIDATE_JOB_SNAPSHOT
from danaco_diagnostic.printer_settings import PrinterSettings

PDF_A4 = b"%PDF-1.7\n1 0 obj <</Type /Page /MediaBox [0 0 595.28 841.89]>> endobj\n%%EOF\n"
PDF_A3 = b"%PDF-1.7\n1 0 obj <</Type /Page /MediaBox [0 0 841.89 1190.55]>> endobj\n%%EOF\n"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
TIFF_LE = b"II*\x00" + b"\x00" * 32
TIFF_BE = b"MM\x00*" + b"\x00" * 32

# Kształt odpowiedzi `IppClient.get_attributes`: każda wartość, także członek kolekcji, jest listą.
PRINTER_ATTRIBUTES = {
    "finishings-col-database": [{"finishing-template": [t], "media-size-name": [m], "media-sheets-supported": [(1, 65)]}
                                for t, sizes in PRINTER_SNAPSHOT["finishings_database"].items() for m in sizes],
    "media-col-ready": [{"media-source": [t["source"]], "media-size": [{"x-dimension": [t["size"][0]], "y-dimension": [t["size"][1]]}],
                         "media-type": [t["type"]]} for t in PRINTER_SNAPSHOT["media_ready"]],
}
VALIDATE_OK = {"ok": True, "status": "successful-ok", "status_code": 0, "message": "", "unsupported": {}}
UNSUPPORTED = {"a4-staple-triple", "a4-punch-4-top", "a4-fold-z"}
NOT_IN_DATABASE = {"a4-staple-side", "a4-punch-2-left", "a4-punch-2-right", "a4-punch-4-left", "a4-punch-4-right"}
IGNORED_TEMPLATES = {"staple-triple-left", "punch-quad-top", "fold-z"}
IGNORED_FINISHING = {**VALIDATE_OK, "status": "successful-ok-ignored-or-substituted-attributes", "status_code": 1, "unsupported": {"finishings-col": [None]}}

COLOR = {"print-color-mode": "color"}
EXPECTED_ATTRIBUTES: dict[str, dict[str, Any]] = {
    "a4-simplex": {"media": A4, "sides": "one-sided", **COLOR},
    "a4-duplex": {"media": A4, "sides": "two-sided-long-edge", **COLOR},
    "a4-duplex-short-edge": {"media": A4, "sides": "two-sided-short-edge", **COLOR},
    "a4-staple-corner": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "staple-top-left"}, **COLOR},
    "a4-staple-side": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "staple-dual-left"}, **COLOR},
    "a4-staple-dual": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "staple-dual-top"}, **COLOR},
    "a4-staple-triple": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "staple-triple-left"}, **COLOR},
    "a4-punch-2-left": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "punch-dual-left"}, **COLOR},
    "a4-punch-2-top": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "punch-dual-top"}, **COLOR},
    "a4-punch-2-right": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "punch-dual-right"}, **COLOR},
    "a4-punch-4-left": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "punch-quad-left"}, **COLOR},
    "a4-punch-4-top": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "punch-quad-top"}, **COLOR},
    "a4-punch-4-right": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "punch-quad-right"}, **COLOR},
    "a4-booklet": {"media": A3, "sides": "two-sided-short-edge", "finishings-col": {"finishing-template": "booklet-maker"}, **COLOR},
    "a4-fold-c": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "fold-letter"}, **COLOR},
    "a4-fold-v": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "fold-half"}, **COLOR},
    "a4-fold-z": {"media": A4, "sides": "one-sided", "finishings-col": {"finishing-template": "fold-z"}, **COLOR},
    "envelope-c5": {"media-col": {"media-size": {"x-dimension": 16200, "y-dimension": 22900}, "media-source": "tray-1", "media-type": "envelope"},
                    "orientation-requested": 4, "sides": "one-sided", **COLOR},
    "envelope-c4": {"media-col": {"media-size": {"x-dimension": 22900, "y-dimension": 32400}, "media-source": "tray-2", "media-type": "envelope"},
                    "sides": "one-sided", **COLOR},
    "a3-simplex": {"media": A3, "sides": "one-sided", **COLOR},
    "a3-duplex": {"media": A3, "sides": "two-sided-long-edge", **COLOR},
}



class FakeIppClient:
    def __init__(self, attributes: dict[str, Any] | None = None) -> None:
        self.attributes = PRINTER_ATTRIBUTES if attributes is None else attributes
        self.calls: list[tuple[str, Any, Any]] = []
        self.validate_result: dict[str, Any] | None = None
        self.ignored_templates = set(IGNORED_TEMPLATES)
        self.unavailable = False
        self.reject_validate = False
        self.job_state = 3

    def _check(self) -> None:
        if self.unavailable:
            raise PrinterUnavailable("drukarka nie odpowiada")

    def get_attributes(self, names: list[str]) -> dict[str, Any]:
        self.calls.append(("get_attributes", names, None))
        self._check()
        return self.attributes

    def validate_job(self, document: bytes | None, attrs: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("validate_job", document, attrs))
        self._check()
        if self.reject_validate:
            raise IppError("Drukarka odrzuciła operację Validate-Job: client-error-bad-request.", 0x0400)
        if self.validate_result is not None:
            return self.validate_result
        template = (attrs.get("finishings-col") or {}).get("finishing-template")
        return dict(IGNORED_FINISHING if template in self.ignored_templates else VALIDATE_OK)

    def print_job(self, document: bytes, attrs: dict[str, Any]) -> int:
        self.calls.append(("print_job", document, attrs))
        self._check()
        return 42

    def get_job(self, job_id: int) -> dict[str, Any]:
        self.calls.append(("get_job", job_id, None))
        self._check()
        return {"job-id": job_id, "job-state": JOB_STATES.get(self.job_state, "unknown"), "job-state-code": self.job_state,
                "job-state-reasons": ["job-incoming"], "job-state-message": None, "job-name": "a.pdf", "job-impressions-completed": 0}

    def names(self) -> list[str]:
        return [c[0] for c in self.calls]


class PrintTestBase(unittest.TestCase):
    def setUp(self) -> None:
        printer_print.reset_support_cache()
        self.addCleanup(printer_print.reset_support_cache)
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.dir = Path(katalog.name)
        self.settings = PrinterSettings(max_print_bytes=1024 * 1024, data_dir=self.dir / "data")
        self.client = FakeIppClient()

    def file(self, name: str, data: bytes) -> str:
        path = self.dir / name
        path.write_bytes(data)
        return str(path)

    def kwargs(self) -> dict[str, Any]:
        return {"settings": self.settings, "client": self.client}

    def warm(self) -> None:
        """Ocena presetów w pamięci podręcznej, żeby dalsze odpowiedzi mocka dotyczyły tylko badanego wywołania."""
        printer_print.printer_support(self.client)
        self.client.calls.clear()

    def last_validation(self) -> dict[str, Any]:
        return [c for c in self.client.calls if c[0] == "validate_job"][-1][2]

    def audit(self) -> list[dict[str, Any]]:
        path = self.settings.data_dir / "printer" / "print-audit.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class PresetDataTest(PrintTestBase):
    def test_each_preset_builds_expected_attributes(self) -> None:
        self.assertEqual({p["id"] for p in PRESETS}, set(EXPECTED_ATTRIBUTES))
        for preset in PRESETS:
            with self.subTest(preset=preset["id"]):
                self.assertEqual(printer_print.preset_attributes(preset), EXPECTED_ATTRIBUTES[preset["id"]])
                attrs = printer_print.build_job_attributes(preset, 3, "application/pdf", "umowa.pdf", "jan")
                self.assertEqual(attrs, {**EXPECTED_ATTRIBUTES[preset["id"]], "copies": 3, "document-format": "application/pdf",
                                         "job-name": "umowa.pdf", "requesting-user-name": "jan"})
                self.assertFalse("media" in attrs and "media-col" in attrs)

    def test_labels_are_short_and_unique(self) -> None:
        ids = [p["id"] for p in PRESETS]
        self.assertEqual(len(ids), len(set(ids)))
        for preset in PRESETS:
            with self.subTest(preset=preset["id"]):
                self.assertLessEqual(len(preset["label"].split()), 3)
                self.assertTrue(preset["group"])

    def test_preset_attributes_are_copies(self) -> None:
        c4 = next(p for p in PRESETS if p["id"] == "envelope-c4")
        attrs = printer_print.preset_attributes(c4)
        attrs["media-col"]["media-source"] = "tray-5"
        self.assertEqual(printer_print.preset_attributes(c4)["media-col"]["media-source"], "tray-2")


class SupportTest(PrintTestBase):
    def test_validate_job_decides_support(self) -> None:
        presets = {p["id"]: p for p in printer_print.list_presets(**self.kwargs())}
        self.assertEqual({k for k, p in presets.items() if not p["supported"]}, UNSUPPORTED)
        self.assertEqual(self.client.names(), ["get_attributes"] + ["validate_job"] * len(PRESETS))
        self.assertTrue(all(c[1] is None for c in self.client.calls if c[0] == "validate_job"))
        for preset_id in UNSUPPORTED:
            self.assertEqual(presets[preset_id]["validate_job"], "ignored")
            self.assertIn("finishings-col", presets[preset_id]["reason"])
        for preset_id in NOT_IN_DATABASE:
            self.assertTrue(presets[preset_id]["supported"])
            self.assertIs(presets[preset_id]["database_match"], False)
            self.assertEqual(presets[preset_id]["note"], "zatwierdzone Validate-Job; brak w finishings-col-database")
        self.assertIs(presets["a4-staple-corner"]["database_match"], True)
        self.assertIsNone(presets["a4-staple-corner"]["note"])
        self.assertIsNone(presets["envelope-c5"]["database_match"])
        for preset in presets.values():
            self.assertEqual(preset["support_source"], "printer")
            self.assertEqual(preset["attributes"]["print-color-mode"], "color")
            self.assertTrue(set(preset) >= {"id", "label", "group", "attributes", "supported", "reason", "note", "validate_job"})

    def test_rejected_and_other_ignored_attributes(self) -> None:
        responses = {"a3-simplex": {"ok": False, "status": "client-error-attributes-or-values-not-supported", "status_code": 0x040B,
                                    "message": "", "unsupported": {"media": [None]}},
                     "a4-duplex": {**VALIDATE_OK, "status_code": 1, "unsupported": {"sides": [None]}}}
        validate = self.client.validate_job

        def by_job_name(document: bytes | None, attrs: dict[str, Any]) -> dict[str, Any]:
            preset_id = attrs["job-name"].removeprefix("kontrola-presetu-")
            return responses.get(preset_id) or validate(document, attrs)

        self.client.validate_job = by_job_name
        presets = {p["id"]: p for p in printer_print.list_presets(**self.kwargs())}
        self.assertFalse(presets["a3-simplex"]["supported"])
        self.assertEqual(presets["a3-simplex"]["validate_job"], "rejected")
        self.assertIn("client-error-attributes-or-values-not-supported", presets["a3-simplex"]["reason"])
        self.assertFalse(presets["a4-duplex"]["supported"])
        self.assertEqual(presets["a4-duplex"]["validate_job"], "warning")
        self.assertIn("z zastrzeżeniem", presets["a4-duplex"]["reason"])
        self.assertIn("ignoruje sides", presets["a4-duplex"]["reason"])

    def test_snapshot_when_printer_unavailable_and_cache(self) -> None:
        self.client.unavailable = True
        presets = printer_print.list_presets(**self.kwargs())
        self.assertTrue(all(p["support_source"] == "snapshot" for p in presets))
        self.assertEqual({p["id"] for p in presets if not p["supported"]}, UNSUPPORTED)
        self.assertEqual({p["id"] for p in presets if p["note"]}, NOT_IN_DATABASE)
        printer_print.list_presets(**self.kwargs())
        self.assertEqual(self.client.names(), ["get_attributes"])

    def test_unavailable_during_validation_uses_snapshot(self) -> None:
        validate = self.client.validate_job

        def fail_later(document: bytes | None, attrs: dict[str, Any]) -> dict[str, Any]:
            if attrs["job-name"].endswith("a4-booklet"):
                raise PrinterUnavailable("przerwa w łączności")
            return validate(document, attrs)

        self.client.validate_job = fail_later
        self.assertEqual(printer_print.printer_support(self.client)["source"], "snapshot")

    def test_support_cache_expires(self) -> None:
        printer_print.printer_support(self.client, now=100.0)
        printer_print.printer_support(self.client, now=100.0 + printer_print.SUPPORT_TTL_S - 1)
        printer_print.printer_support(self.client, now=100.0 + printer_print.SUPPORT_TTL_S + 1)
        self.assertEqual(self.client.names().count("get_attributes"), 2)

    def test_snapshot_matches_printer_answers(self) -> None:
        live = printer_print.printer_support(self.client)
        self.assertEqual(live["validations"], VALIDATE_JOB_SNAPSHOT)
        self.assertEqual({k: set(v) for k, v in live["capabilities"]["finishings_database"].items()},
                         {k: set(v) for k, v in PRINTER_SNAPSHOT["finishings_database"].items()})
        self.assertEqual(live["capabilities"]["media_ready"], PRINTER_SNAPSHOT["media_ready"])

    def test_classify_validation(self) -> None:
        cases = [
            (VALIDATE_OK, "accepted", []),
            (IGNORED_FINISHING, "ignored", ["finishings-col"]),
            ({**VALIDATE_OK, "status_code": 1, "unsupported": {"finishings": [None], "sides": [None]}}, "ignored", ["finishings", "sides"]),
            ({**VALIDATE_OK, "status_code": 1, "unsupported": {"orientation-requested": [None]}}, "warning", ["orientation-requested"]),
            ({**VALIDATE_OK, "status": "successful-ok-conflicting-attributes", "status_code": 2}, "warning", []),
            ({"ok": False, "status": "client-error-bad-request", "status_code": 0x0400, "message": "", "unsupported": {}}, "rejected", []),
            (None, "accepted", []),
        ]
        for result, expected, ignored in cases:
            with self.subTest(result=result):
                verdict = printer_print.classify_validation(result)
                self.assertEqual((verdict["result"], verdict["ignored"]), (expected, ignored))


class ValidateTest(PrintTestBase):
    def test_validate_job_without_document(self) -> None:
        self.warm()
        result = printer_print.validate_print(self.file("umowa.pdf", PDF_A4), "a4-duplex", 2, **self.kwargs())
        self.assertEqual((result["ok"], result["validate_job"], result["warnings"], result["errors"]), (True, "accepted", [], []))
        self.assertEqual(self.client.calls, [("validate_job", None, {**EXPECTED_ATTRIBUTES["a4-duplex"], "copies": 2,
                                                                      "document-format": "application/pdf", "job-name": "umowa.pdf"})])

    def test_booklet_warns_when_a3_not_loaded(self) -> None:
        result = printer_print.validate_print(self.file("broszura.pdf", PDF_A4), "a4-booklet", 1, **self.kwargs())
        self.assertTrue(result["ok"])
        self.assertEqual(result["warnings"], [f"Papier formatu {A3} nie jest załadowany w żadnym podajniku."])

    def test_a3_document_on_a4_preset(self) -> None:
        result = printer_print.validate_print(self.file("plan.pdf", PDF_A3), "a4-simplex", 1, **self.kwargs())
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["warnings"]), 1)
        self.assertIn(A3, result["warnings"][0])

    def test_envelope_tray_without_matching_media(self) -> None:
        attributes = {**PRINTER_ATTRIBUTES, "media-col-ready": [r for r in PRINTER_ATTRIBUTES["media-col-ready"] if r["media-source"] != ["tray-1"]]}
        self.client = FakeIppClient(attributes)
        result = printer_print.validate_print(self.file("koperta.pdf", PDF_A4), "envelope-c5", 1, **self.kwargs())
        self.assertIn("nie jest załadowany", result["warnings"][0])

    def test_not_in_database_validates_without_warning(self) -> None:
        result = printer_print.validate_print(self.file("akta.pdf", PDF_A4), "a4-punch-4-left", 1, **self.kwargs())
        self.assertEqual((result["ok"], result["warnings"]), (True, []))
        self.assertEqual(self.last_validation()["finishings-col"], {"finishing-template": "punch-quad-left"})

    def test_ignored_finishing_is_not_ok(self) -> None:
        result = printer_print.validate_print(self.file("a.pdf", PDF_A4), "a4-staple-triple", 1, **self.kwargs())
        self.assertEqual((result["ok"], result["validate_job"]), (False, "ignored"))
        self.assertIn("zignorowałaby wykończenie", result["errors"][0])
        self.assertEqual(result["warnings"], ["Drukarka zignoruje atrybuty zlecenia: finishings-col."])
        self.assertEqual(self.last_validation()["finishings-col"], {"finishing-template": "staple-triple-left"})

    def test_preset_with_warning_is_not_printed(self) -> None:
        self.client.validate_result = {**VALIDATE_OK, "status_code": 1, "unsupported": {"sides": [None]}}
        with self.assertRaisesRegex(printer_print.PrintRequestError, "z zastrzeżeniem"):
            printer_print.submit_print(self.file("a.pdf", PDF_A4), "a4-duplex", 1, "jan", **self.kwargs())
        self.assertNotIn("print_job", self.client.names())

    def test_other_ignored_attribute_is_warning(self) -> None:
        self.warm()
        self.client.validate_result = {**VALIDATE_OK, "status_code": 1, "unsupported": {"orientation-requested": [None]}}
        result = printer_print.validate_print(self.file("koperta.pdf", PDF_A4), "envelope-c4", 1, **self.kwargs())
        self.assertTrue(result["ok"])
        self.assertIn("Drukarka zignoruje atrybuty zlecenia: orientation-requested.", result["warnings"])

    def test_printer_substituted_without_details(self) -> None:
        self.warm()
        self.client.validate_result = {**VALIDATE_OK, "status": "successful-ok-ignored-or-substituted-attributes", "status_code": 1}
        result = printer_print.validate_print(self.file("a.pdf", PDF_A4), "a4-simplex", 1, **self.kwargs())
        self.assertEqual((result["ok"], result["validate_job"]), (True, "warning"))
        self.assertEqual(result["warnings"], ["Drukarka zgłosiła zastrzeżenie w Validate-Job (successful-ok-ignored-or-substituted-attributes)."])

    def test_printer_rejects_request(self) -> None:
        self.warm()
        self.client.validate_result = {"ok": False, "status": "client-error-bad-request", "status_code": 0x0400, "message": "", "unsupported": {}}
        result = printer_print.validate_print(self.file("a.pdf", PDF_A4), "a4-simplex", 1, **self.kwargs())
        self.assertEqual((result["ok"], result["validate_job"]), (False, "rejected"))
        self.assertEqual(result["errors"], ["Drukarka odrzuciła zlecenie w Validate-Job (client-error-bad-request)."])
        self.client.reject_validate = True
        result = printer_print.validate_print(self.file("a.pdf", PDF_A4), "a4-simplex", 1, **self.kwargs())
        self.assertFalse(result["ok"])
        self.assertIn("client-error-bad-request", result["errors"][0])

    def test_printer_unavailable_is_raised(self) -> None:
        self.warm()
        self.client.unavailable = True
        with self.assertRaises(PrinterUnavailable):
            printer_print.validate_print(self.file("a.pdf", PDF_A4), "a4-simplex", 1, **self.kwargs())

    def test_copies_and_preset_checks(self) -> None:
        path = self.file("a.pdf", PDF_A4)
        for copies in (0, 1000, True, "2", 1.5, None):
            with self.subTest(copies=copies), self.assertRaises(printer_print.PrintRequestError):
                printer_print.validate_print(path, "a4-simplex", copies, **self.kwargs())
        for copies in (1, 999):
            self.assertTrue(printer_print.validate_print(path, "a4-simplex", copies, **self.kwargs())["ok"])
        with self.assertRaises(printer_print.PrintRequestError):
            printer_print.validate_print(path, "a5-nieznany", 1, **self.kwargs())
        self.assertTrue(issubclass(printer_print.PrintRequestError, PrinterFormError))


class FileCheckTest(PrintTestBase):
    def test_document_format_from_signature(self) -> None:
        for name, data, expected in (("a.pdf", PDF_A4, "application/pdf"), ("b.jpg", JPEG, "image/jpeg"), ("c.tif", TIFF_LE, "image/tiff"),
                                     ("d.tiff", TIFF_BE, "image/tiff"), ("bez-rozszerzenia", PDF_A4, "application/pdf")):
            with self.subTest(name=name):
                result = printer_print.validate_print(self.file(name, data), "a4-simplex", 1, **self.kwargs())
                self.assertEqual(result["document_format"], expected)

    def test_rejected_files(self) -> None:
        link = self.dir / "link.pdf"
        link.symlink_to(self.file("cel.pdf", PDF_A4))
        (self.dir / "katalog.pdf").mkdir()
        cases = {
            "typ": self.file("udaje.pdf", b"PK\x03\x04 to jest zip"),
            "tekst": self.file("notatka.pdf", b"%PDX nie pdf"),
            "pusty": self.file("pusty.pdf", b""),
            "brak": str(self.dir / "nie-ma.pdf"),
            "dowiazanie": str(link),
            "katalog": str(self.dir / "katalog.pdf"),
            "pusta-sciezka": "",
        }
        for case, path in cases.items():
            with self.subTest(case=case), self.assertRaises(printer_print.PrintRequestError):
                printer_print.validate_print(path, "a4-simplex", 1, **self.kwargs())

    def test_size_limit_from_settings(self) -> None:
        self.settings = dataclasses.replace(self.settings, max_print_bytes=100)
        path = self.file("duzy.pdf", PDF_A4 + b"0" * 100)
        with self.assertRaisesRegex(printer_print.PrintRequestError, "za duży"):
            printer_print.validate_print(path, "a4-simplex", 1, **self.kwargs())
        with self.assertRaisesRegex(printer_print.PrintRequestError, "za duży"):
            printer_print.submit_print(path, "a4-simplex", 1, "jan", **self.kwargs())
        self.assertNotIn("print_job", self.client.names())
        self.settings = dataclasses.replace(self.settings, max_print_bytes=len(PDF_A4))
        self.assertTrue(printer_print.validate_print(self.file("rowny.pdf", PDF_A4), "a4-simplex", 1, **self.kwargs())["ok"])

    def test_pdf_page_size(self) -> None:
        self.assertEqual(printer_print.pdf_page_size(PDF_A4), A4)
        self.assertEqual(printer_print.pdf_page_size(PDF_A3), A3)
        self.assertEqual(printer_print.pdf_page_size(b"%PDF-1.7 /MediaBox [0 0 1190.55 841.89]"), A3)
        self.assertEqual(printer_print.pdf_page_size(b"%PDF-1.7 /MediaBox [0 0 288 432]"), "custom_102x152mm")
        self.assertIsNone(printer_print.pdf_page_size(b"%PDF-1.7 strumien skompresowany"))


class SubmitTest(PrintTestBase):
    def test_print_job_and_audit(self) -> None:
        path = self.file("Umowa najmu 2026.pdf", PDF_A4)
        result = printer_print.submit_print(path, "a4-staple-corner", 2, "jan.kowalski", **self.kwargs())
        self.assertEqual(result, {"job_id": 42, "state": "pending", "preset": "a4-staple-corner", "copies": 2, "file_name": "Umowa najmu 2026.pdf"})
        call = next(c for c in self.client.calls if c[0] == "print_job")
        self.assertEqual(call[1], PDF_A4)
        self.assertEqual(call[2], {**EXPECTED_ATTRIBUTES["a4-staple-corner"], "copies": 2, "document-format": "application/pdf",
                                   "job-name": "Umowa najmu 2026.pdf", "requesting-user-name": "jan.kowalski"})
        entries = self.audit()
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual({k: entry[k] for k in ("actor", "file_name", "preset", "copies", "job_id", "result", "state")},
                         {"actor": "jan.kowalski", "file_name": "Umowa najmu 2026.pdf", "preset": "a4-staple-corner", "copies": 2, "job_id": 42,
                          "result": "submitted", "state": "pending"})
        self.assertRegex(entry["ts"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        audit_path = self.settings.data_dir / "printer" / "print-audit.jsonl"
        self.assertEqual(os.stat(audit_path).st_mode & 0o777, 0o600)

    def test_audit_appends(self) -> None:
        path = self.file("a.jpg", JPEG)
        printer_print.submit_print(path, "a4-simplex", 1, "jan", **self.kwargs())
        printer_print.submit_print(path, "a4-duplex", 3, "ewa", **self.kwargs())
        self.assertEqual([(e["actor"], e["preset"], e["copies"]) for e in self.audit()], [("jan", "a4-simplex", 1), ("ewa", "a4-duplex", 3)])
        self.assertEqual(next(c for c in self.client.calls if c[0] == "print_job")[2]["document-format"], "image/jpeg")

    def test_state_from_get_job(self) -> None:
        self.client.job_state = 5
        result = printer_print.submit_print(self.file("a.pdf", PDF_A4), "a4-simplex", 1, "jan", **self.kwargs())
        self.assertEqual(result["state"], "processing")

    def test_rejected_file_is_audited(self) -> None:
        with self.assertRaises(printer_print.PrintRequestError):
            printer_print.submit_print(self.file("zly.pdf", b"GIF89a"), "a4-simplex", 1, "jan", **self.kwargs())
        entry = self.audit()[0]
        self.assertEqual((entry["result"], entry["job_id"], entry["file_name"]), ("rejected", None, "zly.pdf"))
        self.assertIn("PDF", entry["detail"])
        self.assertNotIn("print_job", self.client.names())

    def test_unsupported_preset_is_refused(self) -> None:
        with self.assertRaises(printer_print.PrintRequestError):
            printer_print.submit_print(self.file("a.pdf", PDF_A4), "a4-fold-z", 1, "jan", **self.kwargs())
        self.assertNotIn("print_job", self.client.names())
        self.assertEqual(self.audit()[0]["result"], "rejected")

    def test_printer_unavailable_is_audited(self) -> None:
        self.warm()
        self.client.unavailable = True
        with self.assertRaises(PrinterUnavailable):
            printer_print.submit_print(self.file("a.pdf", PDF_A4), "a4-simplex", 1, "jan", **self.kwargs())
        self.assertEqual(self.audit()[0]["result"], "error")

    def test_actor_required(self) -> None:
        for actor in ("", "   ", None, "x" * 65):
            with self.subTest(actor=actor), self.assertRaises(printer_print.PrintRequestError):
                printer_print.submit_print(self.file("a.pdf", PDF_A4), "a4-simplex", 1, actor, **self.kwargs())
        self.assertEqual(self.client.calls, [])

    def test_job_name_without_control_characters(self) -> None:
        path = self.file("raport\tkwartalny.pdf", PDF_A4)
        printer_print.submit_print(path, "a4-simplex", 1, "jan", **self.kwargs())
        self.assertEqual(next(c for c in self.client.calls if c[0] == "print_job")[2]["job-name"], "raportkwartalny.pdf")


class JobStatusTest(PrintTestBase):
    def test_state_mapping_matches_ipp_client(self) -> None:
        for code, keyword in JOB_STATES.items():
            self.assertEqual(printer_print.map_job_state(code), printer_print.map_job_state(keyword))
        self.assertEqual(printer_print.map_job_state("unknown"), "pending")

    def test_state_mapping(self) -> None:
        expected = {3: "pending", 4: "pending", 5: "processing", 6: "processing", 7: "canceled", 8: "aborted", 9: "completed",
                    "pending-held": "pending", "processing-stopped": "processing", "completed": "completed", "canceled": "canceled",
                    "aborted": "aborted", 99: "pending", None: "pending", True: "pending"}
        for value, state in expected.items():
            with self.subTest(value=value):
                self.assertEqual(printer_print.map_job_state(value), state)

    def test_job_status(self) -> None:
        self.client.job_state = 9
        result = printer_print.job_status(42, **self.kwargs())
        self.assertEqual(result, {"job_id": 42, "state": "completed", "ipp_state": 9, "state_reasons": ["job-incoming"], "impressions_completed": 0})
        self.assertEqual(self.client.calls, [("get_job", 42, None)])
        self.client.job_state = 6
        self.assertEqual(printer_print.job_status(42, **self.kwargs())["state"], "processing")

    def test_invalid_job_id(self) -> None:
        for job_id in (0, -1, True, "5", 1.0):
            with self.subTest(job_id=job_id), self.assertRaises(printer_print.PrintRequestError):
                printer_print.job_status(job_id, **self.kwargs())


if __name__ == "__main__":
    unittest.main()
