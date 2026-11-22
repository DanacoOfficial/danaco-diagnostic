# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Testy rejestru nowych napraw: katalog akcji, kontrakt weryfikatorów (rozdz. 5.3 audytu napraw), okna, cofnięcia, hasło, blokada jednoczesności i brak uruchamiania samoczynnego."""
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Testy rejestru nowych napraw: katalog akcji, kontrakt weryfikatorów, okna, cofnięcia, hasło, blokada jednoczesności i brak uruchamiania samoczynnego."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import actions, management_actions, management_reads, repair_actions
from danaco_diagnostic import repair_actions_common as common
from danaco_diagnostic.authentication import BladAkcji

from .repair_actions_helpers import RepairCase

PACKAGE = Path(repair_actions.__file__).resolve().parent
MODULE_FILES = sorted(PACKAGE.glob("repair_actions*.py"))
QUEUE_MODULES = {"repair_queue", "repair_queue_actions", "repair_preparers", "repair_verification", "repair_notifications"}
EXPECTED = {
    "veeam-job-start", "veeam-difference-storage-create", "veeam-difference-storage-remove", "zombie-reap", "io-throttle", "io-throttle-restore",
    "disk-cleanup-run", "disk-cleanup-restore", "trash-empty", "config-deploy-area", "config-deploy-restore",
}


class TestCatalog(unittest.TestCase):
    def test_actions_are_the_expected_closed_list(self) -> None:
        self.assertEqual(set(repair_actions.AKCJE), EXPECTED)
        self.assertEqual(len(repair_actions.AKCJE), len(set(repair_actions.AKCJE)))

    def test_every_action_is_in_the_global_catalog_with_validator(self) -> None:
        for action in repair_actions.AKCJE:
            with self.subTest(action=action):
                self.assertIn(action, actions.AKCJE)
                self.assertIs(management_actions.MODULY[action], repair_actions)
                self.assertIn(action, actions.WALIDATORY_CELU)
                self.assertNotIn(action, actions.AKCJE_ODCZYTU)

    def test_reads_are_in_the_management_reads_and_not_actions(self) -> None:
        for name in ("memory-consumer-select", "io-throttle-select", "config-deploy-areas"):
            self.assertIn(name, management_reads.ODCZYTY)
            self.assertNotIn(name, actions.AKCJE)

    def test_every_action_has_prepare_execute_verify_and_window(self) -> None:
        for action in repair_actions.AKCJE:
            module = repair_actions.OWNER[action]
            with self.subTest(action=action):
                self.assertIn(action, module.PREPARE)
                self.assertIn(action, module.EXECUTE)
                self.assertIn(action, repair_actions.WERYFIKATORY)
                settle, deadline = repair_actions.OKNA[action]
                self.assertGreaterEqual(deadline, settle)

    def test_undo_actions_exist_and_irreversible_ones_are_documented(self) -> None:
        for action, undo in repair_actions.UNDO_OF.items():
            self.assertIn(action, repair_actions.AKCJE)
            self.assertIn(undo, repair_actions.AKCJE)
        without_undo = set(repair_actions.AKCJE) - set(repair_actions.UNDO_OF) - set(repair_actions.UNDO_OF.values())
        self.assertEqual(without_undo, {"veeam-job-start", "zombie-reap", "trash-empty"})

    def test_password_only_for_configuration_deploy(self) -> None:
        settings = None
        flagged = {a for a in repair_actions.AKCJE if repair_actions.wymaga_hasla(settings, a, {})}
        self.assertEqual(flagged, {"config-deploy-area", "config-deploy-restore"})
        self.assertTrue(management_actions.wymaga_hasla(settings or _FakeSettings(), "config-deploy-area", {}))

    def test_deferred_windows_match_the_audit(self) -> None:
        self.assertEqual(repair_actions.OKNA["veeam-job-start"], (0.0, 7200.0))
        self.assertEqual(repair_actions.OKNA["io-throttle"], (60.0, 180.0))
        self.assertEqual(repair_actions.OKNA["zombie-reap"], (0.0, 10.0))


class _FakeSettings:
    serwer = "danaco-nexus"


class TestQueueCompatibility(unittest.TestCase):
    def test_register_verifiers_fills_the_queue_registries(self) -> None:
        verifiers: dict[str, Any] = {}
        windows: dict[str, Any] = {}
        baselines: dict[str, Any] = {}
        repair_actions.register_verifiers(verifiers, windows, lambda settle, deadline: (settle, deadline), baselines)
        self.assertEqual(set(verifiers), EXPECTED)
        self.assertEqual(windows["io-throttle"], (60.0, 180.0))
        self.assertIn("veeam-job-start", baselines)
        self.assertNotIn("zombie-reap-x", verifiers)

    def test_register_without_windows_only_adds_verifiers(self) -> None:
        verifiers: dict[str, Any] = {}
        repair_actions.register_verifiers(verifiers)
        self.assertEqual(set(verifiers), EXPECTED)

    def test_contract_types_have_the_queue_shape(self) -> None:
        check = common.Kontrola("nazwa", "oczekiwane", "zaobserwowane", True)
        result = common.verification([check])
        self.assertEqual(result.jako_slownik(), {"passed": True, "trwa": False, "checks": [{"nazwa": "nazwa", "oczekiwane": "oczekiwane", "zaobserwowane": "zaobserwowane", "ok": True}]})
        pending = common.verification([check], running=True)
        self.assertEqual((pending.passed, pending.trwa), (False, True))
        self.assertFalse(common.verification([]).passed)
        run = common.Przebieg("io-throttle", "danaco-nexus", {}, 1.0)
        self.assertEqual((run.kolejka, run.baza, run.wynik), (None, {}, {}))

    def test_effect_from_checks(self) -> None:
        ok, bad = common.Kontrola("a", "", "", True), common.Kontrola("b", "", "", False)
        self.assertEqual([common.effect_from_checks(c) for c in ([ok], [ok, bad], [bad], [])], ["ok", "czesciowo", "brak", "brak"])


