# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Testy ograniczenia zapisu na dysk (`io-throttle`), jego cofnięcia i wyboru procesu z największym zapisem."""

from __future__ import annotations

import unittest
from unittest import mock

from danaco_diagnostic import repair_actions_io as io_actions
from danaco_diagnostic.repair_actions_common import Przebieg, RunStore

from .repair_actions_helpers import ProcCase

UNIT = "danaco-sync.service"
DEVICE = "/dev/md5"
PSI_HIGH = "some avg10=30.00 avg60=20.00 avg300=10.00 total=1\nfull avg10=12.50 avg60=8.00 avg300=4.00 total=1\n"
PSI_LOW = "some avg10=1.00 avg60=1.00 avg300=1.00 total=1\nfull avg10=0.40 avg60=0.40 avg300=0.40 total=1\n"


class IoCase(ProcCase):
    def setUp(self) -> None:
        super().setUp()
        self.limits: dict[str, list[list[object]]] = {UNIT: []}
        self.ionice_state: dict[int, tuple[str, int | None]] = {300: ("best-effort", 4)}
        self.ionice_fails = False
        self.mount_source: str | None = DEVICE
        self.add_process(1, "systemd", cgroup="/init.scope")
        self.add_process(300, "rsync", start="300", cgroup=f"/system.slice/{UNIT}", ppid=1, cmdline="rsync -a /a /b")
        self.write(self.korzen, "dev/md5", "")
        self.write(self.sys, "block/nvme0n1/queue/scheduler", "[none] mq-deadline\n")
        (self.sys / "block/md5/slaves/nvme0n1").mkdir(parents=True)
        self.write(self.sys, "fs/cgroup/cgroup.controllers", "cpuset cpu io memory pids\n")
        self.write(self.proc, "pressure/io", PSI_HIGH)
        self.target = {"pid": 300, "start": "300", "limit_mib": 50, "urzadzenie": DEVICE}

    def set_scheduler(self, text: str) -> None:
        self.write(self.sys, "block/nvme0n1/queue/scheduler", text)

    def simulate(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[0] == "findmnt":
            return (0, self.mount_source + "\n") if self.mount_source else (1, "")
        if argv[:5] == ["systemctl", "show", "-p", "IOWriteBandwidthMax", "--value"]:
            return 0, "".join(f"{device} {value}\n" for device, value in self.limits.get(argv[5], []))
        if argv[:3] == ["systemctl", "set-property", "--runtime"]:
            unit, assignment = argv[3], argv[4]
            value = assignment.split("=", 1)[1]
            if value == "":
                self.limits[unit] = []
            else:
                device, number = value.split()
                self.limits[unit] = [row for row in self.limits[unit] if row[0] != device] + [[device, int(number)]]
            return 0, ""
        if argv[:2] == ["ionice", "-p"]:
            pid = int(argv[2])
            klass, priority = self.ionice_state[pid]
            return 0, klass + (f": prio {priority}" if priority is not None else "") + "\n"
        if argv[:2] == ["ionice", "-c"]:
            if self.ionice_fails:
                return 1, "ionice: ioprio_set failed"
            names = {0: "none", 1: "realtime", 2: "best-effort", 3: "idle"}
            klass = names[int(argv[2])]
            priority = int(argv[4]) if argv[3] == "-n" else None
            self.ionice_state[int(argv[-1])] = (klass, priority)
            return 0, ""
        return None


class TestIoValidation(IoCase):
    def test_good_target(self) -> None:
        self.assertEqual(io_actions.validate_target(io_actions.THROTTLE, self.target), self.target)

    def test_bad_targets(self) -> None:
        for change in ({"pid": 1}, {"pid": "x"}, {"start": "a"}, {"limit_mib": 1}, {"limit_mib": 100000}, {"limit_mib": True}, {"urzadzenie": "md5"}, {"urzadzenie": "/dev/../etc/passwd"}, {"urzadzenie": "/etc/x"}):
            with self.subTest(change=change):
                self.assertEqual(self.kod_bledu(io_actions.validate_target, io_actions.THROTTLE, {**self.target, **change}), "zle-zadanie")
        self.assertEqual(self.kod_bledu(io_actions.validate_target, io_actions.THROTTLE, {"pid": 300}), "zle-zadanie")

    def test_restore_target(self) -> None:
        self.assertEqual(self.kod_bledu(io_actions.validate_target, io_actions.RESTORE, {"przebieg": "x"}), "zle-zadanie")


class TestMechanism(IoCase):
    def test_none_scheduler_with_unit_uses_cgroup_limit(self) -> None:
        description = io_actions.prepare_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)
        command = dict(description.szczegoly)["Polecenie"]
        self.assertEqual(command, f"systemctl set-property --runtime {UNIT} IOWriteBandwidthMax={DEVICE} {50 << 20}")
        self.assertEqual(dict(description.szczegoly)["Mechanizm"], "cgroup")
        self.assertEqual((description.ryzyko, description.odwracalne), ("niskie", "tak"))

    def test_bfq_uses_ionice_idle(self) -> None:
        self.set_scheduler("mq-deadline kyber [bfq] none\n")
        description = io_actions.prepare_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)
        self.assertEqual(dict(description.szczegoly)["Polecenie"], "ionice -c 3 -p 300")

    def test_none_scheduler_without_unit_is_refused(self) -> None:
        self.add_process(300, "rsync", start="300", cgroup="/", ppid=1)
        self.assertEqual(self.kod_bledu(io_actions.prepare_throttle, self.context(), self.u, io_actions.THROTTLE, self.target), "cel-niedozwolony")

    def test_missing_io_controller_is_refused(self) -> None:
        self.write(self.sys, "fs/cgroup/cgroup.controllers", "cpuset cpu memory\n")
        self.assertEqual(self.kod_bledu(io_actions.prepare_throttle, self.context(), self.u, io_actions.THROTTLE, self.target), "cel-niedozwolony")

    def test_missing_device_is_target_change(self) -> None:
        self.target["urzadzenie"] = "/dev/md9"
        self.assertEqual(self.kod_bledu(io_actions.prepare_throttle, self.context(), self.u, io_actions.THROTTLE, self.target), "cel-zmienil-sie")

    def test_partition_members_are_resolved_to_the_parent_disk(self) -> None:
        (self.sys / "block/md5/slaves/nvme0n1").rmdir()
        (self.sys / "block/md5/slaves/nvme0n1p5").mkdir()
        (self.sys / "block/nvme0n1/nvme0n1p5").mkdir()
        (self.sys / "block/nvme0n1/nvme0n1p5/partition").write_text("5\n")
        (self.sys / "class/block").mkdir(parents=True)
        (self.sys / "class/block/nvme0n1p5").symlink_to(self.sys / "block/nvme0n1/nvme0n1p5")
        self.assertEqual(io_actions.active_schedulers(self.context(), "md5"), ["none"])
        self.set_scheduler("[bfq] none\n")
        self.assertEqual(io_actions.active_schedulers(self.context(), "md5"), ["bfq"])

    def test_pending_pressure_is_read_from_proc(self) -> None:
        self.assertEqual(io_actions.current_psi(self.context()), 12.5)


