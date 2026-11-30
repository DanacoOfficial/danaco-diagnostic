# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Uruchamianie git na lokalnych klonach jako ich właściciel (strona „Git”).

Usługa panelu działa jako root, a klony robocze należą do konta `danaco-official`. Wszystkie polecenia idą więc przez
`sudo -n -u <właściciel> env … git -C <klon> …` (gdy właścicielem jest konto bieżącego procesu, np. w testach — bezpośrednio). Git dostaje jawną
konfigurację z wiersza poleceń: bez haków, monitora systemu plików, pagera i podpisów, z `safe.directory=*` (klon należy do innego konta niż proces),
bez plików konfiguracji użytkownika i systemu oraz bez pytań o hasło. Klucz SSH GitHuba (sekret serwera) trafia wyłącznie do zmiennej
`GIT_SSH_COMMAND` polecenia sieciowego; jego ścieżka nie występuje w komunikatach błędów ani w odpowiedziach API.
"""

from __future__ import annotations

import os
import pwd
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .git_settings import GitSettings

PROGRAM_PATH = "/usr/local/bin:/usr/bin:/bin"
DEFAULT_TIMEOUT_S = 30.0
NETWORK_TIMEOUT_S = 120.0
MAX_ERROR = 600
SSH_URL = re.compile(r"^(?:ssh://(?:[^@/]+@)?[^/:]+(?::\d+)?/|[A-Za-z0-9._-]+@[A-Za-z0-9.-]+:)(?P<path>.+)$")


class GitError(Exception):
    """Błąd operacji git z kodem (dla API) i komunikatem po polsku."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Result:
    code: int
    out: bytes
    err: bytes

    @property
    def text(self) -> str:
        return self.out.decode("utf-8", errors="replace")

    @property
    def error_text(self) -> str:
        return self.err.decode("utf-8", errors="replace").strip()[:MAX_ERROR]


def repo_name_from_url(url: str) -> str | None:
    """Nazwa repozytorium z adresu SSH (`git@github.com:Org/nazwa.git`); `None` dla adresów lokalnych i HTTP."""
    match = SSH_URL.match(url.strip())
    if match is None:
        return None
    last = match.group("path").rstrip("/").rsplit("/", 1)[-1]
    last = last[:-4] if last.endswith(".git") else last
    return last if re.fullmatch(r"[A-Za-z0-9._-]{1,100}", last) else None


class Runner:
    """Wykonawca poleceń git dla jednego serwera; `run` i `euid` można podmienić w testach."""

    def __init__(self, settings: GitSettings, server: str, run: Callable[..., subprocess.CompletedProcess[bytes]] = subprocess.run,
                 euid: Callable[[], int] = os.geteuid) -> None:
        self.settings = settings
        self.server = server
        self._run = run
        self._euid = euid

    # --- wspólne ------------------------------------------------------------------------------------------------

    def _owner_uid(self) -> int:
        try:
            return pwd.getpwnam(self.settings.owner).pw_uid
        except KeyError as error:
            raise GitError("wlasciciel-nieznany", f"Na tym serwerze nie ma konta {self.settings.owner}, którego używają klony robocze.") from error

    def ssh_key(self, url: str) -> Path | None:
        """Klucz SSH repozytorium z katalogu sekretów (tylko dla adresów SSH); `GitError`, gdy klucza brak."""
        name = repo_name_from_url(url)
        if name is None:
            return None
        key = self.settings.ssh_key_dir / (self.settings.key_prefix_for(self.server) + name)
        if not key.is_file():
            raise GitError("klucz-brak", f"Brak klucza SSH dla repozytorium {name} w sekretach tego serwera, więc nie można połączyć się z GitHubem.")
        return key

    def command(self, root: str | Path, args: list[str], *, network_url: str | None = None) -> tuple[list[str], dict[str, str]]:
        env = {
            "PATH": PROGRAM_PATH, "LC_ALL": "C.UTF-8", "GIT_TERMINAL_PROMPT": "0", "GIT_EDITOR": "true", "GIT_PAGER": "cat",
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": "*",
        }
        if network_url is not None:
            key = self.ssh_key(network_url)
            if key is not None:
                env["GIT_SSH_COMMAND"] = f"ssh -i {key} -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes"
        git = ["git", "-C", str(root), "-c", "core.quotepath=off", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "core.pager=cat",
               "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", "-c", f"user.name={self.settings.author_name}",
               "-c", f"user.email={self.settings.author_email}", *args]
        if self._euid() == self._owner_uid():
            return git, env
        return ["sudo", "-n", "-u", self.settings.owner, "env", *(f"{k}={v}" for k, v in env.items()), *git], {"PATH": PROGRAM_PATH, "LC_ALL": "C.UTF-8"}

    def git(self, root: str | Path, args: list[str], *, input: bytes | None = None, timeout: float = DEFAULT_TIMEOUT_S, ok: tuple[int, ...] = (0,),
            network_url: str | None = None, read_only: bool = True) -> Result:
        """Polecenie git w klonie; kod wyjścia spoza `ok` to `GitError("git-blad")` z początkiem komunikatu git."""
        argv, env = self.command(root, args, network_url=network_url)
        if read_only:
            argv = self._with_env(argv, "GIT_OPTIONAL_LOCKS=0", env)
        stdin: dict[str, Any] = {"input": input} if input is not None else {"stdin": subprocess.DEVNULL}
        try:
            done = self._run(argv, capture_output=True, timeout=timeout, check=False, env=env, **stdin)
        except subprocess.TimeoutExpired as error:
            raise GitError("limit-czasu", f"Polecenie git {args[0]} trwało ponad {int(timeout)} s.") from error
        except FileNotFoundError as error:
            raise GitError("narzedzie-niedostepne", "Na tym serwerze nie ma programu git albo sudo.") from error
        except OSError as error:
            raise GitError("narzedzie-niedostepne", f"Nie udało się uruchomić git ({error.strerror}).") from error
        result = Result(done.returncode, done.stdout or b"", done.stderr or b"")
        if result.code not in ok:
            detail = result.error_text or result.text.strip()[:MAX_ERROR]
            raise GitError("git-blad", f"Polecenie git {args[0]} nie powiodło się: {detail}")
        return result

    def write_file(self, path: str | Path, data: bytes) -> None:
        """Zapis pliku jako właściciel klonu (`tee`; plik powstaje z jego prawami i jest czytelny dla agenta); `GitError`, gdy się nie uda."""
        argv = ["tee", str(path)]
        if self._euid() != self._owner_uid():
            argv = ["sudo", "-n", "-u", self.settings.owner, *argv]
        try:
            done = self._run(argv, input=data, capture_output=True, timeout=DEFAULT_TIMEOUT_S, check=False, env={"PATH": PROGRAM_PATH, "LC_ALL": "C.UTF-8"})
        except (OSError, subprocess.TimeoutExpired) as error:
            raise GitError("zapis-nieudany", f"Nie udało się zapisać pliku w klonie ({error}).") from error
        if done.returncode != 0:
            raise GitError("zapis-nieudany", "Nie udało się zapisać pliku w klonie: " + (done.stderr or b"").decode("utf-8", errors="replace").strip()[:MAX_ERROR])

    @staticmethod
    def _with_env(argv: list[str], assignment: str, env: dict[str, str]) -> list[str]:
        if argv[0] == "sudo":
            position = argv.index("env") + 1
            return [*argv[:position], assignment, *argv[position:]]
        env[assignment.split("=", 1)[0]] = assignment.split("=", 1)[1]
        return argv

    def text(self, root: str | Path, args: list[str], **options: Any) -> str:
        return self.git(root, args, **options).text.strip()
