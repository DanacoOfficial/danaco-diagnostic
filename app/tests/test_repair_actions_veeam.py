# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Testy napraw Veeam: uruchomienie zadania (`veeam-job-start`) i katalog pamięci różnicowej (`veeam-difference-storage-create` oraz jego cofnięcie)."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from danaco_diagnostic import repair_actions_veeam as veeam
from danaco_diagnostic.repair_actions_common import Przebieg, RunStore
from danaco_diagnostic.authentication import BladAkcji

from .repair_actions_helpers import RepairCase, table

JOB = "vspc-tenant-cc1-878952-danaco-nexus-14d_retention"
STORAGE = "/danaco-nexus/cache/system/backup-snapshots"
SESSION_HEADER = ["Job name", "Type", "ID", "State", "Created at", "Started at", "Finished at"]


def session_row(identifier: str, state: str, day: str = "2026-10-20", end: str = "22:14", job: str = JOB, kind: str = "Backup") -> list[str]:
    return [job, kind, "{" + identifier + "}", state, f"{day} 22:00", f"{day} 22:00", f"{day} {end}" if state != "Running" else ""]


class VeeamCase(RepairCase):
    def setUp(self) -> None:
        super().setUp()
        self.job_list_code = 0
        self.sessions = [session_row("00000000-0000-0000-0000-000000000001", "Success")]
        self.logs: dict[str, str] = {}
        self.start_code = 0
        self.start_creates: list[str] | None = session_row("00000000-0000-0000-0000-0000000000aa", "Running", day="2026-10-21", end="")
        self.write(self.korzen, "etc/veeam/veeam.ini", "# komentarz\n[backup]\nlocation = /nigdzie\n[snapshot]\n# location = /zakomentowane\nlocation = " + STORAGE + "\n")
        (self.korzen / "danaco-nexus/cache/system").mkdir(parents=True)

    def simulate(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[0] == "veeamconfig":
            return self.veeam(argv[1:])
        if argv[0] == "install":
            path = self.korzen / argv[-1].lstrip("/")
            path.mkdir(mode=0o700)
            return 0, ""
        if argv[0] == "rmdir":
            os.rmdir(self.korzen / argv[-1].lstrip("/"))
            return 0, ""
        return None

    def veeam(self, argv: list[str]) -> tuple[int, str]:
        if argv == ["job", "list"]:
            return (self.job_list_code, table(["Name", "ID", "Type", "Repository"], [[JOB, "{28237bd7}", "All System", "[repo]"]]) if self.job_list_code == 0 else "Failed to connect\n")
        if argv == ["session", "list"]:
            return 0, table(SESSION_HEADER, self.sessions)
        if argv[:3] == ["session", "log", "--id"]:
            return 0, self.logs.get(argv[3].strip("{}"), "")
        if argv[:2] == ["job", "start"]:
            if self.start_code == 0 and self.start_creates is not None:
                self.sessions.insert(0, self.start_creates)
            return self.start_code, "" if self.start_code == 0 else "Job start failed\n"
        return 1, "nieznane polecenie"


class TestStartValidation(VeeamCase):
    def test_good_target(self) -> None:
        self.assertEqual(veeam.validate_target(veeam.START, {"zadanie": JOB}), {"zadanie": JOB})

    def test_bad_targets(self) -> None:
        for target in ({}, None, {"zadanie": ""}, {"zadanie": "-x"}, {"zadanie": "a;b"}, {"zadanie": "a" * 130}, {"zadanie": JOB, "x": 1}, {"zadanie": 5}, "x"):
            with self.subTest(target=target):
                self.assertEqual(self.kod_bledu(veeam.validate_target, veeam.START, target), "zle-zadanie")

    def test_storage_target(self) -> None:
        self.assertEqual(veeam.validate_target(veeam.CREATE_STORAGE, {"katalog": STORAGE}), {"katalog": STORAGE})
        for bad in ("relative", "/a/../b", "/a b", "/", "/a//b", "/etc/\n", 5):
            with self.subTest(katalog=bad):
                self.assertEqual(self.kod_bledu(veeam.validate_target, veeam.CREATE_STORAGE, {"katalog": bad}), "zle-zadanie")

    def test_undo_target(self) -> None:
        self.assertEqual(self.kod_bledu(veeam.validate_target, veeam.REMOVE_STORAGE, {"przebieg": "x"}), "zle-zadanie")


class TestStart(VeeamCase):
    def test_prepare_describes_exact_command_and_changes_nothing(self) -> None:
        description = self.prepare_only(veeam.START, {"zadanie": JOB})
        self.assertEqual((description["ryzyko"], description["odwracalne"]), ("srednie", "nie"))
        self.assertIn(f"veeamconfig job start --name {JOB}", [d["wartosc"] for d in description["szczegoly"]])
        self.assertIn("2 godzin", description["skutek"])
        self.assertTrue(description["cofniecie"])

    def test_refuses_when_backup_is_running(self) -> None:
        self.sessions.insert(0, session_row("00000000-0000-0000-0000-0000000000bb", "Running", day="2026-10-21", end=""))
        self.assertEqual(self.kod_bledu(self.przygotuj, veeam.START, {"zadanie": JOB}), "cel-niedozwolony")
        self.assertEqual(self.changes, [])

    def test_mount_session_does_not_block(self) -> None:
        self.sessions.insert(0, session_row("00000000-0000-0000-0000-0000000000cc", "Running", end="", kind="Mount", job="Mount"))
        self.prepare_only(veeam.START, {"zadanie": JOB})

    def test_refuses_snapshot_overflow(self) -> None:
        self.sessions.insert(0, session_row("00000000-0000-0000-0000-0000000000dd", "Failed", day="2026-10-21", end="22:21"))
        self.logs["00000000-0000-0000-0000-0000000000dd"] = "2026-10-21 22:21:16 UTC [error] Failed to perform backup\n2026-10-21 22:21:16 UTC [error] Snapshot overflow\n"
        error = self.kod_bledu(self.przygotuj, veeam.START, {"zadanie": JOB})
        self.assertEqual(error, "cel-niedozwolony")

    def test_refuses_missing_difference_storage_directory(self) -> None:
        self.sessions.insert(0, session_row("00000000-0000-0000-0000-0000000000ee", "Failed", day="2026-10-21", end="22:02"))
        self.logs["00000000-0000-0000-0000-0000000000ee"] = f"[error] The difference storage path [{STORAGE}] not found.\n"
        with self.assertRaises(BladAkcji) as context:
            self.przygotuj(veeam.START, {"zadanie": JOB})
        self.assertEqual(context.exception.kod, "cel-niedozwolony")
        self.assertIn("veeam-difference-storage-create", context.exception.komunikat)
        (self.korzen / STORAGE.lstrip("/")).mkdir(parents=True)
        self.prepare_only(veeam.START, {"zadanie": JOB})

    def test_transient_gateway_error_does_not_block(self) -> None:
        self.sessions.insert(0, session_row("00000000-0000-0000-0000-0000000000ff", "Failed", day="2026-10-21", end="22:00"))
        self.logs["00000000-0000-0000-0000-0000000000ff"] = "[error] Failed to perform backup\n[error] Gateway is not available\n"
        description = self.prepare_only(veeam.START, {"zadanie": JOB})
        self.assertIn("Gateway is not available", " ".join(d["wartosc"] for d in description["szczegoly"]))

    def test_refuses_when_agent_does_not_respond(self) -> None:
        self.job_list_code = 255
        self.assertEqual(self.kod_bledu(self.przygotuj, veeam.START, {"zadanie": JOB}), "cel-niedozwolony")

    def test_refuses_unknown_job(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, veeam.START, {"zadanie": "inne-zadanie"}), "cel-zmienil-sie")

    def test_execute_starts_job_and_returns_session_id(self) -> None:
        result = self.execute(veeam.START, {"zadanie": JOB})
        self.assertEqual(result["skutek"], "ok")
        self.assertEqual(result["szczegoly"]["sesja"], "00000000-0000-0000-0000-0000000000aa")
        self.assertEqual(self.changes, [["veeamconfig", "job", "start", "--name", JOB]])
        self.assertTrue(any("nowa sesja kopii" in line for line in result["wiersze"]))
        stored = RunStore(self.u).get(result["szczegoly"]["przebieg"])
        self.assertEqual(stored["dane"]["sesja"], "00000000-0000-0000-0000-0000000000aa")

    def test_execute_rechecks_conditions(self) -> None:
        token = self.przygotuj(veeam.START, {"zadanie": JOB})["token"]
        self.sessions.insert(0, session_row("00000000-0000-0000-0000-0000000000bb", "Running", day="2026-10-21", end=""))
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.assertEqual(self.changes, [])

    def test_execute_reports_partial_when_session_is_not_visible(self) -> None:
        self.start_creates = None
        with mock.patch.object(veeam, "sleep"):
            result = self.execute(veeam.START, {"zadanie": JOB})
        self.assertEqual(result["skutek"], "czesciowo")

    def test_execute_reports_none_when_session_fails_immediately(self) -> None:
        self.start_creates = session_row("00000000-0000-0000-0000-0000000000ab", "Failed", day="2026-10-21", end="22:00")
        self.logs["00000000-0000-0000-0000-0000000000ab"] = "[error] Failed to perform backup\n[error] Gateway is not available\n"
        result = self.execute(veeam.START, {"zadanie": JOB})
        self.assertEqual(result["skutek"], "brak")
        self.assertIn("Gateway is not available", result["komunikat"])

    def test_execute_command_failure_is_an_error(self) -> None:
        self.start_code = 1
        self.assertEqual(self.kod_bledu(self.execute, veeam.START, {"zadanie": JOB}), "blad-wykonania")

    def test_history_entry_is_written_with_effect(self) -> None:
        self.execute(veeam.START, {"zadanie": JOB})
        self.assertTrue(any("akcja=veeam-job-start" in text and "zdarzenie=wykonanie" in text and "wynik=ok" in text for _, text in self.wpisy))