class TestExclusions(IoCase):
    def refused(self, comm: str, cgroup: str, **kwargs: object) -> str:
        self.add_process(300, comm, start="300", cgroup=cgroup, ppid=1, **kwargs)
        with self.assertRaises(Exception) as context:
            io_actions.prepare_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)
        self.assertEqual(context.exception.kod, "cel-niedozwolony")
        return context.exception.komunikat

    def test_ssh_is_excluded(self) -> None:
        self.assertIn("SSH", self.refused("sshd", "/system.slice/ssh.service"))

    def test_docker_container_is_excluded(self) -> None:
        self.assertIn("Docker", self.refused("app", "/system.slice/docker-" + "b" * 64 + ".scope"))

    def test_docker_daemon_is_excluded(self) -> None:
        self.assertIn("Docker", self.refused("dockerd", "/system.slice/docker.service"))

    def test_databases_are_excluded(self) -> None:
        self.assertIn("baza danych", self.refused("postgres", "/system.slice/postgresql@16-main.service"))
        self.assertIn("baza danych", self.refused("valkey-server", "/system.slice/valkey.service"))

    def test_backup_agent_is_excluded(self) -> None:
        self.assertIn("kopii", self.refused("veeamagent", "/system.slice/veeamservice.service"))

    def test_critical_service_is_excluded(self) -> None:
        self.assertIn("krytyczn", self.refused("danaco-caddy", "/system.slice/danaco-caddy.service"))

    def test_own_service_is_excluded(self) -> None:
        self.assertIn("krytyczn", self.refused("python3", "/system.slice/danaco-diagnostic.service", cmdline="python3 -m danaco_diagnostic usluga"))

    def test_kernel_thread_and_init(self) -> None:
        self.add_process(300, "kworker", start="300", flags=io_actions.procesy.PF_KTHREAD, ppid=2)
        self.assertEqual(self.kod_bledu(io_actions.prepare_throttle, self.context(), self.u, io_actions.THROTTLE, self.target), "cel-niedozwolony")


