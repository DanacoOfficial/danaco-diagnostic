# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wspólna podstawa testów nowych napraw etapu 2: mock poleceń systemu (bez wykonywania na prawdziwym systemie), kontekst z katalogami próbnymi i zapis zmian."""
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Wspólna podstawa testów nowych akcji napraw: mock poleceń systemu (bez wykonywania na prawdziwym systemie), kontekst z katalogami próbnymi i zapis zmian."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.context import Kontekst

from .management_helpers import PodstawaZarzadzania

# Początek polecenia (po rozpakowaniu `systemd-run`), który zmienia system; testy przygotowania sprawdzają, że żadne takie nie padło.
MUTATING_PREFIXES = (
    ("veeamconfig", "job", "start"), ("install",), ("rmdir",), ("cp",), ("mv",), ("chattr",), ("ionice", "-c"), ("systemctl", "set-property"), ("systemctl", "daemon-reload"),
)


def is_mutating(argv: list[str]) -> bool:
    if any(tuple(argv[: len(prefix)]) == prefix for prefix in MUTATING_PREFIXES):
        return True
    if argv[:1] == ["/usr/local/sbin/danaco-disk-usage"] and "cleanup" in argv and "--dry-run" not in argv:
        return True
    return argv[:1] == ["/usr/local/sbin/danaco-config-deploy"] and "--deploy" in argv


def table(header: list[str], rows: list[list[str]]) -> str:
    """Tabela w kształcie `veeamconfig` (kolumny rozdzielone dwiema spacjami lub więcej)."""
    lines = ["  ".join(header)] + ["  ".join(row) for row in rows] + [f"Total amount: {len(rows)}"]
    return "\n".join(lines) + "\n"


class RepairCase(PodstawaZarzadzania):
    """Akcje z mockiem systemu: podklasa implementuje `simulate(argv)` (kod, wyjście) albo None; `self.changes` zbiera polecenia zmieniające system."""

    def setUp(self) -> None:
        super().setUp()
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.changes: list[list[str]] = []
        self.korzen.mkdir(parents=True, exist_ok=True)
        self.proc = self.katalog / "proc"
        self.sys = self.katalog / "sys"
        self.proc.mkdir(exist_ok=True)
        self.sys.mkdir(exist_ok=True)

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if is_mutating(argv):
            self.changes.append(argv)
        return self.simulate(argv)

    def simulate(self, argv: list[str]) -> tuple[int, str] | None:
        return None

    def context(self, **overrides: Any) -> Kontekst:
        values: dict[str, Any] = {"wykonawca": self.wykonawca, "korzen": self.korzen, "proc": self.proc, "sys": self.sys}
        values.update(overrides)
        return Kontekst(self.u, **values)

    def write(self, root: Path, relative: str, text: str = "", mode: int | None = None) -> Path:
        path = root / relative.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if mode is not None:
            path.chmod(mode)
        return path

    def prepare_only(self, action: str, target: dict[str, Any]) -> dict[str, Any]:
        """Przygotowanie przez zwykłą ścieżkę `Akcje.przygotuj` (token, opis, ryzyko, cofnięcie) i sprawdzenie, że niczego nie zmieniło."""
        before = len(self.changes)
        description = self.przygotuj(action, target)
        self.assertEqual(self.changes[before:], [], f"przygotowanie {action} wykonało polecenie zmieniające system")
        return description

    def execute(self, action: str, target: dict[str, Any]) -> dict[str, Any]:
        return self.wykonaj(self.przygotuj(action, target)["token"])


class ProcCase(RepairCase):
    """Podstawa z udawanym `/proc` (stat, status, cmdline, cgroup, smaps_rollup procesów, `btime`, `meminfo`) w katalogu próbnym."""

    def setUp(self) -> None:
        super().setUp()
        self.write(self.proc, "stat", "cpu 1 2 3\nbtime 1700000000\n")
        self.write(self.proc, "meminfo", "MemTotal:       16000000 kB\nMemAvailable:    2000000 kB\n")

    def add_process(self, pid: int, comm: str, state: str = "S", ppid: int = 1, start: str = "100", flags: int = 0, cgroup: str = "/user.slice", pss_kb: int = 1000,
                    cmdline: str | None = None, uid: int = 1000) -> Path:
        directory = self.proc / str(pid)
        directory.mkdir(exist_ok=True)
        fields = [state, str(ppid), "0", "0", "0", "0", str(flags), "0", "0", "0", "0", "5", "5", "0", "0", "20", "0", "1", "0", start] + ["0"] * 10
        (directory / "stat").write_text(f"{pid} ({comm}) " + " ".join(fields) + "\n", encoding="utf-8")
        (directory / "status").write_text(f"Name:\t{comm}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\nNSpid:\t{pid}\n", encoding="utf-8")
        (directory / "cmdline").write_bytes((cmdline if cmdline is not None else comm).replace(" ", "\0").encode() + b"\0")
        (directory / "cgroup").write_text(f"0::{cgroup}\n", encoding="utf-8")
        (directory / "smaps_rollup").write_text(f"Pss:   {pss_kb} kB\nSwapPss:   0 kB\n", encoding="utf-8")
        return directory

    def remove_process(self, pid: int) -> None:
        shutil.rmtree(self.proc / str(pid))
