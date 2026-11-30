# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Testy napraw procesów: `zombie-reap` (SIGCHLD do rodzica przez pidfd) i `memory-consumer-select` (wybór procesu przy braku pamięci, tylko odczyt)."""

from __future__ import annotations

import os
import signal
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from danaco_diagnostic import actions, management_reads
from danaco_diagnostic import repair_actions_process as process_actions
from danaco_diagnostic.processes import StanProcesow
from danaco_diagnostic.repair_actions_common import Przebieg

from .repair_actions_helpers import ProcCase

PARENT_START = "5000"
ZOMBIE_START = "9000"


class ZombieCase(ProcCase):
    def setUp(self) -> None:
        super().setUp()
        self.add_process(1, "systemd", cgroup="/init.scope")
        self.add_process(100, "danaco-agents", ppid=1, start=PARENT_START, cgroup="/user.slice/session-1.scope", cmdline="python3 danaco-agents.py")
        self.add_process(200, "python3", state="Z", ppid=100, start=ZOMBIE_START)
        self.target = {"pid": 200, "rodzic_pid": 100, "rodzic_start": PARENT_START}
        self.signals: list[tuple[int, int]] = []
        self.zombie_disappears = True
        self.fd = os.open(os.devnull, os.O_RDONLY)
        patches = [
            mock.patch.object(process_actions.os, "pidfd_open", side_effect=self.open_handle),
            mock.patch.object(process_actions.signal, "pidfd_send_signal", side_effect=self.send_signal),
            mock.patch.object(process_actions, "sleep"),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def open_handle(self, pid: int) -> int:
        return os.dup(self.fd)

    def send_signal(self, handle: int, number: int) -> None:
        self.signals.append((handle, number))
        if self.zombie_disappears:
            self.remove_process(200)

    def tearDown(self) -> None:
        os.close(self.fd)
        super().tearDown()

    def kontekst(self):
        return self.context(wykonawca=self.wykonawca)


class TestZombieValidation(ZombieCase):
    def test_good_and_bad_targets(self) -> None:
        self.assertEqual(process_actions.validate_target(process_actions.REAP, self.target), self.target)
        for bad in ({}, None, {"pid": 0, "rodzic_pid": 1, "rodzic_start": "1"}, {"pid": 2, "rodzic_pid": 1, "rodzic_start": "x"}, {"pid": True, "rodzic_pid": 1, "rodzic_start": "1"},
                    {**self.target, "x": 1}, {"pid": 2, "rodzic_pid": 5_000_000, "rodzic_start": "1"}):
            with self.subTest(bad=bad):
                self.assertEqual(self.kod_bledu(process_actions.validate_target, process_actions.REAP, bad), "zle-zadanie")


class TestZombiePrepare(ZombieCase):
    def test_prepare_sends_nothing_and_describes_parent(self) -> None:
        description = process_actions.prepare(self.kontekst(), self.u, process_actions.REAP, self.target)
        self.assertEqual((description.ryzyko, description.odwracalne), ("niskie", "nie"))
        self.assertIn("danaco-agents", description.opis)
        self.assertEqual(self.signals, [])
        self.assertTrue(os.path.exists(self.proc / "200"))
        self.assertIn("10 sekund", " ".join(description.ostrzezenia))

    def test_refuses_when_process_is_not_a_zombie(self) -> None:
        self.add_process(200, "python3", state="S", ppid=100, start=ZOMBIE_START)
        self.assertEqual(self.kod_bledu(process_actions.prepare, self.kontekst(), self.u, process_actions.REAP, self.target), "cel-zmienil-sie")

    def test_refuses_when_zombie_has_another_parent(self) -> None:
        self.add_process(200, "python3", state="Z", ppid=1, start=ZOMBIE_START)
        self.assertEqual(self.kod_bledu(process_actions.prepare, self.kontekst(), self.u, process_actions.REAP, self.target), "cel-zmienil-sie")

    def test_zombie_already_gone(self) -> None:
        self.remove_process(200)
        self.assertEqual(self.kod_bledu(process_actions.prepare, self.kontekst(), self.u, process_actions.REAP, self.target), "proces-zakonczony")

    def test_parent_pid_reused(self) -> None:
        self.add_process(100, "inny", ppid=1, start="7777")
        self.assertEqual(self.kod_bledu(process_actions.prepare, self.kontekst(), self.u, process_actions.REAP, self.target), "numer-przejety")

    def test_refuses_init_as_parent(self) -> None:
        self.add_process(200, "python3", state="Z", ppid=1, start=ZOMBIE_START)
        target = {"pid": 200, "rodzic_pid": 1, "rodzic_start": "100"}
        self.add_process(1, "systemd", start="100", cgroup="/init.scope")
        self.assertEqual(self.kod_bledu(process_actions.prepare, self.kontekst(), self.u, process_actions.REAP, target), "cel-niedozwolony")

    def test_refuses_kernel_thread_parent(self) -> None:
        self.add_process(100, "kworker", ppid=2, start=PARENT_START, flags=process_actions.KERNEL_THREAD_FLAG)
        self.assertEqual(self.kod_bledu(process_actions.prepare, self.kontekst(), self.u, process_actions.REAP, self.target), "cel-niedozwolony")

    def test_refuses_own_process_as_parent(self) -> None:
        self.add_process(os.getpid(), "danaco-diagnostic", ppid=1, start=PARENT_START)
        self.add_process(200, "python3", state="Z", ppid=os.getpid(), start=ZOMBIE_START)
        target = {"pid": 200, "rodzic_pid": os.getpid(), "rodzic_start": PARENT_START}
        self.assertEqual(self.kod_bledu(process_actions.prepare, self.kontekst(), self.u, process_actions.REAP, target), "cel-niedozwolony")


class TestZombieExecute(ZombieCase):
    def test_signals_parent_through_pidfd_and_zombie_disappears(self) -> None:
        result = process_actions.execute(self.kontekst(), self.u, process_actions.REAP, self.target)
        self.assertEqual(result["skutek"], "ok")
        self.assertEqual([number for _, number in self.signals], [signal.SIGCHLD])
        self.assertIn("zombie na liście procesów", result["wiersze"][0])
        self.assertEqual(result["szczegoly"]["zombie"], 200)

    def test_parent_ignores_signal_gives_no_effect_and_proposes_parent_termination(self) -> None:
        self.zombie_disappears = False
        result = process_actions.execute(self.kontekst(), self.u, process_actions.REAP, self.target)
        self.assertEqual(result["skutek"], "brak")
        self.assertEqual(result["szczegoly"]["proponowana_naprawa"], "zakoncz-proces")
        self.assertEqual(result["szczegoly"]["proces_do_zakonczenia"], 100)

    def test_waits_up_to_ten_seconds(self) -> None:
        self.zombie_disappears = False
        with mock.patch.object(process_actions, "sleep") as pause:
            process_actions.execute(self.kontekst(), self.u, process_actions.REAP, self.target)
        self.assertEqual(pause.call_count, int(process_actions.WAIT_S / process_actions.POLL_S))

    def test_permission_error_is_an_execution_error(self) -> None:
        with mock.patch.object(process_actions.signal, "pidfd_send_signal", side_effect=PermissionError):
            self.assertEqual(self.kod_bledu(process_actions.execute, self.kontekst(), self.u, process_actions.REAP, self.target), "blad-wykonania")

    def test_parent_gone_before_signal(self) -> None:
        with mock.patch.object(process_actions.signal, "pidfd_send_signal", side_effect=ProcessLookupError):
            self.assertEqual(self.kod_bledu(process_actions.execute, self.kontekst(), self.u, process_actions.REAP, self.target), "proces-zakonczony")

    def test_pidfd_open_failure(self) -> None:
        with mock.patch.object(process_actions.os, "pidfd_open", side_effect=OSError):
            self.assertEqual(self.kod_bledu(process_actions.execute, self.kontekst(), self.u, process_actions.REAP, self.target), "proces-zakonczony")

    def test_action_flow_rejects_bad_target_before_preparing(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "zombie-reap", {"pid": 1}), "zle-zadanie")

    def test_verify_zombie_gone_and_still_present(self) -> None:
        run = Przebieg(process_actions.REAP, "danaco-nexus", self.target, 0.0)
        self.assertFalse(process_actions.verify(self.kontekst(), run).passed)
        self.remove_process(200)
        self.assertTrue(process_actions.verify(self.kontekst(), run).passed)

    def test_verify_reparented_zombie_counts_as_gone_from_this_parent(self) -> None:
        self.add_process(200, "python3", state="Z", ppid=1, start=ZOMBIE_START)
        run = Przebieg(process_actions.REAP, "danaco-nexus", self.target, 0.0)
        self.assertTrue(process_actions.verify(self.kontekst(), run).passed)