class TestPrepareChangesNothing(IoCase):
    def test_prepare_through_action_flow(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, io_actions.THROTTLE, {"pid": 300}), "zle-zadanie")
        description = io_actions.prepare_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)
        self.assertEqual(self.changes, [])
        self.assertEqual(self.limits[UNIT], [])
        self.assertIn("psi_io_full10", " ".join(description.ostrzezenia))


class TestThrottleExecution(IoCase):
    def run_throttle(self) -> dict:
        return io_actions.execute_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)

    def test_cgroup_limit_is_set_and_previous_values_are_saved(self) -> None:
        self.limits[UNIT] = [["/dev/other", 1000000]]
        result = self.run_throttle()
        self.assertEqual(result["skutek"], "ok")
        self.assertEqual(self.changes, [["systemctl", "set-property", "--runtime", UNIT, f"IOWriteBandwidthMax={DEVICE} {50 << 20}"]])
        entry = RunStore(self.u).get(result["szczegoly"]["przebieg"])
        self.assertEqual(entry["dane"]["poprzednie_limity"], [["/dev/other", 1000000]])
        self.assertEqual(entry["dane"]["mechanizm"], "cgroup")
        self.assertTrue(any("psi_io_full10" in line for line in result["wiersze"]))

    def test_ionice_idle_is_set_and_previous_class_is_saved(self) -> None:
        self.set_scheduler("[bfq] none\n")
        result = self.run_throttle()
        self.assertEqual(result["skutek"], "ok")
        self.assertEqual(self.changes, [["ionice", "-c", "3", "-p", "300"]])
        entry = RunStore(self.u).get(result["szczegoly"]["przebieg"])
        self.assertEqual((entry["dane"]["poprzednia_klasa"], entry["dane"]["poprzedni_priorytet"]), ("best-effort", 4))

    def test_command_failure(self) -> None:
        self.set_scheduler("[bfq] none\n")
        self.ionice_fails = True
        self.assertEqual(self.kod_bledu(self.run_throttle), "blad-wykonania")

    def test_process_changed_since_prepare(self) -> None:
        self.add_process(300, "rsync", start="999", cgroup=f"/system.slice/{UNIT}", ppid=1)
        self.assertEqual(self.kod_bledu(self.run_throttle), "numer-przejety")


