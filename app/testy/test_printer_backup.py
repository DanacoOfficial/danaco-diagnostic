"""Kopie konfiguracji drukarki (`printer_backup`, `printer_sftp`) na mockach klienta EWS, IPP i warstwy SFTP."""

import fcntl
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import types
import unittest
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest import mock


def _install_interface_stubs() -> None:
    """Zastępcze moduły części A, gdy gałąź `printer/backend-core` nie jest jeszcze scalona (po scaleniu nieużywane)."""
    if importlib.util.find_spec("danaco_diagnostic.printer_ews") is None:
        ews = types.ModuleType("danaco_diagnostic.printer_ews")
        ews.PrinterError = type("PrinterError", (Exception,), {})
        ews.PrinterUnavailable = type("PrinterUnavailable", (ews.PrinterError,), {})
        ews.PrinterAuthError = type("PrinterAuthError", (ews.PrinterError,), {})
        ews.PrinterFormError = type("PrinterFormError", (ews.PrinterError,), {})
        ews.EwsClient = object
        ews.login_check = lambda settings: True
        sys.modules[ews.__name__] = ews
    if importlib.util.find_spec("danaco_diagnostic.printer_ipp") is None:
        ipp = types.ModuleType("danaco_diagnostic.printer_ipp")
        ipp.IppClient = object
        sys.modules[ipp.__name__] = ipp
    if importlib.util.find_spec("danaco_diagnostic.printer_settings") is None:
        settings = types.ModuleType("danaco_diagnostic.printer_settings")
        settings.load = lambda: None
        settings.read_secret = lambda path: Path(path).read_text(encoding="utf-8").rstrip("\n")
        sys.modules[settings.__name__] = settings


_install_interface_stubs()

from danaco_diagnostic import printer_backup, printer_settings, printer_sftp  # noqa: E402
from danaco_diagnostic.printer_ews import PrinterAuthError, PrinterFormError, PrinterUnavailable  # noqa: E402

ENCRYPTION_KEY = "klucz-szyfrowania-proba"
ACCOUNT_PASSWORD = "haslo-konta-proba"
PRINTER_FILE = "AdminBackup_E87660_20261021.backup.zip"
LS_OUTPUT = (
    "sftp> ls -l files\n"
    "-rw-******    1 -        -          277760 Oct 21 06:44 AdminBackup_E87660_20261021.backup.zip\n"
    "drwx******    1 -        -               0 Oct 21 06:40 podkatalog\n"
    "-rw-******    1 -        -              42 Oct 21 06:44 nazwa ze spacja.txt\n"
)


def zip_bytes(text: str = "konfiguracja") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("backup.cfg", text)
    return buffer.getvalue()


@dataclass(frozen=True)
class FakeSettings:
    data_dir: Path
    backup_dir: Path
    backup_encryption_key_file: Path
    backup_account_password_file: Path
    backup_sftp_key: Path
    backup_sftp_known_hosts: Path
    host: str = "10.77.0.10"
    backup_sftp_user: str = "hpbackup"
    backup_sftp_host: str = "10.77.0.10"
    backup_sftp_dir: str = "files"
    backup_unc: str = "\\\\192.168.137.1\\HPBackup"
    backup_unc_domain: str = "DANACO-OFFICIAL"
    backup_unc_user: str = "hpbackup"


class FakeClock:
    def __init__(self) -> None:
        self.value = 1000.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.value

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.value += seconds


