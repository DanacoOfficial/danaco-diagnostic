# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor konfiguracji drukarki i zmiana hasła administratora na mocku klienta EWS (bez prawdziwej drukarki)."""

import contextlib
import dataclasses
import io
import json
import logging
import os
import stat
import tempfile
import traceback
import unittest
from html import escape
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from danaco_diagnostic import printer_config, printer_ews, printer_settings

PrinterAuthError = printer_config.PrinterAuthError
PrinterFormError = printer_config.PrinterFormError
PrinterUnavailable = printer_config.PrinterUnavailable
OLD_PASSWORD = "12345678"
PRINT_PAGE = "/hp/device/DefaultPrintOptions/Index"


@dataclasses.dataclass
class FakeField:
    name: str
    kind: str
    value: str | None
    label: str
    options: tuple[tuple[str, str], ...] = ()


@dataclasses.dataclass
class FakePage:
    action: str
    fields: list[FakeField]
    jetdirect: bool = False
    ignored: set[str] = dataclasses.field(default_factory=set)


def _render_field(f: FakeField, upper: bool) -> str:
    fid = "id_" + f.name
    tag_input, tag_label = ("INPUT", "LABEL") if upper else ("input", "label")
    checked = " CHECKED" if upper else " checked"
    if f.kind in ("text", "number"):
        return (f'<{tag_label} for="{fid}">{escape(f.label)}:</{tag_label}><{tag_input} type="{f.kind}" id="{fid}" '
                f'name="{f.name}" value="{escape(f.value or "")}" maxlength="40">')
    if f.kind == "checkbox":
        mark = checked if f.value else ""
        return (f'<{tag_input} type="checkbox" id="{fid}" name="{f.name}" onClick="CountChecked()"{mark}>'
                f'<{tag_label} for="{fid}">{escape(f.label)}</{tag_label}>')
    if f.kind == "select":
        opts = "".join(f'<option value="{v}"{" selected" if v == f.value else ""}>{escape(t)}</option>' for v, t in f.options)
        return f'<label for="{fid}">{escape(f.label)}</label><select id="{fid}" name="{f.name}">{opts}</select>'
    if f.kind == "radio":
        return "".join(f'<input type="radio" id="{fid}_{v}" name="{f.name}" value="{v}"{checked if v == f.value else ""}>'
                       f'<label for="{fid}_{v}">{escape(t)}</label>' for v, t in f.options)
    if f.kind == "textarea":
        return f'<label for="{fid}">{escape(f.label)}</label><textarea id="{fid}" name="{f.name}">{escape(f.value or "")}</textarea>'
    opts = "".join(f"<OPTION value={v}>{t}" for v, t in f.options)
    return f'<INPUT type="hidden" name="cipherList" value=""><SELECT id="destinationSelect" name="dest" MULTIPLE>{opts}</SELECT>'


def render_page(page: FakePage) -> str:
    """HTML jak w EWS: akcja z `&#47;`, etykiety <label>, pola hasła i PIN, ukryty CSRF; strony Jetdirect wielkimi literami."""
    form = "FORM" if page.jetdirect else "form"
    action = page.action if page.jetdirect else page.action.replace("/", "&#47;")
    button = ('<INPUT type="submit" name="Apply" value="Apply">' if page.jetdirect
              else '<input type="submit" name="FormButtonSubmit" id="FormButtonSubmit" value="Zastosuj">')
    return "".join([
        '<html><body><form action="/hp/device/SearchResult/Index" method="get"><input name="q"></form>',
        f'<{form} method="post" ACTION="{action}">',
        '<input type="hidden" name="CSRFToken" value="tok">',
        '<input type="password" name="AdminPassword" value="********">',
        '<input type="text" name="ServicePin" value="1234">',
        *(_render_field(f, page.jetdirect) for f in page.fields),
        button, f"</{form}></body></html>",
    ])