class TestThrottleVerification(IoCase):
    def verify(self):
        result = io_actions.execute_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)
        run = Przebieg(io_actions.THROTTLE, "danaco-nexus", self.target, 0.0, baza={"przebieg": result["szczegoly"]["przebieg"]})
        return run

    def test_passes_when_limit_set_and_pressure_below_threshold(self) -> None:
        run = self.verify()
        self.write(self.proc, "pressure/io", PSI_LOW)
        verdict = io_actions.verify_throttle(self.context(), run)
        self.assertTrue(verdict.passed)

    def test_fails_when_pressure_stays_high(self) -> None:
        run = self.verify()
        verdict = io_actions.verify_throttle(self.context(), run)
        self.assertFalse(verdict.passed)
        self.assertEqual([c.nazwa for c in verdict.checks if not c.ok], ["psi_io_full10"])

    def test_fails_when_limit_disappeared(self) -> None:
        run = self.verify()
        self.write(self.proc, "pressure/io", PSI_LOW)
        self.limits[UNIT] = []
        verdict = io_actions.verify_throttle(self.context(), run)
        self.assertFalse(verdict.passed)

    def test_finds_record_without_baseline(self) -> None:
        run = self.verify()
        run.baza = {}
        self.write(self.proc, "pressure/io", PSI_LOW)
        self.assertTrue(io_actions.verify_throttle(self.context(), run).passed)

    def test_baseline_has_run_id_and_pressure(self) -> None:
        run = self.verify()
        baseline = io_actions.baseline_throttle(self.context(), self.target)
        self.assertEqual(baseline["przebieg"], run.baza["przebieg"])
        self.assertEqual(baseline["psi_io_full10"], 12.5)

    def test_missing_record_fails(self) -> None:
        verdict = io_actions.verify_throttle(self.context(), Przebieg(io_actions.THROTTLE, "danaco-nexus", self.target, 0.0))
        self.assertFalse(verdict.passed)

    def test_ionice_verification(self) -> None:
        self.set_scheduler("[bfq] none\n")
        run = self.verify()
        self.write(self.proc, "pressure/io", PSI_LOW)
        self.assertTrue(io_actions.verify_throttle(self.context(), run).passed)
        self.ionice_state[300] = ("best-effort", 4)
        self.assertFalse(io_actions.verify_throttle(self.context(), run).passed)


class TestRestore(IoCase):
    def test_cgroup_restore_resets_and_reapplies_previous_limits(self) -> None:
        self.limits[UNIT] = [["/dev/other", 1000000]]
        run_id = io_actions.execute_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)["szczegoly"]["przebieg"]
        description = io_actions.prepare_restore(self.context(), self.u, io_actions.RESTORE, {"przebieg": run_id})
        self.assertEqual((description.ryzyko, description.odwracalne), ("niskie", "tak"))
        self.changes.clear()
        result = io_actions.execute_restore(self.context(), self.u, io_actions.RESTORE, {"przebieg": run_id})
        self.assertEqual(result["skutek"], "ok")
        self.assertEqual(self.limits[UNIT], [["/dev/other", 1000000]])
        self.assertEqual(self.changes[0][-1], "IOWriteBandwidthMax=")
        self.assertTrue(io_actions.verify_restore(self.context(), Przebieg(io_actions.RESTORE, "danaco-nexus", {"przebieg": run_id}, 0.0)).passed)
        with self.assertRaises(Exception) as context:
            io_actions.prepare_restore(self.context(), self.u, io_actions.RESTORE, {"przebieg": run_id})
        self.assertEqual(context.exception.kod, "cel-niedozwolony")

    def test_cgroup_restore_without_previous_limits_clears_limit(self) -> None:
        run_id = io_actions.execute_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)["szczegoly"]["przebieg"]
        io_actions.execute_restore(self.context(), self.u, io_actions.RESTORE, {"przebieg": run_id})
        self.assertEqual(self.limits[UNIT], [])

    def test_ionice_restore_brings_back_previous_class(self) -> None:
        self.set_scheduler("[bfq] none\n")
        run_id = io_actions.execute_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)["szczegoly"]["przebieg"]
        self.assertEqual(self.ionice_state[300], ("idle", None))
        result = io_actions.execute_restore(self.context(), self.u, io_actions.RESTORE, {"przebieg": run_id})
        self.assertEqual(result["skutek"], "ok")
        self.assertEqual(self.ionice_state[300], ("best-effort", 4))
        self.assertEqual(self.changes[-1], ["ionice", "-c", "2", "-n", "4", "-p", "300"])

    def test_ionice_class_none_is_restored_without_priority(self) -> None:
        self.set_scheduler("[bfq] none\n")
        self.ionice_state[300] = ("none", 0)
        run_id = io_actions.execute_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)["szczegoly"]["przebieg"]
        self.assertIsNone(RunStore(self.u).get(run_id)["dane"]["poprzedni_priorytet"])
        result = io_actions.execute_restore(self.context(), self.u, io_actions.RESTORE, {"przebieg": run_id})
        self.assertEqual((result["skutek"], self.changes[-1]), ("ok", ["ionice", "-c", "0", "-p", "300"]))

    def test_ionice_restore_refuses_when_process_is_gone(self) -> None:
        self.set_scheduler("[bfq] none\n")
        run_id = io_actions.execute_throttle(self.context(), self.u, io_actions.THROTTLE, self.target)["szczegoly"]["przebieg"]
        self.remove_process(300)
        self.assertEqual(self.kod_bledu(io_actions.prepare_restore, self.context(), self.u, io_actions.RESTORE, {"przebieg": run_id}), "proces-zakonczony")

    def test_unknown_run(self) -> None:
        self.assertEqual(self.kod_bledu(io_actions.prepare_restore, self.context(), self.u, io_actions.RESTORE, {"przebieg": "rar-20261021000000-abcdef"}), "cel-zmienil-sie")


