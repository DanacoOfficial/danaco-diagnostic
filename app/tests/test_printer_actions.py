# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Akcje `printer.*` w oknie potwierdzenia: walidacja celu, opis, wykonanie, zadania w tle kopii, audyt, import kopii i trasy integracji."""

import json
import os
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import actions, printer_actions, printer_backup, printer_config, printer_print, printer_settings, printer_tasks
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.printer_backup import BackupBusy, BackupIntegrityError, BackupNotFound
from danaco_diagnostic.printer_ews import PrinterAuthError, PrinterUnavailable
from danaco_diagnostic.authentication import BladAkcji

from .mock_printer import printer_settings_for
from .base import LIMIT_AWARYJNY_S, czekaj_az
from .test_printer_routes import PodstawaTrasDrukarki


class Kontekst:
    zrodlo_zadania = "10.77.0.2"


class Ustawienia:
    serwer = "danaco-server"


def zip_bytes(text: str = "konfiguracja") -> bytes:
    with tempfile.SpooledTemporaryFile() as handle:
        with zipfile.ZipFile(handle, "w") as archive:
            archive.writestr("config.xml", text)
        handle.seek(0)
        return handle.read()


def inline_spawn(target: Any, name: str) -> None:
    del name
    target()


class PodstawaDrukarki(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.katalog = Path(temp.name)
        self.sekrety = self.katalog / "hp-printer"
        self.sekrety.mkdir()
        self.settings = printer_settings_for(self.katalog, backup_dir=self.sekrety / "backups")
        printer_settings.configure(self.settings)
        self.addCleanup(printer_settings.configure, None)
        printer_tasks.forget_cache()
        self.addCleanup(printer_tasks.forget_cache)
        self.wpisy: list[tuple[int, str]] = []
        patch = mock.patch.object(printer_actions, "dziennik", Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t))))
        patch.start()
        self.addCleanup(patch.stop)


class TestWalidacjiCelu(unittest.TestCase):
    def test_poprawne_cele(self) -> None:
        przypadki = {
            printer_actions.BACKUP_CREATE: (None, {}),
            printer_actions.PASSWORD_CHANGE: ({}, {}),
            printer_actions.BACKUP_RESTORE: ({"id": "20261021-052544"}, {"id": "20261021-052544"}),
            printer_actions.BACKUP_DELETE: ({"id": "20261021-052544"}, {"id": "20261021-052544"}),
            printer_actions.BACKUP_IMPORT: ({}, {"name": printer_actions.IMPORT_DEFAULT_NAME}),
            printer_actions.PRINT: ({"file_id": "/x/a.pdf", "preset": "a4-duplex"}, {"file_id": "/x/a.pdf", "preset": "a4-duplex", "copies": 1}),
            printer_actions.CONFIG_APPLY: ({"path": "/hp/device/Copy/Index", "changes": {"Pole": "1", "Znacznik": None}},
                                           {"path": "/hp/device/Copy/Index", "changes": {"Pole": "1", "Znacznik": None}}),
            printer_actions.CONFIG_REVERT: ({"entry_id": "20261021T050000-abcdef"}, {"entry_id": "20261021T050000-abcdef"}),
        }
        for akcja, (cel, oczekiwany) in przypadki.items():
            with self.subTest(akcja=akcja):
                self.assertEqual(printer_actions.waliduj_cel(akcja, cel), oczekiwany)

    def test_niepoprawne_cele(self) -> None:
        przypadki = [
            (printer_actions.BACKUP_CREATE, {"x": 1}),
            (printer_actions.PASSWORD_CHANGE, {"password": "jawne"}),
            (printer_actions.BACKUP_RESTORE, {"id": "../etc"}),
            (printer_actions.BACKUP_IMPORT, {"name": "../admin.password"}),
            (printer_actions.BACKUP_IMPORT, {"name": "/etc/danaco/secrets/hp-printer/x.backup.zip"}),
            (printer_actions.PRINT, {"file_id": "/a.pdf", "preset": "a4-duplex", "copies": 0}),
            (printer_actions.PRINT, {"file_id": "/a.pdf", "preset": "A4 DUPLEX"}),
            (printer_actions.PRINT, {"file_id": "", "preset": "a4-duplex"}),
            (printer_actions.CONFIG_APPLY, {"path": "bez-ukosnika", "changes": {"a": "b"}}),
            (printer_actions.CONFIG_APPLY, {"path": "/hp/x", "changes": {}}),
            (printer_actions.CONFIG_APPLY, {"path": "/hp/x", "changes": {"a b": "c"}}),
            (printer_actions.CONFIG_APPLY, {"path": "/hp/x", "changes": {"a": 5}}),
            (printer_actions.CONFIG_REVERT, {"entry_id": "1"}),
        ]
        for akcja, cel in przypadki:
            with self.subTest(akcja=akcja, cel=cel), self.assertRaises(BladAkcji) as blad:
                printer_actions.waliduj_cel(akcja, cel)
            self.assertEqual(blad.exception.kod, "zle-zadanie")

    def test_akcje_sa_na_zamknietej_liscie(self) -> None:
        self.assertLessEqual(set(printer_actions.AKCJE), set(actions.AKCJE))
        self.assertIn(printer_actions.PRINT, actions.WALIDATORY_CELU)