class TestNothingRunsOnItsOwn(unittest.TestCase):
    def imports_and_calls(self, path: Path) -> tuple[set[str], set[str]]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported: set[str] = set()
        calls: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imported.update([(node.module or "")] + [alias.name for alias in node.names])
            elif isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.Call):
                function = node.func
                calls.add(function.attr if isinstance(function, ast.Attribute) else getattr(function, "id", ""))
        return imported, calls

    def test_modules_do_not_import_queue_files_or_start_threads_or_timers(self) -> None:
        self.assertGreaterEqual(len(MODULE_FILES), 7)
        for path in MODULE_FILES:
            imported, calls = self.imports_and_calls(path)
            with self.subTest(module=path.name):
                self.assertFalse(imported & QUEUE_MODULES)
                self.assertFalse(calls & {"Thread", "Timer", "start_new_thread"})

    def test_new_module_names_are_english(self) -> None:
        for path in MODULE_FILES:
            self.assertTrue(path.name.startswith("repair_actions"), path.name)

    def test_no_forbidden_deletion_commands_in_modules(self) -> None:
        for path in MODULE_FILES:
            text = path.read_text(encoding="utf-8")
            with self.subTest(module=path.name):
                self.assertNotIn('"rm"', text)
                self.assertNotIn("shutil.rmtree", text)
                self.assertNotIn("os.remove", text)
                self.assertNotIn(".unlink(", text)


class TestExecutionLock(RepairCase):
    def test_second_repair_of_the_same_kind_is_refused_while_one_is_running(self) -> None:
        module = repair_actions.OWNER["io-throttle"]
        lock = repair_actions._LOCKS[module]
        self.assertTrue(lock.acquire(blocking=False))
        try:
            with self.assertRaises(BladAkcji) as context:
                repair_actions.wykonaj(self.context(), self.u, "io-throttle-restore", {"przebieg": "rar-20261021000000-abcdef"})
            self.assertEqual(context.exception.kod, "cel-niedozwolony")
        finally:
            lock.release()

    def test_lock_is_released_after_an_error(self) -> None:
        with self.assertRaises(BladAkcji) as first:
            repair_actions.wykonaj(self.context(), self.u, "io-throttle-restore", {"przebieg": "rar-20261021000000-abcdef"})
        self.assertEqual(first.exception.kod, "cel-zmienil-sie")
        with self.assertRaises(BladAkcji) as second:
            repair_actions.wykonaj(self.context(), self.u, "io-throttle-restore", {"przebieg": "rar-20261021000000-abcdef"})
        self.assertEqual(second.exception.kod, "cel-zmienil-sie")

    def test_unknown_validation_goes_through_the_global_validators(self) -> None:
        self.assertEqual(self.kod_bledu(actions.WALIDATORY_CELU["zombie-reap"], {"pid": 1}), "zle-zadanie")


class TestRunStore(RepairCase):
    def test_store_keeps_runs_with_private_mode_and_prunes_old_ones(self) -> None:
        clock = [1_790_000_000.0]
        store = common.RunStore(self.u, lambda: clock[0])
        first = store.record("io-throttle", {"a": 1}, "danaco-nexus", clock[0], {"x": 1})
        self.assertRegex(first, r"^rar-\d{14}-[0-9a-f]{6}$")
        self.assertEqual(oct(store.path.stat().st_mode & 0o777), "0o600")
        self.assertEqual(store.get(first)["dane"], {"x": 1})
        self.assertEqual(store.latest("io-throttle", {"a": 1})["id"], first)
        self.assertIsNone(store.latest("io-throttle", {"a": 2}))
        clock[0] += common.RUN_RETENTION_S + 10
        second = store.record("io-throttle", {"a": 1}, "danaco-nexus", clock[0], {})
        self.assertIsNone(store.get(first))
        self.assertIsNotNone(store.get(second))

    def test_store_limits_number_of_runs(self) -> None:
        clock = [1_790_000_000.0]
        store = common.RunStore(self.u, lambda: clock[0])
        ids = []
        for index in range(common.RUN_LIMIT + 5):
            clock[0] += 1
            ids.append(store.record("trash-empty", {}, "danaco-nexus", clock[0], {"n": index}))
        self.assertIsNone(store.get(ids[0]))
        self.assertIsNotNone(store.get(ids[-1]))

    def test_store_survives_corrupt_file(self) -> None:
        store = common.RunStore(self.u)
        store.path.parent.mkdir(parents=True, exist_ok=True)
        store.path.write_text("{nie json", encoding="utf-8")
        run_id = store.record("trash-empty", {}, "danaco-nexus", 1.0, {})
        self.assertIsNotNone(store.get(run_id))

    def test_mark_reverted_blocks_second_undo(self) -> None:
        store = common.RunStore(self.u)
        run_id = store.record("io-throttle", {}, "danaco-nexus", 1.0, {})
        common.run_for_undo(store, run_id, ("io-throttle",))
        store.mark_reverted(run_id, {"by": "x"})
        with self.assertRaises(BladAkcji):
            common.run_for_undo(store, run_id, ("io-throttle",))
        with self.assertRaises(BladAkcji):
            common.run_for_undo(store, run_id, ("trash-empty",))


if __name__ == "__main__":
    unittest.main()