class TestStartVerification(VeeamCase):
    def run_info(self, session: str = "00000000-0000-0000-0000-0000000000aa") -> Przebieg:
        return Przebieg(veeam.START, "danaco-nexus", {"zadanie": JOB}, 1_790_000_000.0, baza={"sesja": session})

    def test_running_session_is_pending(self) -> None:
        self.sessions.insert(0, session_row("00000000-0000-0000-0000-0000000000aa", "Running", day="2026-10-21", end=""))
        result = veeam.verify_start(self.context(), self.run_info())
        self.assertEqual((result.passed, result.trwa), (False, True))

    def test_success_passes(self) -> None:
        self.sessions.insert(0, session_row("00000000-0000-0000-0000-0000000000aa", "Success", day="2026-10-21", end="23:30"))
        result = veeam.verify_start(self.context(), self.run_info())
        self.assertEqual((result.passed, result.trwa), (True, False))

    def test_failed_session_fails_with_reason(self) -> None:
        self.sessions.insert(0, session_row("00000000-0000-0000-0000-0000000000aa", "Failed", day="2026-10-21", end="22:30"))
        self.logs["00000000-0000-0000-0000-0000000000aa"] = "[error] Failed to perform backup\n[error] Snapshot overflow\n"
        result = veeam.verify_start(self.context(), self.run_info())
        self.assertEqual((result.passed, result.trwa), (False, False))
        self.assertIn("Snapshot overflow", result.checks[-1].zaobserwowane)

    def test_missing_session_fails(self) -> None:
        result = veeam.verify_start(self.context(), self.run_info("00000000-0000-0000-0000-00000000dead"))
        self.assertFalse(result.passed)

    def test_agent_failure_fails_check(self) -> None:
        self.job_list_code = 0
        with mock.patch.object(veeam, "_sessions", side_effect=BladAkcji("cel-niedozwolony", "Agent kopii Veeam nie podał listy sesji.")):
            result = veeam.verify_start(self.context(), self.run_info())
        self.assertFalse(result.passed)

    def test_baseline_returns_latest_session(self) -> None:
        self.sessions.insert(0, session_row("00000000-0000-0000-0000-0000000000aa", "Running", day="2026-10-21", end=""))
        self.assertEqual(veeam.baseline_start(self.context(), {"zadanie": JOB}), {"sesja": "00000000-0000-0000-0000-0000000000aa"})