class TestAkcji(PodstawaDrukarki):
    def test_modul_wylaczony(self) -> None:
        printer_settings.configure(None)
        for funkcja in (printer_actions.przygotuj, printer_actions.wykonaj):
            with self.subTest(funkcja=funkcja.__name__), self.assertRaises(BladAkcji) as blad:
                funkcja(Kontekst(), Ustawienia(), printer_actions.BACKUP_CREATE, {})
            self.assertEqual(blad.exception.kod, "cel-niedozwolony")

    def test_kopia_w_tle_ze_stanem_i_audytem(self) -> None:
        opis = printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.BACKUP_CREATE, {})
        self.assertEqual(opis.ryzyko, "niskie")
        start = threading.Event()

        def kopia(actor: str) -> dict[str, Any]:
            self.assertEqual(actor, "danaco-official@10.77.0.2")
            start.wait(LIMIT_AWARYJNY_S)
            return {"id": "20261021-060000"}

        with mock.patch.object(printer_backup, "create_backup", kopia):
            wynik = printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.BACKUP_CREATE, {})
            zadanie = wynik["szczegoly"]["task"]
            self.assertEqual((zadanie["state"], zadanie["kind"]), ("running", printer_actions.BACKUP_CREATE))
            with self.assertRaises(BladAkcji) as zajete:
                printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.BACKUP_RESTORE, {"id": "20261021-060000"})
            self.assertEqual(zajete.exception.kod, "cel-niedozwolony")
            start.set()
            czekaj_az(lambda: printer_tasks.get(self.settings, zadanie["id"])["state"] != "running", krok_s=0.01)
        stan = printer_tasks.get(self.settings, zadanie["id"])
        self.assertEqual((stan["state"], stan["result"]), ("succeeded", {"id": "20261021-060000"}))
        czekaj_az(lambda: any("zdarzenie=zadanie-w-tle" in t for _, t in self.wpisy), krok_s=0.01)
        self.assertTrue(any(f"akcja={printer_actions.BACKUP_CREATE}" in t and "wynik=ok" in t for _, t in self.wpisy))
        zapisane = json.loads(printer_settings.printer_data_path(self.settings, printer_tasks.TASKS_FILE).read_text(encoding="utf-8"))
        self.assertEqual(zapisane["tasks"][0]["state"], "succeeded")

    def test_przywracanie_w_tle_z_bledem_drukarki(self) -> None:
        with mock.patch.object(printer_backup, "list_backups", return_value=[{"id": "20261021-060000", "name": "k.zip", "sha256": "ab" * 32}]), \
             mock.patch.object(printer_backup, "restore_backup", side_effect=PrinterUnavailable("Drukarka nie wróciła.")), \
             mock.patch.object(printer_tasks, "_spawn", inline_spawn):
            opis = printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.BACKUP_RESTORE, {"id": "20261021-060000"})
            self.assertEqual(opis.ryzyko, "wysokie")
            wynik = printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.BACKUP_RESTORE, {"id": "20261021-060000"})
        stan = printer_tasks.get(self.settings, wynik["szczegoly"]["id"])
        self.assertEqual((stan["state"], stan["error"]["code"]), ("failed", "printer_unavailable"))
        self.assertTrue(any("wynik=blad:printer_unavailable" in t and "zdarzenie=zadanie-w-tle" in t for _, t in self.wpisy))

    def test_brak_kopii_w_rejestrze(self) -> None:
        with self.assertRaises(BladAkcji) as blad:
            printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.BACKUP_RESTORE, {"id": "20261021-060000"})
        self.assertEqual(blad.exception.kod, "cel-zmienil-sie")

    def test_zadanie_przerwane_restartem(self) -> None:
        with mock.patch.object(printer_tasks, "_spawn", lambda target, name: None):
            zadanie = printer_tasks.start(self.settings, "printer.backup.create", "backup", "x", {}, lambda: {})
        printer_tasks.forget_cache()
        stan = printer_tasks.get(self.settings, zadanie["id"])
        self.assertEqual((stan["state"], stan["error"]["code"]), ("interrupted", "interrupted"))
        self.assertIsNone(printer_tasks.running(self.settings, "backup"))

    def test_druk_tylko_z_katalogu_plikow_drukarki(self) -> None:
        katalog = printer_actions.upload_dir(self.settings)
        self.assertEqual(katalog, self.settings.data_dir / "printer" / "uploads")
        plik = katalog / "dokument.pdf"
        plik.write_bytes(b"%PDF-1.7\n")
        for zly in ("/etc/passwd", str(katalog / ".." / "printer.json"), "dokument.pdf", str(self.katalog / "dokument.pdf")):
            with self.subTest(zly=zly), self.assertRaises(BladAkcji) as blad:
                printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.PRINT, {"file_id": zly, "preset": "a4-duplex", "copies": 1})
            self.assertEqual(blad.exception.kod, "printer_form")
        wywolania = []

        def druk(path: str, preset: str, copies: int, actor: str) -> dict[str, Any]:
            wywolania.append((path, preset, copies, actor))
            return {"job_id": 42, "state": "pending", "preset": preset, "copies": copies, "file_name": "dokument.pdf"}

        cel = {"file_id": str(plik), "preset": "a4-duplex", "copies": 2}
        self.assertIn("dokument.pdf", printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.PRINT, cel).opis)
        with mock.patch.object(printer_print, "submit_print", druk):
            wynik = printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.PRINT, cel)
        self.assertEqual((wynik["job_id"], wynik["szczegoly"]["job_id"]), (42, 42))
        self.assertEqual(wywolania, [(str(plik), "a4-duplex", 2, "danaco-official@10.77.0.2")])

    def test_konfiguracja_i_haslo_z_mapowaniem_bledow(self) -> None:
        with mock.patch.object(printer_config, "apply_changes", return_value={"ok": True, "verified": {"A": "1"}, "mismatches": {}, "entry_id": "e"}) as zapis:
            wynik = printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.CONFIG_APPLY, {"path": "/hp/device/Copy/Index", "changes": {"A": "1"}})
        self.assertEqual(wynik["szczegoly"]["verified"], {"A": "1"})
        zapis.assert_called_once_with("/hp/device/Copy/Index", {"A": "1"}, "danaco-official@10.77.0.2")
        with mock.patch.object(printer_config, "change_password", side_effect=PrinterAuthError("Logowanie nowym hasłem nieudane.")), \
             self.assertRaises(BladAkcji) as blad:
            printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.PASSWORD_CHANGE, {})
        self.assertEqual((blad.exception.kod, blad.exception.dodatkowe), ("printer_auth", {"error": "printer_auth"}))
        with mock.patch.object(printer_config, "change_password", return_value={"ok": True, "changed_at": "2026-10-21T06:00:00Z"}):
            wynik = printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.PASSWORD_CHANGE, {})
        self.assertNotIn("password", json.dumps(wynik).replace("Hasło", ""))
        with mock.patch.object(printer_config, "history", return_value=[]), self.assertRaises(BladAkcji) as blad:
            printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.CONFIG_REVERT, {"entry_id": "20261021T050000-abcdef"})
        self.assertEqual(blad.exception.kod, "cel-zmienil-sie")