class TestSelection(IoCase):
    def setUp(self) -> None:
        super().setUp()
        self.add_process(301, "ssh-agent", start="301", cgroup="/system.slice/ssh.service", ppid=1)
        self.add_process(302, "postgres", start="302", cgroup="/system.slice/postgresql.service", ppid=1)
        self.add_process(303, "quiet", start="303", cgroup="/system.slice/danaco-quiet.service", ppid=1)
        self.counters = {300: 1000, 301: 1000, 302: 1000, 303: 1000}
        for pid in self.counters:
            self.write_io(pid)

    def write_io(self, pid: int) -> None:
        self.write(self.proc, f"{pid}/io", f"rchar: 1\nwchar: 1\nwrite_bytes: {self.counters[pid]}\n")

    def sampled(self, deltas: dict[int, int]):
        def advance(_: float) -> None:
            for pid, delta in deltas.items():
                self.counters[pid] += delta
                self.write_io(pid)

        return mock.patch.object(io_actions, "sleep", side_effect=advance)

    def test_largest_eligible_writer_is_proposed(self) -> None:
        self.add_process(300, "rsync", start="300", cgroup=f"/system.slice/{UNIT}", ppid=1)
        with self.sampled({300: 100 << 20, 301: 900 << 20, 302: 800 << 20, 303: 1 << 20}):
            result = io_actions.select_io_writer(self.context(), {})
        chosen = result["wybrany"]
        self.assertEqual(chosen["pid"], 300)
        self.assertEqual(chosen["propozycja"]["akcja"], "io-throttle")
        self.assertEqual(chosen["propozycja"]["cel"], {"pid": 300, "start": "300", "limit_mib": 50, "urzadzenie": DEVICE})
        by_pid = {c["pid"]: c for c in result["kandydaci"]}
        self.assertIn("SSH", by_pid[301]["powod_braku_propozycji"])
        self.assertIn("baza danych", by_pid[302]["powod_braku_propozycji"])
        self.assertEqual(result["psi_io_full10"], 12.5)

    def test_limit_comes_from_parameter(self) -> None:
        with self.sampled({300: 10 << 20}):
            result = io_actions.select_io_writer(self.context(), {"limit_mib": 80})
        self.assertEqual(result["wybrany"]["propozycja"]["cel"], {"pid": 300, "start": "300", "limit_mib": 80, "urzadzenie": DEVICE})

    def test_unknown_device_gives_no_proposal(self) -> None:
        self.mount_source = None
        with self.sampled({300: 10 << 20}):
            result = io_actions.select_io_writer(self.context(), {})
        self.assertIsNone(result["wybrany"])
        self.assertIn("urządzenia", result["kandydaci"][0]["powod_braku_propozycji"])

    def test_no_writer_gives_no_proposal(self) -> None:
        with self.sampled({}):
            result = io_actions.select_io_writer(self.context(), None)
        self.assertEqual((result["kandydaci"], result["wybrany"]), ([], None))

    def test_selection_changes_nothing(self) -> None:
        with self.sampled({300: 5 << 20}):
            io_actions.select_io_writer(self.context(), {})
        self.assertEqual(self.changes, [])

    def test_bad_limit_parameter(self) -> None:
        self.assertEqual(self.kod_bledu(io_actions.select_io_writer, self.context(), {"limit_mib": 0}), "zle-zadanie")


if __name__ == "__main__":
    unittest.main()