class TestDifferenceStorage(VeeamCase):
    def test_prepare_only_describes_and_does_not_create(self) -> None:
        description = self.prepare_only(veeam.CREATE_STORAGE, {"katalog": STORAGE})
        self.assertEqual((description["ryzyko"], description["odwracalne"]), ("niskie", "tak"))
        self.assertIn(f"install -d -m 0700 -o root -g root {STORAGE}", [d["wartosc"] for d in description["szczegoly"]])
        self.assertFalse((self.korzen / STORAGE.lstrip("/")).exists())

    def test_refuses_path_other_than_configured_location(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, veeam.CREATE_STORAGE, {"katalog": "/etc/cos"}), "cel-niedozwolony")

    def test_refuses_without_ini(self) -> None:
        os.unlink(self.korzen / veeam.INI_PATH)
        self.assertEqual(self.kod_bledu(self.przygotuj, veeam.CREATE_STORAGE, {"katalog": STORAGE}), "cel-niedozwolony")

    def test_refuses_when_directory_exists(self) -> None:
        (self.korzen / STORAGE.lstrip("/")).mkdir(parents=True)
        self.assertEqual(self.kod_bledu(self.przygotuj, veeam.CREATE_STORAGE, {"katalog": STORAGE}), "cel-zmienil-sie")

    def test_refuses_when_parent_is_missing(self) -> None:
        self.write(self.korzen, veeam.INI_PATH, "[snapshot]\nlocation = /danaco-nexus/brak/rodzica/migawki\n")
        self.assertEqual(self.kod_bledu(self.przygotuj, veeam.CREATE_STORAGE, {"katalog": "/danaco-nexus/brak/rodzica/migawki"}), "cel-niedozwolony")

    def test_execute_creates_directory_and_verifies(self) -> None:
        result = self.execute(veeam.CREATE_STORAGE, {"katalog": STORAGE})
        self.assertEqual(result["skutek"], "ok")
        self.assertEqual(self.changes, [["install", "-d", "-m", "0700", "-o", "root", "-g", "root", "--", STORAGE]])
        verdict = veeam.verify_create_storage(self.context(), Przebieg(veeam.CREATE_STORAGE, "danaco-nexus", {"katalog": STORAGE}, 0.0))
        self.assertTrue(verdict.passed)

    def test_verify_fails_for_wrong_mode(self) -> None:
        path = self.korzen / STORAGE.lstrip("/")
        path.mkdir(parents=True)
        path.chmod(0o755)
        verdict = veeam.verify_create_storage(self.context(), Przebieg(veeam.CREATE_STORAGE, "danaco-nexus", {"katalog": STORAGE}, 0.0))
        self.assertFalse(verdict.passed)
        self.assertEqual([c.nazwa for c in verdict.checks if not c.ok], ["prawa katalogu"])

    def test_verify_fails_when_directory_is_missing(self) -> None:
        verdict = veeam.verify_create_storage(self.context(), Przebieg(veeam.CREATE_STORAGE, "danaco-nexus", {"katalog": STORAGE}, 0.0))
        self.assertFalse(verdict.passed)

    def test_undo_removes_empty_directory(self) -> None:
        run_id = self.execute(veeam.CREATE_STORAGE, {"katalog": STORAGE})["szczegoly"]["przebieg"]
        description = self.prepare_only(veeam.REMOVE_STORAGE, {"przebieg": run_id})
        self.assertIn(f"rmdir -- {STORAGE}", [d["wartosc"] for d in description["szczegoly"]])
        result = self.execute(veeam.REMOVE_STORAGE, {"przebieg": run_id})
        self.assertEqual(result["skutek"], "ok")
        self.assertFalse((self.korzen / STORAGE.lstrip("/")).exists())
        self.assertEqual(self.kod_bledu(self.przygotuj, veeam.REMOVE_STORAGE, {"przebieg": run_id}), "cel-niedozwolony")

    def test_undo_refuses_non_empty_directory(self) -> None:
        run_id = self.execute(veeam.CREATE_STORAGE, {"katalog": STORAGE})["szczegoly"]["przebieg"]
        self.write(self.korzen, STORAGE + "/porcja", "x")
        self.assertEqual(self.kod_bledu(self.przygotuj, veeam.REMOVE_STORAGE, {"przebieg": run_id}), "cel-niedozwolony")
        self.assertEqual(len([c for c in self.changes if c[0] == "rmdir"]), 0)

    def test_undo_unknown_run(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, veeam.REMOVE_STORAGE, {"przebieg": "rar-20261021000000-abcdef"}), "cel-zmienil-sie")


if __name__ == "__main__":
    unittest.main()