class FakePrinter:
    def __init__(self) -> None:
        self.password = OLD_PASSWORD
        self.available = True
        self.ignore_password_change = False
        self.reject_submit = False
        self.leak_in_errors = False
        self.fail_after_change = False
        self.submits: list[dict[str, Any]] = []
        self.password_changes = 0
        self.pages: dict[str, FakePage] = {
            PRINT_PAGE: FakePage("/hp/device/DefaultPrintOptions/Save", [
                FakeField("NumberOfCopies", "number", "1", "Liczba kopii"),
                FakeField("JobName", "text", "Zlecenie", "Nazwa zlecenia"),
                FakeField("HolePunch", "select", "LeftTwoPointDin", "Dziurkacz",
                          (("None", "Żaden"), ("LeftTwoPointDin", "2 po lewej"))),
                FakeField("Staples", "select", "TopLeftOnePointAny", "Zszywka",
                          (("None", "Żadne"), ("TopLeftOnePointAny", "Lewy górny narożnik"))),
                FakeField("AutofitPdf", "checkbox", "on", "Dopasuj PDF"),
                FakeField("EdgeToEdge", "checkbox", None, "Od krawędzi do krawędzi"),
                FakeField("PrintSides", "radio", "Duplex", "Strony", (("Simplex", "Jednostronnie"), ("Duplex", "Dwustronnie"))),
                FakeField("Footer", "textarea", "linia 1\nlinia 2", "Stopka"),
            ]),
            "/application_param.htm": FakePage("/application_param.htm/config", [
                FakeField("IP_Telnet", "checkbox", "on", "Telnet"),
                FakeField("IP_FTP", "checkbox", None, "FTP"),
            ], jetdirect=True),
            "/secure_comm.html": FakePage("/secure_comm.html/config", [
                FakeField("MinTLSversionList", "select", "TLS10", "Minimalna wersja TLS", (("TLS10", "TLS 1.0"), ("TLS12", "TLS 1.2"))),
                FakeField("dest", "cipher", None, "", (("c1", "AES128"), ("c2", "AES256"))),
            ], jetdirect=True),
            "/hp/device/Trap/Index": FakePage("/hp/device/ResetFactoryDefaults/Save", [FakeField("Name", "text", "a", "Nazwa")]),
        }

    def form(self, path: str, action: str | None = None) -> printer_ews.EwsForm:
        form = printer_ews.select_form(printer_ews.parse_forms(render_page(self.pages[path])), action)
        assert form is not None
        return form

    def submit(self, path: str, changes: dict[str, Any], **kwargs: Any) -> SimpleNamespace:
        self.submits.append({"path": path, "changes": dict(changes), **kwargs})
        if self.reject_submit:
            return SimpleNamespace(ok=False, status=400, message="Wartość nieprawidłowa", html="")
        page = self.pages[path]
        for f in page.fields:
            if f.name in changes and f.name not in page.ignored:
                f.value = changes[f.name]
        mismatched = [n for n in changes if n in page.ignored]
        return SimpleNamespace(ok=not mismatched, status=200, message="Operacja została wykonana pomyślnie", html="",
                               mismatched=mismatched)


class FakeEwsClient:
    def __init__(self, printer: FakePrinter, settings: Any) -> None:
        self.printer = printer
        self.settings = settings

    def __enter__(self) -> "FakeEwsClient":
        if not self.printer.available:
            raise PrinterUnavailable("Drukarka nie odpowiada")
        if printer_config.printer_settings.read_secret(self.settings.admin_password_file) != self.printer.password:
            raise PrinterAuthError("Logowanie odrzucone")
        return self

    def __exit__(self, *_exc: Any) -> None:
        return None

    def get_page(self, path: str) -> str:
        return render_page(self.printer.pages[path])

    def read_form(self, path: str, action: str | None = None) -> printer_ews.EwsForm:
        return self.printer.form(path, action)

    def submit_form(self, path: str, changes: dict[str, Any], **kwargs: Any) -> SimpleNamespace:
        return self.printer.submit(path, changes, **kwargs)

    def change_admin_password(self, new_password: str) -> None:
        self.printer.password_changes += 1
        if self.printer.leak_in_errors:
            raise PrinterFormError(f"Odrzucono hasło {new_password}")
        if not self.printer.ignore_password_change:
            self.printer.password = new_password
        if self.printer.fail_after_change:
            self.printer.available = False


class PrinterConfigTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.secrets_dir = root / "secrets"
        self.secrets_dir.mkdir()
        self.password_file = self.secrets_dir / "admin.password"
        self.password_file.write_text(OLD_PASSWORD + "\n", encoding="utf-8")
        os.chmod(self.password_file, 0o640)
        self.settings = printer_settings.PrinterSettings(
            admin_password_file=self.password_file, data_dir=root / "data",
            forbidden_config_paths=(*printer_settings.DEFAULT_FORBIDDEN_CONFIG_PATHS, "/hp/device/Custom/Locked"))
        self.printer = FakePrinter()
        self.login_results: list[Any] = []
        self.client_calls = 0
        self.login_hook: Any = None
        patches = (
            mock.patch.object(printer_config, "EwsClient", self._client),
            mock.patch.object(printer_config, "login_check", self._login_check),
            mock.patch.object(printer_config.printer_settings, "load", lambda: self.settings),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def _client(self, settings: Any) -> FakeEwsClient:
        self.client_calls += 1
        return FakeEwsClient(self.printer, settings)

    def _login_check(self, settings: Any) -> bool:
        if self.login_hook is not None:
            self.login_hook(settings)
        if self.login_results:
            result = self.login_results.pop(0)
            if isinstance(result, Exception):
                raise result
            return result
        if not self.printer.available:
            raise PrinterUnavailable("Drukarka nie odpowiada")
        return printer_config.printer_settings.read_secret(settings.admin_password_file) == self.printer.password

    def history_lines(self) -> list[dict[str, Any]]:
        path = self.settings.data_dir / "printer" / "config-history.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def field_value(self, path: str, name: str) -> str | None:
        return next(f.value for f in self.printer.pages[path].fields if f.name == name)


class TestGroupsAndRead(PrinterConfigTestCase):
    def test_groups_cover_views_and_lock_forbidden_pages(self) -> None:
        groups = printer_config.list_groups()
        labels = [g["label"] for g in groups]
        self.assertEqual(labels[:8], ["Druk i kopiowanie", "Skanowanie i zestawy", "Panel i ekran główny", "Poczta i alarmy",
                                      "Zabezpieczenia i protokoły", "Czas i energia", "Materiały i podajniki", "Ogólne"])
        pages = {p["path"]: p for g in groups for p in g["pages"]}
        for path in ("/hp/device/DefaultPrintOptions/Index", "/hp/device/Copy/Index", "/hp/device/TrayManager/Index",
                     "/hp/device/ManageSupplies/Index", "/hp/device/BasicSend/Index", "/hp/device/Usb/Index",
                     "/hp/device/Folder/Index", "/hp/device/DisplaySettings/Index", "/hp/device/GeneralSecurity/Index",
                     "/hp/device/DateAndTime/Index", "/hp/device/SleepSchedule/Index", "/hp/device/AutoSend/Index",
                     "/hp/device/Alerts/Index", "/application_param.htm", "/snmp_creds.html", "/secure_comm.html"):
            self.assertTrue(pages[path]["editable"], path)
        locked = {p["path"] for p in groups[-1]["pages"]}
        self.assertEqual(groups[-1]["id"], "locked")
        for path in ("/tcpipv4.htm", "/tcpipv6.htm", "/network_id.htm", "/config_pro.htm", "/tcp_param.htm",
                     "/hp/device/ResetFactoryDefaults", "/hp/device/FirmwareUpgrade",
                     "/hp/device/PageRedirect/Index?id=firmwareupgrade", "/hp/device/BackupAndRestore",
                     "/hp/device/ImportClone", "/hp/device/Custom/Locked"):
            self.assertIn(path, locked)
        self.assertFalse(pages["/hp/device/QuickSets/Index"]["editable"])

    def test_read_page_converts_form_without_secrets(self) -> None:
        page = printer_config.read_page(PRINT_PAGE)
        self.assertEqual(page["form_action"], "/hp/device/DefaultPrintOptions/Save")
        self.assertTrue(page["editable"])
        fields = {f["name"]: f for f in page["fields"]}
        self.assertEqual(list(fields), ["NumberOfCopies", "JobName", "HolePunch", "Staples", "AutofitPdf", "EdgeToEdge",
                                        "PrintSides", "Footer"])
        self.assertNotIn("AdminPassword", fields)
        self.assertNotIn("ServicePin", fields)
        self.assertNotIn("CSRFToken", fields)
        self.assertEqual(fields["NumberOfCopies"]["type"], "number")
        self.assertEqual(fields["NumberOfCopies"]["label"], "Liczba kopii")
        self.assertEqual(fields["JobName"]["type"], "text")
        self.assertEqual(fields["HolePunch"]["type"], "select")
        self.assertEqual(fields["HolePunch"]["value"], "LeftTwoPointDin")
        self.assertEqual(fields["HolePunch"]["options"], [{"value": "None", "label": "Żaden"},
                                                          {"value": "LeftTwoPointDin", "label": "2 po lewej"}])
        self.assertEqual(fields["AutofitPdf"]["type"], "checkbox")
        self.assertEqual(fields["AutofitPdf"]["value"], "on")
        self.assertIsNone(fields["EdgeToEdge"]["value"])
        self.assertEqual(fields["EdgeToEdge"]["label"], "Od krawędzi do krawędzi")
        self.assertEqual(fields["PrintSides"]["type"], "radio")
        self.assertEqual(fields["PrintSides"]["value"], "Duplex")
        self.assertEqual([o["label"] for o in fields["PrintSides"]["options"]], ["Jednostronnie", "Dwustronnie"])
        self.assertEqual(fields["Footer"]["type"], "textarea")
        self.assertEqual(fields["Footer"]["value"], "linia 1\nlinia 2")
        self.assertEqual(json.loads(json.dumps(page)), page)

    def test_read_jetdirect_page_with_uppercase_markup(self) -> None:
        page = printer_config.read_page("/application_param.htm")
        fields = {f["name"]: f for f in page["fields"]}
        self.assertEqual(fields["IP_Telnet"]["value"], "on")
        self.assertEqual(fields["IP_Telnet"]["label"], "Telnet")
        self.assertIsNone(fields["IP_FTP"]["value"])

    def test_read_forbidden_page_is_marked_read_only(self) -> None:
        self.assertFalse(printer_config.read_page("/hp/device/Trap/Index")["editable"])


class TestApplyChanges(PrinterConfigTestCase):
    def test_forbidden_and_malformed_paths_are_rejected_before_printer_access(self) -> None:
        for path in ("/tcpipv4.htm", "/TCPIPV4.HTM/config", "/network_id.htm", "/hp/device/ResetFactoryDefaults",
                     "/hp/device/resetfactorydefaults/Save", "/hp/device/PageRedirect/Index?id=firmwareupgrade",
                     "/hp/device/BackupAndRestore/Index", "/hp/device/ImportClone/Index", "/hp/device/Custom/Locked/Index",
                     "/hp/device/QuickSets/Index", "/hp/../tcpipv4.htm", "http://x/hp", "//tcpipv4.htm", "/a%2e%2e", None):
            with self.subTest(path=path), self.assertRaises(PrinterFormError):
                printer_config.apply_changes(path, {"X": "1"}, "admin")
        self.assertEqual(self.client_calls, 0)
        self.assertEqual(self.history_lines(), [])

    def test_form_posting_to_forbidden_action_is_rejected(self) -> None:
        with self.assertRaises(PrinterFormError):
            printer_config.apply_changes("/hp/device/Trap/Index", {"Name": "b"}, "admin")
        self.assertEqual(self.printer.submits, [])

    def test_unknown_hidden_secret_and_invalid_values_are_rejected(self) -> None:
        cases = ({"Unknown": "1"}, {"CSRFToken": "x"}, {"AdminPassword": "x"}, {"ServicePin": "1"},
                 {"HolePunch": "Everywhere"}, {"PrintSides": "Triple"}, {"AutofitPdf": "yes"},
                 {"NumberOfCopies": "dwa"}, {"JobName": "a\nb"}, {"JobName": "x" * 41}, {"JobName": 1.5}, {})
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(PrinterFormError):
                printer_config.apply_changes(PRINT_PAGE, changes, "admin")
        self.assertEqual(self.printer.submits, [])
        self.assertEqual(self.history_lines(), [])

    def test_apply_saves_history_submits_and_verifies(self) -> None:
        result = printer_config.apply_changes(PRINT_PAGE, {"HolePunch": "None", "AutofitPdf": False, "EdgeToEdge": True,
                                                           "Staples": "TopLeftOnePointAny"}, "admin")
        self.assertTrue(result["ok"])
        self.assertEqual(result["verified"], {"HolePunch": "None", "AutofitPdf": None, "EdgeToEdge": "on"})
        self.assertEqual(result["mismatches"], {})
        submit = self.printer.submits[0]
        self.assertEqual(submit["changes"], {"HolePunch": "None", "AutofitPdf": None, "EdgeToEdge": "on"})
        self.assertEqual(submit["remove"], [])
        self.assertEqual((submit["button"], submit["button_value"], submit["action"]),
                         ("FormButtonSubmit", "Zastosuj", "/hp/device/DefaultPrintOptions/Save"))
        entry = printer_config.history()[0]
        self.assertEqual(entry["id"], result["entry_id"])
        self.assertEqual(entry["status"], "verified")
        self.assertEqual(entry["actor"], "admin")
        self.assertEqual(entry["path"], PRINT_PAGE)
        self.assertEqual(entry["changes"], {"HolePunch": {"before": "LeftTwoPointDin", "after": "None"},
                                            "AutofitPdf": {"before": "on", "after": None},
                                            "EdgeToEdge": {"before": None, "after": "on"}})
        self.assertEqual([line.get("status") for line in self.history_lines()], ["pending", "verified"])

    def test_unchanged_values_do_not_write(self) -> None:
        result = printer_config.apply_changes(PRINT_PAGE, {"HolePunch": "LeftTwoPointDin"}, "admin")
        self.assertEqual(result, {"ok": True, "verified": {}, "mismatches": {}, "entry_id": None})
        self.assertEqual(self.printer.submits, [])

    def test_mismatch_after_save_is_an_error(self) -> None:
        self.printer.pages[PRINT_PAGE].ignored.add("Staples")
        with self.assertRaises(printer_config.ConfigVerificationError) as raised:
            printer_config.apply_changes(PRINT_PAGE, {"Staples": "None", "HolePunch": "None"}, "admin")
        self.assertIsInstance(raised.exception, PrinterFormError)
        self.assertEqual(raised.exception.result["mismatches"], {"Staples": {"expected": "None", "actual": "TopLeftOnePointAny"}})
        self.assertEqual(raised.exception.result["verified"], {"HolePunch": "None"})
        self.assertEqual(printer_config.history()[0]["status"], "mismatch")

    def test_rejected_save_is_an_error(self) -> None:
        self.printer.reject_submit = True
        with self.assertRaises(PrinterFormError) as raised:
            printer_config.apply_changes(PRINT_PAGE, {"HolePunch": "None"}, "admin")
        self.assertIn("Wartość nieprawidłowa", str(raised.exception))
        self.assertEqual(printer_config.history()[0]["status"], "rejected")

    def test_secure_comm_sends_cipher_list_and_jetdirect_button(self) -> None:
        printer_config.apply_changes("/secure_comm.html", {"MinTLSversionList": "TLS12"}, "admin")
        submit = self.printer.submits[0]
        self.assertEqual(submit["extra"], {"cipherList": "c1,c2"})
        self.assertEqual(submit["remove"], ["cipherList"])
        self.assertEqual((submit["button"], submit["button_value"]), ("Apply", "Apply"))
        self.assertEqual(submit["action"], "/secure_comm.html/config")


class TestHistoryAndRevert(PrinterConfigTestCase):
    def test_revert_restores_previous_values_with_own_entry(self) -> None:
        first = printer_config.apply_changes(PRINT_PAGE, {"HolePunch": "None", "AutofitPdf": None, "JobName": "Nowe"}, "admin")
        result = printer_config.revert(first["entry_id"], "drugi")
        self.assertTrue(result["ok"])
        self.assertEqual(self.field_value(PRINT_PAGE, "HolePunch"), "LeftTwoPointDin")
        self.assertEqual(self.field_value(PRINT_PAGE, "AutofitPdf"), "on")
        self.assertEqual(self.field_value(PRINT_PAGE, "JobName"), "Zlecenie")
        entries = printer_config.history()
        self.assertEqual([e["kind"] for e in entries], ["revert", "apply"])
        self.assertEqual(entries[0]["revert_of"], first["entry_id"])
        self.assertEqual(entries[0]["actor"], "drugi")
        self.assertEqual(entries[0]["changes"]["HolePunch"], {"before": "None", "after": "LeftTwoPointDin"})
        self.assertEqual(len(printer_config.history(limit=1)), 1)

    def test_revert_rejects_unknown_entry(self) -> None:
        for entry_id in ("20260101T000000-abcdef", "../x", None):
            with self.subTest(entry_id=entry_id), self.assertRaises(PrinterFormError):
                printer_config.revert(entry_id, "admin")

    def test_history_skips_damaged_lines(self) -> None:
        printer_config.apply_changes(PRINT_PAGE, {"HolePunch": "None"}, "admin")
        path = self.settings.data_dir / "printer" / "config-history.jsonl"
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("{niepełny wpis\n")
        self.assertEqual(len(printer_config.history()), 1)


class TestPassword(PrinterConfigTestCase):
    def assert_no_secret(self, texts: list[str], *values: str) -> None:
        for text in texts:
            for value in values:
                self.assertNotIn(value, text)

    def staged_files(self) -> list[str]:
        return sorted(p.name for p in self.secrets_dir.iterdir() if p.name != "admin.password")

    def test_change_password_success_writes_file_atomically(self) -> None:
        seen: list[tuple[str, list[str]]] = []
        self.login_hook = lambda s: seen.append((self.password_file.read_text(encoding="utf-8"), self.staged_files()))
        log_stream = io.StringIO()
        handler = logging.StreamHandler(log_stream)
        logging.getLogger().addHandler(handler)
        self.addCleanup(logging.getLogger().removeHandler, handler)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            result = printer_config.change_password("admin")
        new = self.password_file.read_text(encoding="utf-8").strip()
        self.assertEqual(new, self.printer.password)
        self.assertGreaterEqual(len(new), 20)
        self.assertTrue(new.isalnum() and new.isascii())
        self.assertEqual(stat.S_IMODE(self.password_file.stat().st_mode), 0o640)
        self.assertEqual(seen[0][0], OLD_PASSWORD + "\n")
        self.assertEqual(len(seen[0][1]), 1)
        self.assertEqual(self.staged_files(), [])
        self.assertEqual(set(result), {"ok", "changed_at"})
        self.assert_no_secret([json.dumps(result), log_stream.getvalue(), out.getvalue()], new, OLD_PASSWORD)
        meta = json.loads((self.settings.data_dir / "printer" / "password-meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["changed_at"], result["changed_at"])
        self.assertEqual(printer_config.password_status(), {"set": True, "changed_at": result["changed_at"]})

    def test_failed_verification_rolls_back_through_new_session(self) -> None:
        self.login_results = [False]
        with mock.patch.object(printer_config, "reset_auth_backoff") as reset, self.assertRaises(PrinterAuthError) as raised:
            printer_config.change_password("admin")
        self.assertGreaterEqual(reset.call_count, 3)
        self.assertEqual(self.printer.password, OLD_PASSWORD)
        self.assertEqual(self.printer.password_changes, 2)
        self.assertEqual(self.password_file.read_text(encoding="utf-8"), OLD_PASSWORD + "\n")
        self.assertEqual(self.staged_files(), [])
        self.assertIn("poprzednie hasło", str(raised.exception))
        self.assertEqual(printer_config.password_status()["changed_at"], None)

    def test_change_ignored_by_printer_keeps_old_password(self) -> None:
        self.printer.ignore_password_change = True
        with self.assertRaises(PrinterAuthError):
            printer_config.change_password("admin")
        self.assertEqual(self.printer.password, OLD_PASSWORD)
        self.assertEqual(self.password_file.read_text(encoding="utf-8"), OLD_PASSWORD + "\n")
        self.assertEqual(self.staged_files(), [])

    def test_unknown_state_keeps_new_password_next_to_old(self) -> None:
        self.printer.fail_after_change = True
        with self.assertRaises(PrinterUnavailable) as raised:
            printer_config.change_password("admin")
        self.assertEqual(self.password_file.read_text(encoding="utf-8"), OLD_PASSWORD + "\n")
        self.assertEqual(self.staged_files(), ["admin.password.unverified"])
        kept = self.secrets_dir / "admin.password.unverified"
        self.assertEqual(kept.read_text(encoding="utf-8").strip(), self.printer.password)
        self.assertEqual(stat.S_IMODE(kept.stat().st_mode), 0o640)
        self.assert_no_secret([str(raised.exception)], self.printer.password, OLD_PASSWORD)

    def test_password_never_leaks_through_exception(self) -> None:
        self.printer.leak_in_errors = True
        with self.assertRaises(PrinterFormError) as raised:
            printer_config.change_password("admin")
        text = "".join(traceback.format_exception(raised.exception))
        self.assertIn("***", str(raised.exception))
        self.assertTrue(raised.exception.__suppress_context__)
        self.assertIsNone(raised.exception.__cause__)
        candidates = [line for line in text.split() if len(line) >= 20 and line.isalnum()]
        self.assertEqual(candidates, [])
        self.assertEqual(self.password_file.read_text(encoding="utf-8"), OLD_PASSWORD + "\n")
        self.assertEqual(self.staged_files(), [])

    def test_wrong_old_password_changes_nothing(self) -> None:
        self.printer.password = "inne-haslo"
        with self.assertRaises(PrinterAuthError):
            printer_config.change_password("admin")
        self.assertEqual(self.printer.password_changes, 0)
        self.assertEqual(self.staged_files(), [])

    def test_unwritable_directory_stops_before_printer(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root pomija prawa katalogu")
        os.chmod(self.secrets_dir, 0o500)
        self.addCleanup(os.chmod, self.secrets_dir, 0o700)
        with self.assertRaises(printer_config.PrinterError):
            printer_config.change_password("admin")
        self.assertEqual(self.client_calls, 0)
        self.assertEqual(self.printer.password, OLD_PASSWORD)

    def test_password_status_without_file(self) -> None:
        self.password_file.unlink()
        self.assertEqual(printer_config.password_status(), {"set": False, "changed_at": None})
        with self.assertRaises(PrinterAuthError):
            printer_config.change_password("admin")


if __name__ == "__main__":
    unittest.main()