class TestImportuKopii(PodstawaDrukarki):
    def setUp(self) -> None:
        super().setUp()
        self.zrodlo = self.sekrety / printer_actions.IMPORT_DEFAULT_NAME
        self.tresc = zip_bytes()
        self.zrodlo.write_bytes(self.tresc)
        self.zrodlo.chmod(0o600)
        os.utime(self.zrodlo, (1792560000, 1792560000))

    def test_import_bez_zmiany_zrodla(self) -> None:
        przed = self.zrodlo.stat()
        cel = printer_actions.waliduj_cel(printer_actions.BACKUP_IMPORT, {})
        opis = printer_actions.przygotuj(Kontekst(), Ustawienia(), printer_actions.BACKUP_IMPORT, cel)
        self.assertIn(str(self.zrodlo), dict(opis.szczegoly)["Źródło"])
        wynik = printer_actions.wykonaj(Kontekst(), Ustawienia(), printer_actions.BACKUP_IMPORT, cel)
        wpis = wynik["szczegoly"]
        po = self.zrodlo.stat()
        self.assertEqual((po.st_mtime_ns, po.st_mode, po.st_size, po.st_ino), (przed.st_mtime_ns, przed.st_mode, przed.st_size, przed.st_ino))
        self.assertEqual(self.zrodlo.read_bytes(), self.tresc)
        self.assertEqual((wpis["id"], wpis["source"], wpis["size"]), ("20261021-052000", "imported", len(self.tresc)))
        cel = self.settings.backup_dir / "config-backup-20261021-052000.backup.zip"
        self.assertEqual((cel.read_bytes(), cel.stat().st_mode & 0o777), (self.tresc, 0o600))
        self.assertEqual([b["id"] for b in printer_backup.list_backups()], ["20261021-052000"])
        self.assertEqual(sorted(p.name for p in self.settings.backup_dir.iterdir()), [cel.name])
        with self.assertRaises(BackupBusy):
            printer_backup.import_backup(printer_actions.IMPORT_DEFAULT_NAME, "x")

    def test_odrzucenia(self) -> None:
        (self.sekrety / "zly.backup.zip").write_bytes(b"to nie zip")
        with self.assertRaises(BackupIntegrityError):
            printer_backup.import_backup("zly.backup.zip", "x")
        (self.sekrety / "dowiazanie.backup.zip").symlink_to(self.zrodlo)
        with self.assertRaises(BackupNotFound):
            printer_backup.import_backup("dowiazanie.backup.zip", "x")
        with self.assertRaises(BackupNotFound):
            printer_backup.import_backup("brak.backup.zip", "x")
        self.assertEqual(printer_backup.list_backups(), [])
        self.assertEqual([p.name for p in self.settings.backup_dir.iterdir()], [])