class MemoryCase(ProcCase):
    def setUp(self) -> None:
        super().setUp()
        self.add_process(1, "systemd", cgroup="/init.scope", pss_kb=10_000)
        self.now = datetime(2026, 10, 21, 18, 0, tzinfo=timezone.utc)
        self.k = self.context(teraz=self.now)

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)
        self.k.teraz = self.now

    def set_pss(self, pid: int, kib: int) -> None:
        (self.proc / str(pid) / "smaps_rollup").write_text(f"Pss:   {kib} kB\nSwapPss:   0 kB\n", encoding="utf-8")

    def mark(self, pid: int, start: str, reason: str) -> None:
        self.k.pamiec("procesy", StanProcesow).ostatnie_powody[(pid, start)] = {reason: f"powód {reason}"}


class TestMemorySelection(MemoryCase):
    def test_growing_service_is_chosen_and_restart_proposed(self) -> None:
        self.add_process(300, "analysis", start="300", cgroup="/system.slice/danaco-analysis.service", ppid=1, pss_kb=800_000)
        self.add_process(301, "bigproc", start="301", cgroup="/user.slice/session-3.scope", pss_kb=900_000)
        process_actions.select_memory_consumer(self.k)
        self.advance(180)
        self.set_pss(300, 1_200_000)
        result = process_actions.select_memory_consumer(self.k)
        chosen = result["wybrany"]
        self.assertEqual((chosen["pid"], chosen["rosnie"]), (300, True))
        self.assertEqual(chosen["propozycja"]["akcja"], "restart-uslugi")
        self.assertEqual(chosen["propozycja"]["cel"], {"jednostka": "danaco-analysis.service"})
        self.assertGreater(chosen["przyrost_b"], 300 << 20)
        self.assertIn("rośnie", result["podsumowanie"])

    def test_without_history_nothing_is_growing_and_largest_eligible_is_chosen(self) -> None:
        self.add_process(300, "analysis", start="300", cgroup="/system.slice/danaco-analysis.service", pss_kb=800_000)
        self.add_process(301, "forgotten", start="301", cgroup="/user.slice/session-3.scope", pss_kb=900_000)
        self.mark(301, "301", "zapomniany")
        result = process_actions.select_memory_consumer(self.k)
        self.assertFalse(any(c["rosnie"] for c in result["kandydaci"]))
        self.assertEqual(result["wybrany"]["pid"], 301)
        self.assertEqual(result["wybrany"]["propozycja"], {"akcja": "zakoncz-proces", "cel": {"pid": 301, "start": "301"}, "opis": "Zakończ proces forgotten (PID 301)", "ryzyko": "niskie"})

    def test_ordinary_user_process_gets_no_proposal(self) -> None:
        self.add_process(301, "compiler", start="301", cgroup="/user.slice/session-3.scope", pss_kb=900_000)
        result = process_actions.select_memory_consumer(self.k)
        self.assertIsNone(result["wybrany"])
        self.assertIn("wymaga decyzji", result["kandydaci"][0]["powod_braku_propozycji"])

    def test_critical_and_container_processes_are_not_proposed(self) -> None:
        self.add_process(400, "sshd", start="400", cgroup="/system.slice/ssh.service", ppid=1, pss_kb=2_000_000)
        self.add_process(401, "postgres", start="401", cgroup="/system.slice/docker-" + "a" * 64 + ".scope", pss_kb=3_000_000)
        self.add_process(402, "danaco-diagnostic", start="402", cgroup="/system.slice/danaco-diagnostic.service", ppid=1, pss_kb=1_500_000)
        result = process_actions.select_memory_consumer(self.k)
        self.assertIsNone(result["wybrany"])
        self.assertEqual(len(result["kandydaci"]), 3)
        self.assertTrue(all(c["propozycja"] is None and c["powod_braku_propozycji"] for c in result["kandydaci"]))

    def test_kernel_threads_zombies_and_small_processes_are_skipped(self) -> None:
        self.add_process(500, "kworker", start="500", flags=process_actions.KERNEL_THREAD_FLAG, ppid=2, pss_kb=2_000_000)
        self.add_process(501, "dead", state="Z", start="501", ppid=1, pss_kb=2_000_000)
        self.add_process(502, "tiny", start="502", pss_kb=1000)
        self.assertEqual(process_actions.select_memory_consumer(self.k)["kandydaci"], [])

    def test_does_not_change_anything(self) -> None:
        self.add_process(300, "analysis", start="300", cgroup="/system.slice/danaco-analysis.service", pss_kb=800_000)
        process_actions.select_memory_consumer(self.k)
        self.assertEqual(self.changes, [])
        self.assertTrue((self.proc / "300").exists())

    def test_parameters_are_validated(self) -> None:
        for bad in ({"min_mib": 0}, {"min_mib": "x"}, {"top": 99}, {"top": True}):
            with self.subTest(bad=bad):
                self.assertEqual(self.kod_bledu(process_actions.select_memory_consumer, self.k, bad), "zle-zadanie")

    def test_registered_as_read_only_report(self) -> None:
        self.assertIs(management_reads.ODCZYTY["memory-consumer-select"], process_actions.select_memory_consumer)
        self.assertNotIn("memory-consumer-select", actions.AKCJE)

    def test_release_checks_require_half_of_released_memory(self) -> None:
        base = {"pamiec_procesu_b": 1000 << 20, "dostepne_przed_b": 2_000_000 * 1024}
        self.write(self.proc, "meminfo", "MemTotal:       16000000 kB\nMemAvailable:    2600000 kB\n")
        self.assertTrue(process_actions.memory_release_checks(self.k, base)[0].ok)
        self.write(self.proc, "meminfo", "MemTotal:       16000000 kB\nMemAvailable:    2100000 kB\n")
        self.assertFalse(process_actions.memory_release_checks(self.k, base)[0].ok)
        self.write(self.proc, "meminfo", "MemTotal:       16000000 kB\n")
        self.assertFalse(process_actions.memory_release_checks(self.k, base)[0].ok)


if __name__ == "__main__":
    unittest.main()
