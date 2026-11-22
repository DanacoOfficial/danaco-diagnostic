# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Testy sprzątania dysku: `disk-cleanup-run` (plan z --dry-run, filtr obszaru, wpisy kosza z przebiegu), `disk-cleanup-restore` i `trash-empty`."""

from __future__ import annotations

import json
import shutil
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import repair_actions_disk as disk
from danaco_diagnostic.context import BladLimituCzasu
from danaco_diagnostic.repair_actions_common import Przebieg, RunStore
from danaco_diagnostic.authentication import BladAkcji

from .repair_actions_helpers import RepairCase

ORIGINAL_FILES_OPERATION = disk.files_operation
SAMPLE = Path(__file__).parent / "data" / "disk-usage-dry-run-nexus.txt"
CACHE = "/danaco-nexus/danaco-cache/build/node"
NOW = datetime(2026, 10, 21, 18, 0, tzinfo=timezone.utc)
CONFIG = {
    "pamiec_podreczna": "/danaco-nexus/danaco-cache", "kasowanie": "/danaco-nexus/danaco-programs/bin/rm",
    "reguly": [
        {"id": "node-kompilacja", "rodzaj": "pliki", "sciezka": CACHE, "wiek_dni": 14, "limit_gb": 12},
        {"id": "uv", "rodzaj": "polecenie", "sciezka": "/danaco-nexus/danaco-cache/packages/uv", "argv": ["/bin/uv", "cache", "prune"]},
        {"id": "apt", "rodzaj": "obserwuj", "sciezka": "/danaco-nexus/danaco-cache/packages/apt", "limit_gb": 2},
    ],
    "docker": {"program": "/usr/bin/docker", "obrazy_bez_znacznika_dni": 7, "pamiec_budowania_dni": 14},
    "kosz": {"sciezka": "/danaco-nexus/danaco-trash", "uwaga_gb": 30, "blad_gb": 60},
}
ITEMS = [f"{CACHE}/v26/a{i}" for i in range(3)]


def plan_text(items: list[str], docker: bool = False, command: bool = False) -> str:
    lines = []
    if command:
        lines.append("[uv] /danaco-nexus/danaco-cache/packages/uv: uruchomiłby `/bin/uv cache prune` (narzędzie nie ma trybu próbnego, rozmiar do odzyskania nieznany)")
    if items:
        lines.append(f"[node-kompilacja] {CACHE}: 12,0 GB, do usunięcia 3,0 MB w {len(items)} pozycjach (wiek ≥ 14 d: 0 B; ponad limit 12 GB: 3,0 MB)")
        lines += [f"        1,0 MB     8 d  {path}" for path in items]
    else:
        lines.append(f"[node-kompilacja] {CACHE}: 1,0 GB, do usunięcia 0 B w 0 pozycjach (wiek ≥ 14 d: 0 B)")
    if docker:
        lines.append("[docker] obrazy bez znacznika starsze niż 7 d: 2 szt., 2,4 GB")
    lines.append("Razem zwolniłby 3,0 MB (bez poleceń narzędzi, które nie mają trybu próbnego)")
    return "\n".join(lines) + "\n"