class TestTrasIntegracji(PodstawaTrasDrukarki):
    def setUp(self) -> None:
        super().setUp()
        printer_settings.configure(self.ustawienia_drukarki)
        printer_tasks.forget_cache()
        self.addCleanup(printer_tasks.forget_cache)

    def test_presety_z_katalogiem_plikow_i_walidacja_spoza_katalogu(self) -> None:
        status, _, dane = self.json("GET", "/api/printer/presets", naglowki=self.naglowki)
        self.assertEqual((status, dane["upload_dir"]), (200, str(self.ustawienia_drukarki.data_dir / "printer" / "uploads")))
        self.assertTrue(Path(dane["upload_dir"]).is_dir())
        status, _, dane = self.json("POST", "/api/printer/print/validate", {"file_id": "/etc/passwd", "preset": "a4-duplex", "copies": 1}, self.naglowki)
        self.assertEqual((status, dane["error"]), (400, "printer_form"))

    def test_stan_zadan_kopii(self) -> None:
        status, _, dane = self.json("GET", "/api/printer/backups/status", naglowki=self.naglowki)
        self.assertEqual((status, dane["running"], dane["tasks"]), (200, None, []))
        with mock.patch.object(printer_tasks, "_spawn", inline_spawn):
            zadanie = printer_tasks.start(self.ustawienia_drukarki, printer_actions.BACKUP_CREATE, "backup", "x", {}, lambda: {"id": "1"})
        status, _, dane = self.json("GET", f"/api/printer/backups/status?id={zadanie['id']}", naglowki=self.naglowki)
        self.assertEqual((status, dane["task"]["state"]), (200, "succeeded"))
        status, _, dane = self.json("GET", "/api/printer/backups/status?id=nie-ma", naglowki=self.naglowki)
        self.assertEqual((status, dane["error"]), (400, "printer_form"))

    def test_widoki_konfiguracji_i_historii(self) -> None:
        historia = [{"id": "b", "ts": "2026-10-21T06:00:00Z", "path": "/p", "kind": "revert", "revert_of": "a", "changes": {"X": {"before": "2", "after": "1"}}},
                    {"id": "a", "ts": "2026-10-21T05:00:00Z", "path": "/p", "kind": "apply", "changes": {"X": {"before": "1", "after": "2"}}}]
        with mock.patch.object(printer_config, "history", return_value=historia):
            status, _, dane = self.json("GET", "/api/printer/config/history", naglowki=self.naglowki)
        self.assertEqual(status, 200)
        self.assertEqual([(e["id"], e["at"], e["reverted"], e["before"], e["after"]) for e in dane["entries"]],
                         [("b", "2026-10-21T06:00:00Z", False, {"X": "2"}, {"X": "1"}), ("a", "2026-10-21T05:00:00Z", True, {"X": "1"}, {"X": "2"})])
        status, _, dane = self.json("GET", "/api/printer/config/groups", naglowki=self.naglowki)
        strony = [s for g in dane["groups"] for s in g["pages"]]
        self.assertTrue(all(s["locked"] is (not s["editable"]) for s in strony))
        self.assertTrue(all(s["locked"] for s in dane["groups"][-1]["pages"]))

    def test_akcja_importu_przez_okno_potwierdzenia(self) -> None:
        sekrety = self.katalog / "hp-printer"
        sekrety.mkdir()
        self.ustawienia_drukarki = printer_settings_for(self.katalog, backup_dir=sekrety / "backups")
        printer_settings.configure(self.ustawienia_drukarki)
        (sekrety / printer_actions.IMPORT_DEFAULT_NAME).write_bytes(zip_bytes())
        zadanie = {"serwer": self.u.serwer, "akcja": printer_actions.BACKUP_IMPORT, "cel": {}}
        status, _, opis = self.json("POST", "/api/akcje/przygotuj", zadanie, self.naglowki)
        self.assertEqual((status, opis["ryzyko"]), (200, "niskie"), opis)
        status, _, wynik = self.json("POST", "/api/akcje/wykonaj", {"token": opis["token"]}, self.naglowki)
        self.assertEqual((status, wynik["ok"]), (200, True), wynik)
        status, _, dane = self.json("GET", "/api/printer/backups", naglowki=self.naglowki)
        self.assertEqual([b["source"] for b in dane["backups"]], ["imported"])
        self.assertTrue(any(f"akcja={printer_actions.BACKUP_IMPORT}" in t and "wynik=ok" in t for _, t in self.wpisy))
        status, _, odmowa = self.json("POST", "/api/akcje/przygotuj", {**zadanie, "akcja": printer_actions.PASSWORD_CHANGE, "cel": {"haslo": "x"}}, self.naglowki)
        self.assertEqual((status, odmowa["kod"]), (400, "zle-zadanie"))


if __name__ == "__main__":
    unittest.main()
