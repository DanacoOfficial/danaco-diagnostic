# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Testy wdrożenia obszaru konfiguracji (`config-deploy-area`): plan z --check, kopia przed wdrożeniem, weryfikacja i cofnięcie z kopii."""

from __future__ import annotations

import shutil
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import repair_actions_config as config
from danaco_diagnostic.repair_actions_common import Przebieg, RunStore

from .repair_actions_helpers import RepairCase

AREA = "systemd"
UNIT = "/etc/systemd/system/danaco-x.service"
CONF = "/danaco-nexus/danaco-services/danaco-diagnostic/config/y.conf"
NEW = "/danaco-nexus/danaco-services/danaco-diagnostic/config/nowy.conf"
SUDOERS = "/etc/sudoers.d/danaco"
CHECK_SAMPLE = """\
ROZNA-TRESC                copy       /danaco-server/danaco-services/code-cli/README.md <- services/code-cli/server/danaco-services-README.md
BRAK                       copy       /danaco-nexus/danaco-services/danaco-diagnostic/config/nowy.conf <- layout/nowy.conf
OSIEROCONY                 poza-wykazem /etc/systemd/system/danaco-stary.service
ROZNA-TRESC-ZRODLA         poza-wykazem /etc/systemd/system/danaco-obcy.service <- /repo/obcy.service
ROZNA-TRESC                copy       /etc/passwd <- layout/passwd
NIEWLACZONA                wlaczenie  /etc/systemd/system/timers.target.wants/x.timer -> /etc/systemd/system/x.timer
Serwer server: zgodne 599, różnice 6, zmienione 0, błędy 0
"""