class DiskCase(RepairCase):
    def setUp(self) -> None:
        super().setUp()
        self.write(self.korzen, "usr/local/sbin/danaco-disk-usage", "#!/bin/sh\n")
        self.write(self.korzen, disk.CONFIG, json.dumps(CONFIG))
        self.items = list(ITEMS)
        for item in self.items:
            self.write(self.korzen, item, "x")
        self.docker = False
        self.command_rule = False
        self.dry_code = 0
        self.cleanup_code = 0
        self.cleanup_output = ""
        self.cleanup_timeout = False
        self.running = False
        self.trash_works = True
        self.trash: dict[str, dict[str, Any]] = {}
        self.configs: list[dict[str, Any]] = []
        self.now = NOW
        self.k = self.context(teraz=self.now)
        patch = mock.patch.object(disk, "files_operation", side_effect=self.files)
        patch.start()
        self.addCleanup(patch.stop)

    # --- mock poleceń -------------------------------------------------------------------------------------------
    def simulate(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[:2] == ["systemctl", "is-active"]:
            return (0, "active\n") if self.running else (3, "inactive\n")
        if argv[0] != disk.PROGRAM:
            return None
        config_path = argv[argv.index("--config") + 1] if "--config" in argv else None
        if config_path:
            self.configs.append(json.loads(Path(config_path).read_text(encoding="utf-8")))
        if "--dry-run" in argv:
            if self.dry_code:
                return self.dry_code, "BŁĄD: konfiguracja\n"
            return 0, plan_text(self.items, self.docker, self.command_rule)
        return self.run_cleanup()

    def run_cleanup(self) -> tuple[int, str]:
        if self.cleanup_timeout:
            raise BladLimituCzasu("Polecenie nie odpowiedziało w ciągu 120 s.")
        lines = [f"[node-kompilacja] {CACHE}: przez nakładkę kosza {len(self.items)} z {len(self.items)} pozycji"]
        for index, item in enumerate(self.items):
            path = self.korzen / item.lstrip("/")
            if self.trash_works:
                trash_path = self.korzen / "trash" / f"2026-10-21T18-00-05-1-{index}_a{index}"
                trash_path.parent.mkdir(parents=True, exist_ok=True)
                trash_path.write_text("x", encoding="utf-8")
                stamp = (self.now + timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
                self.trash[str(trash_path)] = {"sciezka": "/trash/" + trash_path.name, "zrodlo": item, "usunieto": stamp, "nazwa": f"a{index}", "typ": "plik"}
            path.unlink()
        lines.append("Razem zwolniono 3,0 MB")
        return self.cleanup_code, "\n".join(lines) + ("\n" + self.cleanup_output if self.cleanup_output else "") + "\n"

    def files(self, k: Any, operation: str, parameters: dict[str, Any], limit_s: float = 0.0) -> dict[str, Any]:
        if operation == "kosz-lista":
            return {"dostepny": True, "wpisy": list(self.trash.values()), "obcieto": False}
        if operation == "kosz-przywroc":
            rows = []
            for entry_path in parameters["wpisy"]:
                real = self.korzen / entry_path.lstrip("/")
                if real.exists():
                    original = next(v["zrodlo"] for v in self.trash.values() if v["sciezka"] == entry_path)
                    target = self.korzen / original.lstrip("/")
                    if target.exists():
                        rows.append({"wpis": entry_path, "status": "konflikt"})
                        continue
                    shutil.move(real, target)
                    rows.append({"wpis": entry_path, "status": "przywrocono", "cel": original})
                else:
                    rows.append({"wpis": entry_path, "status": "zniknal", "kod": "wpis-zniknal"})
            return {"wyniki": rows}
        if operation == "kosz-oproznij":
            rows = [{"wpis": p, "status": "usunieto"} for p in list(self.trash)]
            self.trash.clear()
            return {"wyniki": rows, "obcieto": False}
        raise AssertionError(operation)

    def execute_cleanup(self, target: dict[str, Any]) -> dict[str, Any]:
        return disk.execute_cleanup(self.k, self.u, disk.CLEANUP, target)


class TestValidation(DiskCase):
    def test_cleanup_targets(self) -> None:
        self.assertEqual(disk.validate_target(disk.CLEANUP, {"obszar": "wszystkie"}), {"obszar": "wszystkie"})
        self.assertEqual(disk.validate_target(disk.CLEANUP, {"obszar": "node-kompilacja", "punkt": "/danaco-nexus"}), {"obszar": "node-kompilacja", "punkt": "/danaco-nexus"})
        for bad in ({}, None, {"obszar": ""}, {"obszar": "Node"}, {"obszar": "a b"}, {"obszar": 5}, {"obszar": "uv", "x": 1}, {"obszar": "uv", "punkt": "/a/../b"}, {"obszar": "uv", "punkt": "a"}):
            with self.subTest(bad=bad):
                self.assertEqual(self.kod_bledu(disk.validate_target, disk.CLEANUP, bad), "zle-zadanie")

    def test_trash_empty_takes_no_parameters(self) -> None:
        self.assertEqual(disk.validate_target(disk.TRASH_EMPTY, {}), {})
        self.assertEqual(disk.validate_target(disk.TRASH_EMPTY, None), {})
        self.assertEqual(self.kod_bledu(disk.validate_target, disk.TRASH_EMPTY, {"x": 1}), "zle-zadanie")

    def test_restore_target(self) -> None:
        self.assertEqual(self.kod_bledu(disk.validate_target, disk.RESTORE, {"przebieg": "zle"}), "zle-zadanie")


class TestPlanParsing(DiskCase):
    def test_real_dry_run_sample(self) -> None:
        plan = disk.parse_plan(SAMPLE.read_text(encoding="utf-8"))
        rules = {r["id"]: r for r in plan["reguly"]}
        self.assertEqual(list(rules), ["node-kompilacja"])
        node = rules["node-kompilacja"]
        self.assertEqual((node["pozycji"], len(node["pozycje"]), node["do_usuniecia_b"], node["razem_b"]), (4027, 5, 42_800_000, 12_000_000_000))
        self.assertEqual(node["pozycje"][0], {"sciezka": "/danaco-nexus/danaco-cache/build/node/v26.8.2-x64-8d7ad2ee-1001/766b7458", "rozmiar_b": 2_600_000})
        self.assertEqual(node["pozycje"][3]["rozmiar_b"], 782_300)
        self.assertEqual(plan["polecenia"], [{"id": "uv", "sciezka": "/danaco-nexus/danaco-cache/packages/uv", "polecenie": "/danaco-nexus/danaco-programs/bin/uv cache prune"}])
        self.assertEqual((plan["docker_szt"], plan["docker_b"], plan["razem_b"]), (2, 2_400_000_000, 2_400_000_000))

    def test_size_parsing(self) -> None:
        self.assertEqual([disk.parse_size(t) for t in ("0 B", "512 B", "1,5 kB", "42,8 MB", "2,4 GB", "1,0 TB", "nieprawda")], [0, 512, 1500, 42_800_000, 2_400_000_000, 10**12, 0])

    def test_run_output_parsing(self) -> None:
        summary = disk.parse_run("[a] /x: przez nakładkę kosza 3 z 4 pozycji\n[b] /y: przez nakładkę kosza 2 z 2 pozycji\nBŁĄD kasowania (kod 1): coś\n")
        self.assertEqual((summary["usuniete"], summary["planowane"], len(summary["bledy"])), (5, 6, 1))


class TestCleanupPrepare(DiskCase):
    def prepare(self, target: dict[str, Any]):
        return disk.prepare_cleanup(self.k, self.u, disk.CLEANUP, target)

    def test_plan_is_shown_and_nothing_is_deleted(self) -> None:
        description = self.prepare({"obszar": "wszystkie"})
        details = dict(description.szczegoly)
        self.assertEqual(details["Pozycji do usunięcia"], "3")
        self.assertIn("Reguła node-kompilacja", details)
        self.assertEqual(self.changes, [])
        self.assertTrue(all((self.korzen / i.lstrip("/")).exists() for i in ITEMS))
        self.assertEqual(description.odwracalne, "częściowo")

    def test_through_action_flow_creates_token_and_changes_nothing(self) -> None:
        description = self.prepare_only(disk.CLEANUP, {"obszar": "node-kompilacja"})
        self.assertTrue(description["token"])
        self.assertEqual(description["ryzyko"], "niskie")
        self.assertEqual(description["odwracalne"], "częściowo")

    def test_area_filter_uses_reduced_config_without_docker(self) -> None:
        self.docker = True
        self.prepare({"obszar": "node-kompilacja"})
        self.assertEqual([r["id"] for r in self.configs[-1]["reguly"]], ["node-kompilacja"])
        self.assertNotIn("docker", self.configs[-1])
        self.assertIn("kosz", self.configs[-1])
        dry = [a for a in self.polecenia if "--dry-run" in a or "--dry-run" in a[-8:]]
        self.assertTrue(dry)

    def test_docker_area_keeps_only_docker(self) -> None:
        self.items = []
        self.docker = True
        self.prepare({"obszar": "docker"})
        self.assertEqual(self.configs[-1]["reguly"], [])
        self.assertIn("docker", self.configs[-1])

    def test_all_areas_use_default_configuration(self) -> None:
        self.prepare({"obszar": "wszystkie"})
        self.assertEqual(self.configs, [])

    def test_unknown_or_observe_only_area_is_refused(self) -> None:
        for area in ("apt", "nie-ma"):
            with self.subTest(area=area):
                self.assertEqual(self.kod_bledu(self.prepare, {"obszar": area}), "cel-zmienil-sie")

    def test_docker_and_commands_raise_risk_and_warn(self) -> None:
        self.docker = True
        self.command_rule = True
        description = self.prepare({"obszar": "wszystkie"})
        self.assertEqual(description.ryzyko, "srednie")
        text = " ".join(description.ostrzezenia)
        self.assertIn("Docker", text)
        self.assertIn("/bin/uv cache prune", text)

    def test_empty_plan_is_refused(self) -> None:
        self.items = []
        self.assertEqual(self.kod_bledu(self.prepare, {"obszar": "wszystkie"}), "cel-niedozwolony")

    def test_running_cleanup_job_is_refused(self) -> None:
        self.running = True
        self.assertEqual(self.kod_bledu(self.prepare, {"obszar": "wszystkie"}), "cel-niedozwolony")

    def test_dry_run_failure_is_refused(self) -> None:
        self.dry_code = 2
        self.assertEqual(self.kod_bledu(self.prepare, {"obszar": "wszystkie"}), "cel-niedozwolony")

    def test_missing_program_is_refused(self) -> None:
        (self.korzen / "usr/local/sbin/danaco-disk-usage").unlink()
        self.assertEqual(self.kod_bledu(self.prepare, {"obszar": "wszystkie"}), "cel-niedozwolony")

    def test_disk_below_threshold_is_refused_when_point_is_given(self) -> None:
        with mock.patch.object(disk, "disk_usage_percent", return_value=40.0):
            self.assertEqual(self.kod_bledu(self.prepare, {"obszar": "wszystkie", "punkt": "/danaco-nexus"}), "cel-zmienil-sie")
        with mock.patch.object(disk, "disk_usage_percent", return_value=91.0):
            description = self.prepare({"obszar": "wszystkie", "punkt": "/danaco-nexus"})
        self.assertEqual(dict(description.szczegoly)["Zajętość dysku teraz"], "91%")


class TestCleanupExecution(DiskCase):
    def test_removes_items_and_records_trash_entries(self) -> None:
        result = self.execute_cleanup({"obszar": "node-kompilacja"})
        self.assertEqual(result["skutek"], "ok")
        self.assertEqual(result["szczegoly"]["usuniete"], 3)
        self.assertEqual(result["szczegoly"]["wpisow_kosza"], 3)
        entry = RunStore(self.u).get(result["szczegoly"]["przebieg"])
        self.assertEqual(len(entry["dane"]["wpisy_kosza"]), 3)
        self.assertEqual(entry["dane"]["kod"], 0)
        self.assertEqual(len([c for c in self.changes if c[0] == disk.PROGRAM]), 1)
        self.assertEqual(self.changes[0][-1], "cleanup")

    def test_only_entries_from_this_run_and_planned_paths_are_recorded(self) -> None:
        self.trash["stary"] = {"sciezka": "/trash/stary", "zrodlo": f"{CACHE}/v1/stary", "usunieto": "2026-10-20T10:00:00Z"}
        self.trash["obcy"] = {"sciezka": "/trash/obcy", "zrodlo": "/home/ktos/plik", "usunieto": "2026-10-21T18:00:05Z"}
        result = self.execute_cleanup({"obszar": "wszystkie"})
        entry = RunStore(self.u).get(result["szczegoly"]["przebieg"])
        self.assertEqual(len(entry["dane"]["wpisy_kosza"]), 3)
        self.assertNotIn("/trash/stary", entry["dane"]["wpisy_kosza"])
        self.assertNotIn("/trash/obcy", entry["dane"]["wpisy_kosza"])

    def test_no_trash_growth_gives_partial_effect_and_explains(self) -> None:
        self.trash_works = False
        result = self.execute_cleanup({"obszar": "wszystkie"})
        self.assertEqual(result["skutek"], "czesciowo")
        self.assertIn("poza koszem", result["komunikat"])
        self.assertEqual(result["szczegoly"]["wpisow_kosza"], 0)

    def test_exit_code_one_is_partial(self) -> None:
        self.cleanup_code = 1
        self.cleanup_output = "BŁĄD kasowania (kod 1): coś poszło nie tak"
        result = self.execute_cleanup({"obszar": "wszystkie"})
        self.assertEqual(result["skutek"], "czesciowo")
        self.assertTrue(any("kasowania" in line for line in result["wiersze"]))

    def test_exit_code_two_is_an_error(self) -> None:
        self.cleanup_code = 2
        self.assertEqual(self.kod_bledu(self.execute_cleanup, {"obszar": "wszystkie"}), "blad-wykonania")

    def test_timeout_keeps_running_in_background_and_is_recorded(self) -> None:
        self.cleanup_timeout = True
        result = self.execute_cleanup({"obszar": "wszystkie"})
        self.assertEqual(result["skutek"], "czesciowo")
        entry = RunStore(self.u).get(result["szczegoly"]["przebieg"])
        self.assertIsNone(entry["dane"]["kod"])

    def test_plan_that_became_empty_is_a_target_change(self) -> None:
        self.items = []
        self.assertEqual(self.kod_bledu(self.execute_cleanup, {"obszar": "wszystkie"}), "cel-zmienil-sie")
        self.assertEqual(self.changes, [])

    def test_running_job_blocks_execution(self) -> None:
        self.running = True
        self.assertEqual(self.kod_bledu(self.execute_cleanup, {"obszar": "wszystkie"}), "cel-niedozwolony")
        self.assertEqual(self.changes, [])

    def test_verification_after_successful_run(self) -> None:
        result = self.execute_cleanup({"obszar": "wszystkie"})
        run = Przebieg(disk.CLEANUP, "danaco-nexus", {"obszar": "wszystkie"}, 0.0, baza={"przebieg": result["szczegoly"]["przebieg"]})
        self.assertTrue(disk.verify_cleanup(self.k, run).passed)
        self.assertEqual(disk.baseline_cleanup(self.k, {"obszar": "wszystkie"}), {"przebieg": result["szczegoly"]["przebieg"]})

    def test_verification_fails_when_item_is_back_or_trash_is_gone(self) -> None:
        result = self.execute_cleanup({"obszar": "wszystkie"})
        run = Przebieg(disk.CLEANUP, "danaco-nexus", {"obszar": "wszystkie"}, 0.0)
        self.write(self.korzen, ITEMS[0], "wrocil")
        verdict = disk.verify_cleanup(self.k, run)
        self.assertFalse(verdict.passed)
        self.assertEqual([c.nazwa for c in verdict.checks if not c.ok], ["pozycje z planu"])
        self.assertTrue(RunStore(self.u).get(result["szczegoly"]["przebieg"]))
        shutil.rmtree(self.korzen / "trash")
        self.assertIn("przyrost kosza", [c.nazwa for c in disk.verify_cleanup(self.k, run).checks if not c.ok])

    def test_verification_without_record_fails(self) -> None:
        self.assertFalse(disk.verify_cleanup(self.k, Przebieg(disk.CLEANUP, "danaco-nexus", {"obszar": "x"}, 0.0)).passed)


class TestRestore(DiskCase):
    def run_id(self) -> str:
        return self.execute_cleanup({"obszar": "wszystkie"})["szczegoly"]["przebieg"]

    def test_prepare_does_not_restore(self) -> None:
        run_id = self.run_id()
        description = disk.prepare_restore(self.k, self.u, disk.RESTORE, {"przebieg": run_id})
        self.assertIn("3 pozycji", description.opis)
        self.assertFalse((self.korzen / ITEMS[0].lstrip("/")).exists())

    def test_restore_moves_entries_back(self) -> None:
        run_id = self.run_id()
        result = disk.execute_restore(self.k, self.u, disk.RESTORE, {"przebieg": run_id})
        self.assertEqual(result["skutek"], "ok")
        self.assertEqual(result["szczegoly"]["przywrocono"], 3)
        self.assertTrue(all((self.korzen / i.lstrip("/")).exists() for i in ITEMS))
        verdict = disk.verify_restore(self.k, Przebieg(disk.RESTORE, "danaco-nexus", {"przebieg": run_id}, 0.0))
        self.assertTrue(verdict.passed)
        self.assertEqual(self.kod_bledu(disk.prepare_restore, self.k, self.u, disk.RESTORE, {"przebieg": run_id}), "cel-niedozwolony")

    def test_conflict_makes_it_partial(self) -> None:
        run_id = self.run_id()
        self.write(self.korzen, ITEMS[1], "nowy plik na miejscu")
        result = disk.execute_restore(self.k, self.u, disk.RESTORE, {"przebieg": run_id})
        self.assertEqual((result["skutek"], result["szczegoly"]["konflikty"], result["szczegoly"]["przywrocono"]), ("czesciowo", 1, 2))

    def test_refused_when_trash_was_emptied(self) -> None:
        run_id = self.run_id()
        shutil.rmtree(self.korzen / "trash")
        self.assertEqual(self.kod_bledu(disk.prepare_restore, self.k, self.u, disk.RESTORE, {"przebieg": run_id}), "cel-niedozwolony")

    def test_refused_when_run_left_nothing_in_trash(self) -> None:
        self.trash_works = False
        run_id = self.run_id()
        self.assertEqual(self.kod_bledu(disk.prepare_restore, self.k, self.u, disk.RESTORE, {"przebieg": run_id}), "cel-niedozwolony")

    def test_unknown_or_foreign_run(self) -> None:
        self.assertEqual(self.kod_bledu(disk.prepare_restore, self.k, self.u, disk.RESTORE, {"przebieg": "rar-20261021000000-abcdef"}), "cel-zmienil-sie")
        other = RunStore(self.u).record("trash-empty", {}, "danaco-nexus", 0.0, {})
        self.assertEqual(self.kod_bledu(disk.prepare_restore, self.k, self.u, disk.RESTORE, {"przebieg": other}), "cel-zmienil-sie")


class TestTrashEmpty(DiskCase):
    def state(self, size_gib: float = 20.0, usage: float = 96.0):
        self.size = int(size_gib * (1 << 30))
        self.usage = usage
        patches = [
            mock.patch.object(disk.kosz, "zbierz", side_effect=lambda k: {"dostepne": True, "rozmiar_b": self.size, "wpisy": 1234}),
            mock.patch.object(disk, "disk_usage_percent", side_effect=lambda path: self.usage),
            mock.patch.object(disk.kosz, "oznacz_nieaktualny"),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_prepare_is_high_risk_and_irreversible(self) -> None:
        self.state()
        description = disk.prepare_trash_empty(self.k, self.u, disk.TRASH_EMPTY, {})
        self.assertEqual((description.ryzyko, description.odwracalne), ("wysokie", "nie"))
        self.assertIn("20,0 GiB", description.opis)
        self.assertEqual(self.changes, [])

    def test_prepare_through_action_flow(self) -> None:
        self.state()
        description = self.prepare_only(disk.TRASH_EMPTY, {})
        self.assertEqual((description["ryzyko"], description["odwracalne"]), ("wysokie", "nie"))

    def test_small_trash_is_refused(self) -> None:
        self.state(size_gib=5)
        self.assertEqual(self.kod_bledu(disk.prepare_trash_empty, self.k, self.u, disk.TRASH_EMPTY, {}), "cel-niedozwolony")

    def test_disk_below_critical_threshold_is_refused(self) -> None:
        self.state(usage=90.0)
        self.assertEqual(self.kod_bledu(disk.prepare_trash_empty, self.k, self.u, disk.TRASH_EMPTY, {}), "cel-niedozwolony")

    def test_unmeasured_trash_is_refused(self) -> None:
        with mock.patch.object(disk.kosz, "zbierz", return_value={"dostepne": True, "rozmiar_b": None}):
            self.assertEqual(self.kod_bledu(disk.prepare_trash_empty, self.k, self.u, disk.TRASH_EMPTY, {}), "cel-niedozwolony")

    def test_execute_empties_trash_and_checks_disk(self) -> None:
        self.state()
        self.trash["a"] = {"sciezka": "/trash/a", "zrodlo": "/x/a", "usunieto": "2026-10-21T10:00:00Z"}
        calls = []
        original = self.files

        def tracked(k: Any, operation: str, parameters: dict[str, Any], limit_s: float = 0.0) -> dict[str, Any]:
            calls.append(operation)
            if operation == "kosz-oproznij":
                self.usage = 70.0
            return original(k, operation, parameters, limit_s)

        with mock.patch.object(disk, "files_operation", side_effect=tracked):
            result = disk.execute_trash_empty(self.k, self.u, disk.TRASH_EMPTY, {})
        self.assertEqual(calls, ["kosz-oproznij"])
        self.assertEqual((result["skutek"], result["szczegoly"]["usuniete"]), ("ok", 1))
        verdict = disk.verify_trash_empty(self.k, Przebieg(disk.TRASH_EMPTY, "danaco-nexus", {}, 0.0, baza=disk.baseline_trash_empty(self.k, {})))
        self.assertTrue(verdict.passed)

    def test_disk_still_critical_after_emptying_is_partial_and_fails_verification(self) -> None:
        self.state()
        self.trash["a"] = {"sciezka": "/trash/a", "zrodlo": "/x/a", "usunieto": "2026-10-21T10:00:00Z"}
        result = disk.execute_trash_empty(self.k, self.u, disk.TRASH_EMPTY, {})
        self.assertEqual(result["skutek"], "czesciowo")
        self.assertFalse(disk.verify_trash_empty(self.k, Przebieg(disk.TRASH_EMPTY, "danaco-nexus", {}, 0.0)).passed)

    def test_execute_rechecks_conditions(self) -> None:
        self.state(size_gib=1)
        with mock.patch.object(disk, "files_operation") as operation:
            self.assertEqual(self.kod_bledu(disk.execute_trash_empty, self.k, self.u, disk.TRASH_EMPTY, {}), "cel-niedozwolony")
        operation.assert_not_called()

    def test_failed_entries_make_partial(self) -> None:
        self.state()
        with mock.patch.object(disk, "files_operation", return_value={"wyniki": [{"wpis": "a", "status": "usunieto"}, {"wpis": "b", "status": "blad", "komunikat": "nie wolno"}], "obcieto": False}):
            result = disk.execute_trash_empty(self.k, self.u, disk.TRASH_EMPTY, {})
        self.assertNotEqual(result["skutek"], "ok")
        self.assertEqual(result["szczegoly"]["bledy"], 1)


class TestFilesOperation(DiskCase):
    """Prawdziwa funkcja `files_operation` z podmienionym `subprocess.run` (bez uruchamiania czegokolwiek)."""

    def call(self, **result: Any) -> dict[str, Any]:
        completed = mock.Mock(returncode=result.get("returncode", 0), stdout=result.get("stdout", b"{}"), stderr=result.get("stderr", b""))
        with mock.patch.object(disk.subprocess, "run", return_value=completed) as run:
            reply = ORIGINAL_FILES_OPERATION(self.k, "kosz-lista", {"a": 1}, 5.0)
        self.run_call = run.call_args
        return reply

    def test_command_goes_through_the_files_module_with_parameters_on_stdin(self) -> None:
        self.assertEqual(self.call(stdout=b'{"wpisy": []}'), {"wpisy": []})
        argv = self.run_call.args[0]
        self.assertEqual(argv[-4:], ["/usr/local/sbin/danaco-diagnostic", "pliki", "kosz-lista", "-"], argv)
        self.assertEqual(self.run_call.kwargs["input"], b'{"a": 1}\n')

    def test_refusal_exit_code_is_an_action_error(self) -> None:
        with self.assertRaises(BladAkcji):
            self.call(returncode=2, stderr=b"odmowa")

    def test_invalid_json_is_an_error(self) -> None:
        for body in (b"nie json", b"[1]"):
            with self.subTest(body=body):
                self.assertEqual(self.kod_bledu(self.call, stdout=body), "blad-wykonania")

    def test_timeout_is_an_error(self) -> None:
        with mock.patch.object(disk.subprocess, "run", side_effect=disk.subprocess.TimeoutExpired("x", 5)):
            self.assertEqual(self.kod_bledu(ORIGINAL_FILES_OPERATION, self.k, "kosz-lista", {}, 5.0), "blad-wykonania")


if __name__ == "__main__":
    unittest.main()