class FakeSftp:
    """Katalog `files/` komputera w pamięci; `appear_after` list() wcześniej plik drukarki jeszcze nie istnieje."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.pending: dict[str, bytes] = {}
        self.appear_after = 0
        self.lists = 0
        self.calls: list[tuple[str, str]] = []
        self.download_override: bytes | None = None
        self.remove_error: Exception | None = None

    def list(self) -> list[printer_sftp.RemoteFile]:
        self.lists += 1
        if self.pending and self.lists > self.appear_after:
            self.files.update(self.pending)
            self.pending = {}
        return [printer_sftp.RemoteFile(name, len(data)) for name, data in self.files.items()]

    def download(self, name: str, local: Path) -> None:
        self.calls.append(("download", name))
        local.write_bytes(self.download_override if self.download_override is not None else self.files[name])

    def upload(self, local: Path, name: str) -> None:
        self.calls.append(("upload", name))
        self.files[printer_sftp.validate_name(name)] = local.read_bytes()

    def remove(self, name: str) -> None:
        self.calls.append(("remove", name))
        if self.remove_error:
            raise self.remove_error
        del self.files[name]


@dataclass
class FakeResult:
    ok: bool = True
    status: int = 200
    message: str = "Operacja została wykonana pomyślnie"
    html: str = ""


class FakeEws:
    """Mock `EwsClient`: zapisuje wysłane formularze; `on_submit` symuluje skutek w drukarce."""

    def __init__(self) -> None:
        self.submits: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
        self.result = FakeResult()
        self.enter_error: Exception | None = None
        self.on_submit = None

    def __call__(self, settings: Any) -> "FakeEws":
        return self

    def __enter__(self) -> "FakeEws":
        if self.enter_error:
            raise self.enter_error
        return self

    def __exit__(self, *exc: Any) -> None:
        return None

    def submit_form(self, path: str, changes: dict[str, Any], **kwargs: Any) -> FakeResult:
        self.submits.append((path, dict(changes), kwargs))
        if self.on_submit:
            self.on_submit(changes)
        return self.result


class FakeIpp:
    """Dostępność drukarki z kolejnych wartości `states` (ostatnia powtarzana)."""

    def __init__(self, states: list[bool]) -> None:
        self.states = list(states)

    def __call__(self, settings: Any) -> "FakeIpp":
        return self

    def get_attributes(self, names: list[str]) -> dict[str, Any]:
        up = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        if not up:
            raise PrinterUnavailable("brak odpowiedzi")
        return {"printer-state": "idle"}


class BackupTestBase(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(prefix="printer-backup-")
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        secrets_dir = self.tmp / "secrets"
        secrets_dir.mkdir()
        (secrets_dir / "backup-encryption.key").write_text(ENCRYPTION_KEY + "\n")
        (secrets_dir / "backup-account.password").write_text(ACCOUNT_PASSWORD + "\n")
        self.settings = FakeSettings(
            data_dir=self.tmp / "data", backup_dir=secrets_dir / "backups",
            backup_encryption_key_file=secrets_dir / "backup-encryption.key",
            backup_account_password_file=secrets_dir / "backup-account.password",
            backup_sftp_key=secrets_dir / "backup-sftp.key", backup_sftp_known_hosts=secrets_dir / "backup-sftp.known_hosts")
        self.sftp = FakeSftp()
        self.ews = FakeEws()
        self.ipp = FakeIpp([True])
        self.clock = FakeClock()
        self.login = mock.Mock(return_value=True)
        self.moment = [printer_backup.datetime(2026, 10, 21, 5, 25, 44, tzinfo=printer_backup.timezone.utc)]
        patches = [
            mock.patch.object(printer_backup, "_settings", lambda: self.settings),
            mock.patch.object(printer_backup, "_sftp", lambda settings: self.sftp),
            mock.patch.object(printer_backup, "EwsClient", self.ews),
            mock.patch.object(printer_backup, "IppClient", self.ipp),
            mock.patch.object(printer_backup, "login_check", self.login),
            mock.patch.object(printer_backup, "_monotonic", self.clock.monotonic),
            mock.patch.object(printer_backup, "_sleep", self.clock.sleep),
            mock.patch.object(printer_backup, "_now", lambda: self.moment[0]),
            mock.patch.object(printer_settings, "read_secret", lambda path: Path(path).read_text(encoding="utf-8").rstrip("\n")),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def registry(self) -> dict[str, Any]:
        return json.loads((self.settings.data_dir / "printer" / "backups.json").read_text())

    def printer_writes(self, data: bytes, after_lists: int = 2) -> None:
        def on_submit(changes: dict[str, Any]) -> None:
            self.sftp.pending[PRINTER_FILE] = data
            self.sftp.appear_after = self.sftp.lists + after_lists
        self.ews.on_submit = on_submit

    def add_backup(self, backup_id: str, data: bytes | None = None) -> dict[str, Any]:
        data = data if data is not None else zip_bytes(backup_id)
        self.settings.backup_dir.mkdir(parents=True, exist_ok=True)
        path = self.settings.backup_dir / f"config-backup-{backup_id}.backup.zip"
        path.write_bytes(data)
        entry = {"id": backup_id, "name": path.name, "created_at": "2026-10-01T00:00:00Z", "size": len(data),
                 "sha256": printer_backup.hashlib.sha256(data).hexdigest(), "source": "manual", "actor": "test"}
        entries = self.registry()["backups"] if (self.settings.data_dir / "printer" / "backups.json").exists() else []
        printer_backup._write_registry(self.settings, [*entries, entry])
        return entry


class CreateBackupTest(BackupTestBase):
    def test_success_downloads_registers_and_cleans_computer(self) -> None:
        data = zip_bytes()
        self.printer_writes(data)
        result = printer_backup.create_backup("wlasciciel")
        self.assertEqual(result["id"], "20261021-052544")
        self.assertEqual(result["name"], "config-backup-20261021-052544.backup.zip")
        self.assertEqual(result["sha256"], printer_backup.hashlib.sha256(data).hexdigest())
        self.assertTrue(result["remote_removed"])
        self.assertEqual(self.sftp.files, {})
        path = self.settings.backup_dir / result["name"]
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.settings.data_dir / "printer" / "backups.json").stat().st_mode & 0o777, 0o600)
        entry = self.registry()["backups"][0]
        self.assertEqual((entry["size"], entry["source"], entry["actor"], entry["printer_file"]), (len(data), "manual", "wlasciciel", PRINTER_FILE))
        page, changes, options = self.ews.submits[0]
        self.assertEqual(page, "/hp/device/BackupAndRestore/Index")
        self.assertEqual(changes, {"BackupRestore": "Backup", "CommonFolderPath": "\\\\192.168.137.1\\HPBackup",
                                   "Domain": "DANACO-OFFICIAL", "Username": "hpbackup"})
        self.assertEqual(options, {"button": "FormButtonSubmit", "button_value": "OK", "verify": False,
                                   "extra": {"EncryptionKey": ENCRYPTION_KEY, "Password": ACCOUNT_PASSWORD}})
        self.assertTrue(all(s == printer_backup.POLL_INTERVAL_S for s in self.clock.sleeps))
        self.assertNotIn(ACCOUNT_PASSWORD, json.dumps(result) + json.dumps(self.registry()))
        self.assertEqual(printer_backup.list_backups()[0]["id"], result["id"])

    def test_existing_printer_files_are_ignored(self) -> None:
        self.sftp.files["AdminBackup_E87660_20250101.backup.zip"] = zip_bytes("stara")
        data = zip_bytes("nowa")
        self.printer_writes(data)
        result = printer_backup.create_backup("wlasciciel")
        self.assertEqual(self.registry()["backups"][0]["printer_file"], PRINTER_FILE)
        self.assertEqual(result["size"], len(data))
        self.assertIn("AdminBackup_E87660_20250101.backup.zip", self.sftp.files)

    def test_no_file_within_time_limit(self) -> None:
        with self.assertRaises(printer_backup.BackupError) as raised:
            printer_backup.create_backup("wlasciciel")
        self.assertIn("10 minut", str(raised.exception))
        self.assertGreaterEqual(sum(self.clock.sleeps), printer_backup.BACKUP_WAIT_S)
        self.assertFalse((self.settings.data_dir / "printer" / "backups.json").exists())
        self.assertEqual(list(self.settings.backup_dir.iterdir()), [])

    def test_downloaded_size_mismatch_keeps_computer_file(self) -> None:
        self.printer_writes(zip_bytes())
        self.sftp.download_override = zip_bytes("inna, dluzsza tresc pliku kopii")
        with self.assertRaises(printer_backup.BackupIntegrityError):
            printer_backup.create_backup("wlasciciel")
        self.assertIn(PRINTER_FILE, self.sftp.files)
        self.assertNotIn("remove", [c[0] for c in self.sftp.calls])
        self.assertEqual(list(self.settings.backup_dir.iterdir()), [])
        self.assertFalse((self.settings.data_dir / "printer" / "backups.json").exists())

    def test_sha_confirmation_failure_removes_local_copy(self) -> None:
        self.printer_writes(zip_bytes())
        digests = iter(["a" * 64, "b" * 64])
        with mock.patch.object(printer_backup, "_sha256", lambda path: next(digests)), \
                self.assertRaises(printer_backup.BackupIntegrityError):
            printer_backup.create_backup("wlasciciel")
        self.assertIn(PRINTER_FILE, self.sftp.files)
        self.assertEqual(list(self.settings.backup_dir.iterdir()), [])

    def test_not_a_zip_is_rejected(self) -> None:
        self.printer_writes(b"x" * 100)
        with self.assertRaises(printer_backup.BackupIntegrityError):
            printer_backup.create_backup("wlasciciel")

    def test_ews_rejection(self) -> None:
        self.ews.result = FakeResult(ok=False, status=400, message="Niekompletny formularz")
        with self.assertRaises(PrinterFormError) as raised:
            printer_backup.create_backup("wlasciciel")
        self.assertIn("Niekompletny formularz", str(raised.exception))
        self.assertEqual(self.clock.sleeps, [])

    def test_ews_login_error_propagates(self) -> None:
        self.ews.enter_error = PrinterAuthError("złe hasło")
        with self.assertRaises(PrinterAuthError):
            printer_backup.create_backup("wlasciciel")
        self.assertFalse((self.settings.data_dir / "printer" / "backups.json").exists())

    def test_retention_keeps_ten_newest(self) -> None:
        for day in range(1, 11):
            self.add_backup(f"202610{day:02d}-120000")
        self.printer_writes(zip_bytes())
        result = printer_backup.create_backup("wlasciciel")
        self.assertEqual(result["removed_by_retention"], ["20261001-120000"])
        ids = [e["id"] for e in self.registry()["backups"]]
        self.assertEqual(len(ids), 10)
        self.assertEqual(ids[0], "20261021-052544")
        self.assertNotIn("20261001-120000", ids)
        self.assertFalse((self.settings.backup_dir / "config-backup-20261001-120000.backup.zip").exists())
        self.assertEqual(len(list(self.settings.backup_dir.iterdir())), 10)

    def test_remote_remove_failure_is_a_warning(self) -> None:
        self.printer_writes(zip_bytes())
        self.sftp.remove_error = printer_sftp.SftpError("brak uprawnień")
        result = printer_backup.create_backup("wlasciciel")
        self.assertFalse(result["remote_removed"])
        self.assertTrue(result["warnings"])
        self.assertEqual(len(self.registry()["backups"]), 1)

    def test_long_encryption_key_is_rejected_before_printer(self) -> None:
        self.settings.backup_encryption_key_file.write_text("k" * 33)
        with self.assertRaises(printer_backup.BackupError):
            printer_backup.create_backup("wlasciciel")
        self.assertEqual(self.ews.submits, [])

    def test_missing_secret_file(self) -> None:
        def missing(path: Any) -> str:
            raise ValueError(f"Nie można odczytać pliku sekretu {path}")
        with mock.patch.object(printer_settings, "read_secret", missing), self.assertRaises(printer_backup.BackupError):
            printer_backup.create_backup("wlasciciel")
        self.assertEqual((self.ews.submits, self.sftp.lists), ([], 0))

    def test_unknown_source(self) -> None:
        with self.assertRaises(PrinterFormError):
            printer_backup.create_backup("wlasciciel", source="inne")


class LockTest(BackupTestBase):
    def test_second_operation_in_process_is_refused(self) -> None:
        self.assertTrue(printer_backup._lock.acquire(blocking=False))
        try:
            with self.assertRaises(printer_backup.BackupBusy):
                printer_backup.create_backup("wlasciciel")
        finally:
            printer_backup._lock.release()
        self.assertEqual(self.ews.submits, [])

    def test_operation_in_other_process_is_refused(self) -> None:
        lock_file = self.settings.data_dir / "printer" / "backups.lock"
        lock_file.parent.mkdir(parents=True)
        descriptor = os.open(lock_file, os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, descriptor)
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        self.add_backup("20261020-100000")
        with self.assertRaises(printer_backup.BackupBusy):
            printer_backup.delete_backup("20261020-100000", "wlasciciel")

    def test_parallel_create_runs_once(self) -> None:
        started, release = threading.Event(), threading.Event()

        def slow_submit(changes: dict[str, Any]) -> None:
            started.set()
            release.wait(5)
            self.sftp.pending[PRINTER_FILE] = zip_bytes()
        self.ews.on_submit = slow_submit
        errors: list[Exception] = []
        worker = threading.Thread(target=lambda: printer_backup.create_backup("pierwszy"))
        worker.start()
        started.wait(5)
        try:
            printer_backup.create_backup("drugi")
        except printer_backup.BackupBusy as error:
            errors.append(error)
        release.set()
        worker.join(5)
        self.assertEqual(len(errors), 1)
        self.assertEqual(len(self.ews.submits), 1)


class RegistryTest(BackupTestBase):
    def test_atomic_write_keeps_previous_registry_on_failure(self) -> None:
        self.add_backup("20261020-100000")
        before = (self.settings.data_dir / "printer" / "backups.json").read_bytes()
        with mock.patch("danaco_diagnostic.pliki.os.replace", side_effect=OSError("dysk pełny")), self.assertRaises(OSError):
            printer_backup.delete_backup("20261020-100000", "wlasciciel")
        self.assertEqual((self.settings.data_dir / "printer" / "backups.json").read_bytes(), before)
        self.assertEqual(sorted(p.name for p in (self.settings.data_dir / "printer").iterdir()), ["backups.json", "backups.lock"])
        self.assertTrue((self.settings.backup_dir / "config-backup-20261020-100000.backup.zip").exists())

    def test_corrupted_registry_is_not_overwritten(self) -> None:
        path = self.settings.data_dir / "printer" / "backups.json"
        path.parent.mkdir(parents=True)
        path.write_text("{uszkodzony")
        self.printer_writes(zip_bytes())
        with self.assertRaises(printer_backup.BackupError):
            printer_backup.create_backup("wlasciciel")
        self.assertEqual(path.read_text(), "{uszkodzony")
        self.assertEqual(self.ews.submits, [])

    def test_list_is_newest_first_without_internal_fields(self) -> None:
        self.add_backup("20261019-100000")
        self.add_backup("20261020-100000")
        backups = printer_backup.list_backups()
        self.assertEqual([b["id"] for b in backups], ["20261020-100000", "20261019-100000"])
        self.assertNotIn("printer_file", backups[0])
        self.assertEqual(set(backups[0]) - set(printer_backup.PUBLIC_FIELDS), set())

    def test_empty_registry(self) -> None:
        self.assertEqual(printer_backup.list_backups(), [])

    def test_delete_removes_entry_and_file(self) -> None:
        self.add_backup("20261020-100000")
        self.add_backup("20261019-100000")
        printer_backup.delete_backup("20261020-100000", "wlasciciel")
        self.assertEqual([e["id"] for e in self.registry()["backups"]], ["20261019-100000"])
        self.assertFalse((self.settings.backup_dir / "config-backup-20261020-100000.backup.zip").exists())
        with self.assertRaises(printer_backup.BackupNotFound):
            printer_backup.delete_backup("20261020-100000", "wlasciciel")


class RestoreBackupTest(BackupTestBase):
    def test_success_waits_for_restart_and_login(self) -> None:
        entry = self.add_backup("20261020-100000")
        self.ipp.states = [True, False, False, True]
        result = printer_backup.restore_backup("20261020-100000", "wlasciciel")
        self.assertTrue(result["ok"] and result["restart_observed"] and result["remote_removed"] and result["login_ok"])
        self.assertEqual([c[0] for c in self.sftp.calls], ["upload", "remove"])
        self.assertEqual(self.sftp.files, {})
        page, changes, options = self.ews.submits[0]
        self.assertEqual(changes["BackupRestore"], "Restore")
        self.assertEqual(changes["BackupFileToRestore"], "\\\\192.168.137.1\\HPBackup\\" + entry["name"])
        self.assertEqual(options["extra"], {"EncryptionKey": ENCRYPTION_KEY, "Password": ACCOUNT_PASSWORD})
        self.assertNotIn("Password", changes)
        self.login.assert_called_with(self.settings)
        stored = self.registry()["backups"][0]
        self.assertEqual((stored["restored_by"], stored["restored_at"]), ("wlasciciel", "2026-10-21T05:25:44Z"))
        self.assertTrue((self.settings.backup_dir / entry["name"]).exists())

    def test_without_observed_restart_file_stays_on_computer(self) -> None:
        self.add_backup("20261020-100000")
        result = printer_backup.restore_backup("20261020-100000", "wlasciciel")
        self.assertFalse(result["restart_observed"])
        self.assertFalse(result["remote_removed"])
        self.assertEqual(len(result["warnings"]), 2)

    def test_wrong_sha_stops_before_upload(self) -> None:
        entry = self.add_backup("20261020-100000")
        (self.settings.backup_dir / entry["name"]).write_bytes(zip_bytes("podmieniony"))
        with self.assertRaises(printer_backup.BackupIntegrityError):
            printer_backup.restore_backup("20261020-100000", "wlasciciel")
        self.assertEqual(self.sftp.calls, [])
        self.assertEqual(self.ews.submits, [])

    def test_missing_file(self) -> None:
        entry = self.add_backup("20261020-100000")
        (self.settings.backup_dir / entry["name"]).unlink()
        with self.assertRaises(printer_backup.BackupIntegrityError):
            printer_backup.restore_backup("20261020-100000", "wlasciciel")

    def test_ews_error_keeps_server_copy_and_cleans_computer(self) -> None:
        entry = self.add_backup("20261020-100000")
        self.ews.result = FakeResult(ok=False, status=409, message="Konflikt")
        with self.assertRaises(PrinterFormError):
            printer_backup.restore_backup("20261020-100000", "wlasciciel")
        self.assertTrue((self.settings.backup_dir / entry["name"]).exists())
        self.assertEqual(self.registry()["backups"][0], entry)
        self.assertEqual(self.sftp.files, {})

    def test_printer_not_returning_keeps_everything(self) -> None:
        entry = self.add_backup("20261020-100000")
        self.ipp.states = [False]
        with self.assertRaises(PrinterUnavailable) as raised:
            printer_backup.restore_backup("20261020-100000", "wlasciciel")
        self.assertIn("nienaruszona", str(raised.exception))
        self.assertTrue((self.settings.backup_dir / entry["name"]).exists())
        self.assertIn(entry["name"], self.sftp.files)
        self.assertNotIn("restored_at", self.registry()["backups"][0])

    def test_login_failure_after_return(self) -> None:
        entry = self.add_backup("20261020-100000")
        self.ipp.states = [False, True]
        self.login.return_value = False
        with self.assertRaises(PrinterAuthError):
            printer_backup.restore_backup("20261020-100000", "wlasciciel")
        self.assertTrue((self.settings.backup_dir / entry["name"]).exists())

    def test_upload_size_mismatch(self) -> None:
        self.add_backup("20261020-100000")
        self.sftp.upload = lambda local, name: self.sftp.files.__setitem__(name, b"x")
        with self.assertRaises(printer_backup.BackupIntegrityError):
            printer_backup.restore_backup("20261020-100000", "wlasciciel")
        self.assertEqual(self.ews.submits, [])
        self.assertEqual(self.sftp.files, {})

    def test_invalid_and_unknown_ids(self) -> None:
        for bad in ("../../etc/passwd", "20261020-1000", "20261020-100000/../x", "", None, "20261020_100000"):
            with self.subTest(bad=bad), self.assertRaises(printer_backup.BackupNotFound):
                printer_backup.restore_backup(bad, "wlasciciel")
        with self.assertRaises(printer_backup.BackupNotFound):
            printer_backup.restore_backup("20261020-100000", "wlasciciel")
        with self.assertRaises(printer_backup.BackupNotFound):
            printer_backup.delete_backup("../x", "wlasciciel")


class ChecklistTest(BackupTestBase):
    def test_steps_include_script_with_checksum(self) -> None:
        steps = printer_backup.restore_checklist()
        self.assertEqual(len({s["id"] for s in steps}), len(steps))
        script = next(s for s in steps if s["kind"] == "script")["script"]
        resource = printer_backup.RESOURCES / "komputer-biuro-odtworzenie.ps1"
        self.assertTrue(resource.is_file())
        self.assertEqual(script["sha256"], printer_backup.hashlib.sha256(resource.read_bytes()).hexdigest())
        self.assertTrue((Path(printer_backup.__file__).parents[2] / script["path"]).is_file())
        text = json.dumps(steps, ensure_ascii=False)
        self.assertIn("192.168.137.1", text)
        self.assertNotIn(ACCOUNT_PASSWORD, text)
        self.assertNotIn(ENCRYPTION_KEY, text)


class SftpClientTest(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = FakeSettings(
            data_dir=Path("/srv/data"), backup_dir=Path("/srv/secrets/backups"),
            backup_encryption_key_file=Path("/srv/secrets/key"), backup_account_password_file=Path("/srv/secrets/password"),
            backup_sftp_key=Path("/srv/secrets/backup-sftp.key"), backup_sftp_known_hosts=Path("/srv/secrets/backup-sftp.known_hosts"))
        self.calls: list[tuple[list[str], dict[str, Any]]] = []
        self.reply = subprocess.CompletedProcess([], 0, "", "")

    def runner(self, arguments: list[str], **options: Any) -> subprocess.CompletedProcess:
        self.calls.append((arguments, options))
        return self.reply

    def client(self, **changes: Any) -> printer_sftp.SftpClient:
        settings = FakeSettings(**{**self.settings.__dict__, **changes})
        return printer_sftp.SftpClient(settings, runner=self.runner)

    def test_command_pins_host_key_and_uses_key_path(self) -> None:
        self.client().remove("plik.backup.zip")
        arguments, options = self.calls[0]
        self.assertEqual(arguments[:3], ["sftp", "-b", "-"])
        self.assertEqual(arguments[arguments.index("-i") + 1], "/srv/secrets/backup-sftp.key")
        for option in ("IdentitiesOnly=yes", "BatchMode=yes", "StrictHostKeyChecking=yes", "ConnectTimeout=10",
                       "UserKnownHostsFile=/srv/secrets/backup-sftp.known_hosts"):
            self.assertIn(option, arguments)
        self.assertEqual(arguments[-1], "hpbackup@10.77.0.10")
        self.assertNotIn("shell", options)
        self.assertEqual(options["input"], 'rm "files/plik.backup.zip"\n')
        self.assertEqual(options["umask"], 0o077)

    def test_operations_batch(self) -> None:
        client = self.client()
        client.download("a.zip", Path("/srv/secrets/backups/.a.part"))
        client.upload(Path("/srv/secrets/backups/b.zip"), "b.zip")
        self.assertEqual(self.calls[0][1]["input"], 'get "files/a.zip" "/srv/secrets/backups/.a.part"\n')
        self.assertEqual(self.calls[1][1]["input"], 'put "/srv/secrets/backups/b.zip" "files/b.zip"\n')

    def test_list_parses_windows_openssh_output(self) -> None:
        self.reply = subprocess.CompletedProcess([], 0, LS_OUTPUT, "")
        files = self.client().list()
        self.assertEqual(files, [printer_sftp.RemoteFile(PRINTER_FILE, 277760)])
        self.assertEqual(self.calls[0][1]["input"], 'ls -l "files"\n')

    def test_errors(self) -> None:
        self.reply = subprocess.CompletedProcess([], 255, "", "ssh: connect to host 10.77.0.10 port 22: Connection timed out\n")
        with self.assertRaises(printer_sftp.SftpUnavailable) as raised:
            self.client().list()
        self.assertIsInstance(raised.exception, PrinterUnavailable)
        self.reply = subprocess.CompletedProcess([], 1, "", "remote rm \"/files/x\": No such file or directory\n")
        with self.assertRaises(printer_sftp.SftpError):
            self.client().remove("x")

    def test_timeout_is_unavailable(self) -> None:
        def timeout(arguments: list[str], **options: Any) -> subprocess.CompletedProcess:
            raise subprocess.TimeoutExpired(arguments, 1)
        with self.assertRaises(printer_sftp.SftpUnavailable):
            printer_sftp.SftpClient(self.settings, runner=timeout).list()

    def test_name_validation(self) -> None:
        for bad in ("../x", "a/b", "-oProxyCommand=x", ".ukryty", "x y", "a\nrm b", "a\"b", "", "a..b", "a\\b", None, "x" * 200):
            with self.subTest(bad=bad), self.assertRaises(printer_sftp.SftpError):
                self.client().remove(bad)
        self.assertEqual(self.calls, [])
        self.assertEqual(printer_sftp.validate_name(PRINTER_FILE), PRINTER_FILE)

    def test_settings_validation(self) -> None:
        for changes in ({"backup_sftp_dir": "../x"}, {"backup_sftp_dir": "/files"}, {"backup_sftp_user": "-oX"},
                        {"backup_sftp_host": "-oProxyCommand=x"}, {"backup_sftp_key": Path("klucz")},
                        {"backup_sftp_known_hosts": Path('/a"b')}):
            with self.subTest(changes=changes), self.assertRaises(printer_sftp.SftpError):
                self.client(**changes).remove("x.zip")
        self.assertEqual(self.calls, [])
        with self.assertRaises(printer_sftp.SftpError):
            self.client().download("x.zip", Path("wzgledna"))


if __name__ == "__main__":
    unittest.main()