class ConfigCase(RepairCase):
    def setUp(self) -> None:
        super().setUp()
        self.write(self.korzen, "usr/local/sbin/danaco-config-deploy", "#!/bin/sh\n")
        self.repo = {UNIT: "[Service]\nnowa\n", CONF: "nowa treść\n", NEW: "zupelnie nowy\n"}
        self.write(self.korzen, UNIT, "[Service]\nstara\n")
        self.write(self.korzen, CONF, "stara treść\n")
        self.immutable: set[str] = set()
        self.dirty = ""
        self.git_code = 0
        self.deploy_code = 0
        self.deploy_applies = True
        self.cp_fails = False
        self.k = self.context()

    def live(self, path: str) -> Path:
        return self.korzen / path.lstrip("/")

    def real(self, path: str) -> Path:
        return Path(path) if path.startswith(str(self.u.katalog_danych)) else self.live(path)

    def diffs(self) -> list[str]:
        lines = []
        for path, content in self.repo.items():
            live = self.live(path)
            if not live.exists():
                lines.append(f"{'BRAK':<26} {'copy':<10} {path} <- repo{path}")
            elif live.read_text(encoding="utf-8") != content:
                lines.append(f"{'ROZNA-TRESC':<26} {'copy':<10} {path} <- repo{path}")
        return lines

    def simulate(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[0] == "git":
            return self.git_code, self.dirty if self.git_code == 0 else "fatal: not a git repository\n"
        if argv[0] == "lsattr":
            return 0, "".join(f"{'----i---------e-------' if p in self.immutable else '--------------e-------'} {p}\n" for p in argv[3:])
        if argv[0] == "cp":
            if self.cp_fails:
                return 1, "cp: brak miejsca\n"
            paths = [a for a in argv[2:] if not a.startswith("-")]
            source, destination = self.real(paths[0]), self.real(paths[1])
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            return 0, ""
        if argv[0] == "mv":
            source, destination = self.real(argv[-2]), self.real(argv[-1])
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(source, destination)
            return 0, ""
        if argv[0] == config.PROGRAM:
            return self.program(argv[1:])
        return None

    def program(self, args: list[str]) -> tuple[int, str]:
        area = args[args.index("--area") + 1] if "--area" in args else None
        if args[0] == "--check":
            lines = self.diffs()
            summary = f"Serwer nexus: zgodne 10, różnice {len(lines)}, zmienione 0, błędy 0"
            return (1 if lines else 0), "\n".join([*lines, summary]) + "\n"
        assert args[0] == "--deploy" and area
        if self.deploy_applies:
            for path, content in self.repo.items():
                self.write(self.korzen, path, content)
        return self.deploy_code, "wdrożono\nvisudo -c: poprawne\n"

    def deploy(self) -> dict[str, Any]:
        return config.execute_deploy(self.k, self.u, config.DEPLOY, {"obszar": AREA})


class TestValidation(ConfigCase):
    def test_targets(self) -> None:
        for area in ("systemd", "services/caddy", "layout/server", "a.b-c/d_e"):
            self.assertEqual(config.validate_target(config.DEPLOY, {"obszar": area}), {"obszar": area})
        for bad in ({}, None, {"obszar": ""}, {"obszar": "../etc"}, {"obszar": "/etc"}, {"obszar": "A"}, {"obszar": "a/../b"}, {"obszar": "a b"}, {"obszar": "a;b"}, {"obszar": 1}, {"obszar": "systemd", "x": 1}, {"obszar": "a/b/c/d/e"}):
            with self.subTest(bad=bad):
                self.assertEqual(self.kod_bledu(config.validate_target, config.DEPLOY, bad), "zle-zadanie")
        self.assertEqual(self.kod_bledu(config.validate_target, config.RESTORE, {"przebieg": "x"}), "zle-zadanie")


class TestCheckParsing(ConfigCase):
    def test_real_check_lines(self) -> None:
        plan = config.parse_check(CHECK_SAMPLE)
        self.assertEqual([(r["status"], r["tryb"], r["sciezka"]) for r in plan["zmiany"]], [
            ("ROZNA-TRESC", "copy", "/danaco-server/danaco-services/code-cli/README.md"), ("BRAK", "copy", "/danaco-nexus/danaco-services/danaco-diagnostic/config/nowy.conf"),
            ("NIEWLACZONA", "wlaczenie", "/etc/systemd/system/timers.target.wants/x.timer"),
        ])
        self.assertEqual({r["sciezka"] for r in plan["poza_wykazem"]}, {"/etc/systemd/system/danaco-stary.service", "/etc/systemd/system/danaco-obcy.service", "/etc/passwd"})
        self.assertEqual(plan["podsumowanie"], {"same": 599, "diff": 6, "changed": 0, "errors": 0})


class TestAreasRead(ConfigCase):
    def test_groups_differences_by_repository_area_without_changing_anything(self) -> None:
        original = config.run_as_root
        config.run_as_root = lambda k, argv, limit: (1, CHECK_SAMPLE)
        self.addCleanup(setattr, config, "run_as_root", original)
        result = config.deploy_areas(self.k, {})
        self.assertEqual([(a["obszar"], a["plikow"]) for a in result["obszary"]], [("layout", 1), ("services/code-cli", 1), ("systemd", 1)])
        self.assertEqual(result["poza_wykazem"], 3)
        self.assertEqual(self.changes, [])

    def test_compliant_server_has_no_areas(self) -> None:
        self.repo = {}
        self.assertEqual(config.deploy_areas(self.k, None)["obszary"], [])

    def test_check_failure_is_refused(self) -> None:
        original = config.run_as_root
        config.run_as_root = lambda k, argv, limit: (3, "błąd\n")
        self.addCleanup(setattr, config, "run_as_root", original)
        self.assertEqual(self.kod_bledu(config.deploy_areas, self.k, None), "cel-niedozwolony")


class TestPrepare(ConfigCase):
    def test_plan_with_differences_and_no_changes(self) -> None:
        description = config.prepare_deploy(self.k, self.u, config.DEPLOY, {"obszar": AREA})
        self.assertEqual((description.ryzyko, description.wymaga_hasla, description.odwracalne), ("wysokie", True, "tak"))
        details = dict(description.szczegoly)
        self.assertEqual(details["Polecenie"], f"danaco-config-deploy --deploy --area {AREA}")
        self.assertEqual(details["Plików do zmiany"], "3")
        self.assertEqual(self.changes, [])
        self.assertEqual(self.live(UNIT).read_text(), "[Service]\nstara\n")
        self.assertFalse(self.live(NEW).exists())

    def test_through_action_flow_requires_password_and_creates_token(self) -> None:
        description = self.prepare_only(config.DEPLOY, {"obszar": AREA})
        self.assertTrue(description["wymaga_hasla"])
        self.assertEqual(description["ryzyko"], "wysokie")
        self.assertTrue(description["token"])

    def test_compliant_area_is_refused(self) -> None:
        self.repo = {}
        self.assertEqual(self.kod_bledu(config.prepare_deploy, self.k, self.u, config.DEPLOY, {"obszar": AREA}), "cel-niedozwolony")

    def test_only_outside_manifest_differences_are_refused(self) -> None:
        original = config.check_area

        def only_outside(k: Any, area: str):
            return 1, config.parse_check("OSIEROCONY  poza-wykazem /etc/systemd/system/danaco-stary.service\nROZNA-TRESC copy /etc/passwd <- layout/passwd\n"), ""

        config.check_area = only_outside
        self.addCleanup(setattr, config, "check_area", original)
        self.assertEqual(self.kod_bledu(config.prepare_deploy, self.k, self.u, config.DEPLOY, {"obszar": AREA}), "cel-niedozwolony")

    def test_dirty_repository_is_refused(self) -> None:
        self.dirty = " M deploy/manifest.tsv\n"
        self.assertEqual(self.kod_bledu(config.prepare_deploy, self.k, self.u, config.DEPLOY, {"obszar": AREA}), "cel-niedozwolony")

    def test_unreadable_repository_is_refused(self) -> None:
        self.git_code = 128
        self.assertEqual(self.kod_bledu(config.prepare_deploy, self.k, self.u, config.DEPLOY, {"obszar": AREA}), "cel-niedozwolony")

    def test_too_many_files_are_refused(self) -> None:
        self.repo = {f"/danaco-nexus/danaco-services/danaco-diagnostic/config/p{i}.conf": "x" for i in range(config.MAX_FILES + 1)}
        self.assertEqual(self.kod_bledu(config.prepare_deploy, self.k, self.u, config.DEPLOY, {"obszar": AREA}), "cel-niedozwolony")

    def test_missing_program_is_refused(self) -> None:
        (self.korzen / "usr/local/sbin/danaco-config-deploy").unlink()
        self.assertEqual(self.kod_bledu(config.prepare_deploy, self.k, self.u, config.DEPLOY, {"obszar": AREA}), "cel-niedozwolony")

    def test_critical_files_are_called_out(self) -> None:
        self.repo[SUDOERS] = "x\n"
        description = config.prepare_deploy(self.k, self.u, config.DEPLOY, {"obszar": AREA})
        self.assertIn("sudoers", " ".join(description.ostrzezenia))


class TestExecute(ConfigCase):
    def test_backup_comes_before_deploy_and_deploy_is_verified(self) -> None:
        result = self.deploy()
        self.assertEqual(result["skutek"], "ok")
        order = [c[0] if c[0] != config.PROGRAM else c[1] for c in self.changes]
        self.assertLess(order.index("cp"), order.index("--deploy"))
        self.assertEqual(self.live(UNIT).read_text(), "[Service]\nnowa\n")
        entry = RunStore(self.u).get(result["szczegoly"]["przebieg"])
        by_path = {e["sciezka"]: e for e in entry["dane"]["pliki"]}
        self.assertEqual(by_path[NEW]["przed"], "brak")
        self.assertIsNone(by_path[NEW]["kopia"])
        self.assertTrue(Path(by_path[UNIT]["kopia"]).read_text(), "[Service]\nstara\n")
        self.assertEqual(entry["dane"]["kod_wdrozenia"], 0)
        self.assertEqual(entry["dane"]["kod_kontroli"], 0)
        self.assertEqual(oct((Path(by_path[UNIT]["kopia"]).parent).stat().st_mode & 0o777), "0o700")

    def test_backup_failure_prevents_deploy(self) -> None:
        self.cp_fails = True
        self.assertEqual(self.kod_bledu(self.deploy), "blad-wykonania")
        self.assertFalse(any(c[:1] == [config.PROGRAM] and "--deploy" in c for c in self.changes))
        self.assertEqual(self.live(UNIT).read_text(), "[Service]\nstara\n")

    def test_deploy_failure_keeps_backup_for_undo_and_reports_no_effect(self) -> None:
        self.deploy_code = 3
        self.deploy_applies = False
        result = self.deploy()
        self.assertEqual(result["skutek"], "brak")
        self.assertIn("przebieg", result["szczegoly"])
        self.assertTrue(RunStore(self.u).get(result["szczegoly"]["przebieg"])["dane"]["pliki"])

    def test_deploy_ok_but_area_still_different_is_partial(self) -> None:
        self.deploy_applies = False
        result = self.deploy()
        self.assertEqual(result["skutek"], "czesciowo")

    def test_conditions_are_rechecked(self) -> None:
        self.dirty = " M x\n"
        self.assertEqual(self.kod_bledu(self.deploy), "cel-niedozwolony")
        self.assertEqual(self.changes, [])

    def test_immutable_attribute_is_recorded(self) -> None:
        self.immutable = {UNIT}
        result = self.deploy()
        entry = RunStore(self.u).get(result["szczegoly"]["przebieg"])
        self.assertEqual({e["sciezka"]: e["niezmienny"] for e in entry["dane"]["pliki"]}, {UNIT: True, CONF: False, NEW: False})


class TestVerification(ConfigCase):
    def test_passes_after_deploy_and_fails_when_differences_return(self) -> None:
        result = self.deploy()
        run = Przebieg(config.DEPLOY, "danaco-nexus", {"obszar": AREA}, 0.0, baza={"przebieg": result["szczegoly"]["przebieg"]})
        self.assertTrue(config.verify_deploy(self.k, run).passed)
        self.write(self.korzen, CONF, "zmienione ponownie\n")
        verdict = config.verify_deploy(self.k, run)
        self.assertFalse(verdict.passed)
        self.assertEqual(verdict.checks[0].nazwa, "zgodność obszaru (--check)")

    def test_fails_when_backup_is_missing(self) -> None:
        result = self.deploy()
        entry = RunStore(self.u).get(result["szczegoly"]["przebieg"])
        Path(entry["dane"]["pliki"][0]["kopia"]).unlink()
        run = Przebieg(config.DEPLOY, "danaco-nexus", {"obszar": AREA}, 0.0)
        verdict = config.verify_deploy(self.k, run)
        self.assertFalse(verdict.passed)
        self.assertIn("kopie plików przed wdrożeniem", [c.nazwa for c in verdict.checks if not c.ok])

    def test_baseline_has_the_run_id(self) -> None:
        result = self.deploy()
        self.assertEqual(config.baseline_deploy(self.k, {"obszar": AREA}), {"przebieg": result["szczegoly"]["przebieg"]})


class TestRestore(ConfigCase):
    def restore(self, run_id: str) -> dict[str, Any]:
        return config.execute_restore(self.k, self.u, config.RESTORE, {"przebieg": run_id})

    def test_files_return_to_their_previous_content_and_created_file_is_moved_not_deleted(self) -> None:
        run_id = self.deploy()["szczegoly"]["przebieg"]
        description = config.prepare_restore(self.k, self.u, config.RESTORE, {"przebieg": run_id})
        self.assertEqual((description.ryzyko, description.wymaga_hasla), ("wysokie", True))
        self.changes.clear()
        result = self.restore(run_id)
        self.assertEqual(result["skutek"], "ok")
        self.assertEqual(self.live(UNIT).read_text(), "[Service]\nstara\n")
        self.assertEqual(self.live(CONF).read_text(), "stara treść\n")
        self.assertFalse(self.live(NEW).exists())
        moved = [c for c in self.changes if c[0] == "mv"]
        self.assertEqual(len(moved), 1)
        self.assertTrue(Path(moved[0][-1]).exists())
        self.assertIn(["systemctl", "daemon-reload"], self.changes)
        self.assertTrue(config.verify_restore(self.k, Przebieg(config.RESTORE, "danaco-nexus", {"przebieg": run_id}, 0.0)).passed)
        self.assertEqual(self.kod_bledu(config.prepare_restore, self.k, self.u, config.RESTORE, {"przebieg": run_id}), "cel-niedozwolony")

    def test_file_changed_after_deploy_is_skipped(self) -> None:
        run_id = self.deploy()["szczegoly"]["przebieg"]
        self.write(self.korzen, CONF, "ktoś zmienił po wdrożeniu\n")
        result = self.restore(run_id)
        self.assertEqual(result["skutek"], "czesciowo")
        self.assertEqual(self.live(CONF).read_text(), "ktoś zmienił po wdrożeniu\n")
        self.assertEqual(self.live(UNIT).read_text(), "[Service]\nstara\n")
        self.assertTrue(any("zmieniony po wdrożeniu" in line for line in result["wiersze"]))

    def test_refused_when_everything_was_changed_after_deploy(self) -> None:
        run_id = self.deploy()["szczegoly"]["przebieg"]
        for path in (UNIT, CONF, NEW):
            self.write(self.korzen, path, "inne\n")
        self.assertEqual(self.kod_bledu(config.prepare_restore, self.k, self.u, config.RESTORE, {"przebieg": run_id}), "cel-niedozwolony")

    def test_immutable_file_is_unlocked_and_locked_again(self) -> None:
        self.immutable = {UNIT}
        run_id = self.deploy()["szczegoly"]["przebieg"]
        self.changes.clear()
        self.restore(run_id)
        attributes = [c for c in self.changes if c[0] == "chattr"]
        self.assertEqual(attributes, [["chattr", "-i", "--", UNIT], ["chattr", "+i", "--", UNIT]])
        positions = [c for c in self.changes if c[0] in ("chattr", "cp") and UNIT in c]
        self.assertEqual([c[0] for c in positions], ["chattr", "cp", "chattr"])

    def test_nothing_to_restore_when_content_already_matches(self) -> None:
        run_id = self.deploy()["szczegoly"]["przebieg"]
        self.restore(run_id)
        other = self.deploy()["szczegoly"]["przebieg"]
        self.restore(other)
        self.assertEqual(self.kod_bledu(config.prepare_restore, self.k, self.u, config.RESTORE, {"przebieg": other}), "cel-niedozwolony")

    def test_unfinished_deploy_cannot_be_undone(self) -> None:
        run_id = RunStore(self.u).record(config.DEPLOY, {"obszar": AREA}, "danaco-nexus", 0.0, {"pliki": [], "kod_wdrozenia": None, "po": {}})
        self.assertEqual(self.kod_bledu(config.prepare_restore, self.k, self.u, config.RESTORE, {"przebieg": run_id}), "cel-niedozwolony")

    def test_restore_command_failure_is_reported_and_allows_a_retry(self) -> None:
        run_id = self.deploy()["szczegoly"]["przebieg"]
        self.cp_fails = True
        result = self.restore(run_id)
        self.assertEqual(result["skutek"], "czesciowo")
        self.assertEqual(result["szczegoly"]["przywrocono"], 1)
        self.assertTrue(any("Nie udało się przywrócić" in line for line in result["wiersze"]))
        self.assertEqual(self.live(UNIT).read_text(), "[Service]\nnowa\n")
        self.cp_fails = False
        retry = self.restore(run_id)
        self.assertEqual(retry["skutek"], "ok")
        self.assertEqual(self.live(UNIT).read_text(), "[Service]\nstara\n")


class TestFingerprint(ConfigCase):
    def test_kinds(self) -> None:
        self.assertEqual(config.fingerprint(self.live("/nie/ma")), "brak")
        self.assertTrue(config.fingerprint(self.live(CONF)).startswith("plik:"))
        link = self.live("/danaco-nexus/danaco-services/danaco-diagnostic/config/link")
        link.symlink_to("/gdzies")
        self.assertEqual(config.fingerprint(link), "dowiazanie:/gdzies")
        self.assertEqual(config.fingerprint(self.live("/danaco-nexus/danaco-services/danaco-diagnostic/config")), "katalog")
        before = config.fingerprint(self.live(CONF))
        self.live(CONF).chmod(0o600)
        self.assertNotEqual(before, config.fingerprint(self.live(CONF)))


if __name__ == "__main__":
    unittest.main()
