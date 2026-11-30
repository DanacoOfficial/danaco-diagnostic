# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przenoszenie plików kopii konfiguracji drukarki między serwerem a komputerem biurowym przez SFTP (`sftp -b`).

Konto `backup_sftp_user` jest zamknięte w katalogu udziału kopii (chroot), pliki leżą w `backup_sftp_dir`. Klucz prywatny
podawany jest ścieżką, klucz hosta jest przypięty (`StrictHostKeyChecking=yes` z osobnym plikiem known_hosts).
"""

import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .printer_ews import PrinterError, PrinterUnavailable

SFTP_PROGRAM = "sftp"
CONNECT_TIMEOUT_S = 10
COMMAND_TIMEOUT_S = 180
SSH_FAILURE = 255
MAX_ERROR_TEXT = 300
REMOTE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
REMOTE_DIR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}(/[A-Za-z0-9][A-Za-z0-9_.-]{0,63}){0,3}$")
USER_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,31}$")
HOST_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.:-]{0,252}$")
Runner = Callable[..., subprocess.CompletedProcess]


class SftpError(PrinterError):
    code = "printer_sftp"


class SftpUnavailable(SftpError, PrinterUnavailable):
    pass


@dataclass(frozen=True)
class RemoteFile:
    name: str
    size: int


def validate_name(name: Any) -> str:
    """Sama nazwa pliku w katalogu kopii: bez separatorów ścieżki, bez kropki i myślnika na początku, bez `..`."""
    if not isinstance(name, str) or not REMOTE_NAME.match(name) or ".." in name:
        raise SftpError(f"Niedozwolona nazwa pliku kopii: {str(name)[:80]!r}.")
    return name


def _local_path(path: Path) -> str:
    text = str(path)
    if not path.is_absolute() or any(c in text for c in '"\n\r\\'):
        raise SftpError(f"Niedozwolona ścieżka lokalna pliku kopii: {text[:120]!r}.")
    return text


def _short(text: str) -> str:
    text = " ".join(line for line in text.splitlines() if line.strip() and not line.startswith("sftp>"))
    return text[:MAX_ERROR_TEXT]


class SftpClient:
    """Klient SFTP wsadowy: każda operacja to osobne uruchomienie `sftp -b -` bez powłoki."""

    def __init__(self, settings: Any, *, runner: Runner = subprocess.run, program: str = SFTP_PROGRAM,
                 timeout_s: float = COMMAND_TIMEOUT_S) -> None:
        self._settings = settings
        self._runner = runner
        self._program = program
        self._timeout_s = timeout_s

    def _target(self) -> str:
        user, host = str(self._settings.backup_sftp_user), str(self._settings.backup_sftp_host)
        if not USER_NAME.match(user) or not HOST_NAME.match(host):
            raise SftpError("Nieprawidłowe konto albo adres SFTP kopii w ustawieniach drukarki.")
        return f"{user}@{host}"

    def _remote_dir(self) -> str:
        directory = str(self._settings.backup_sftp_dir or "")
        if not REMOTE_DIR.match(directory) or ".." in directory:
            raise SftpError("Nieprawidłowy katalog SFTP kopii w ustawieniach drukarki.")
        return directory

    def _arguments(self) -> list[str]:
        return [
            self._program, "-b", "-", "-i", _local_path(Path(self._settings.backup_sftp_key)),
            "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={CONNECT_TIMEOUT_S}",
            "-o", "UserKnownHostsFile=" + _local_path(Path(self._settings.backup_sftp_known_hosts)),
            "-o", "GlobalKnownHostsFile=/dev/null", "-o", "StrictHostKeyChecking=yes", "-o", "LogLevel=ERROR",
            self._target(),
        ]

    def _run(self, batch: str, operation: str) -> str:
        arguments = self._arguments()
        try:
            result = self._runner(arguments, input=batch, capture_output=True, text=True, timeout=self._timeout_s,
                                  check=False, umask=0o077, env={**os.environ, "LC_ALL": "C"})
        except subprocess.TimeoutExpired as error:
            raise SftpUnavailable(f"SFTP: przekroczono czas operacji „{operation}” (komputer biurowy nie odpowiada).") from error
        except OSError as error:
            raise SftpError(f"Nie można uruchomić programu sftp: {error.strerror or error}.") from error
        if result.returncode == SSH_FAILURE:
            raise SftpUnavailable(f"Komputer biurowy niedostępny przez SFTP ({_short(result.stderr) or 'brak połączenia'}).")
        if result.returncode != 0:
            raise SftpError(f"SFTP: operacja „{operation}” nie powiodła się ({_short(result.stderr) or result.returncode}).")
        return result.stdout

    def _remote(self, name: str) -> str:
        return f'"{self._remote_dir()}/{validate_name(name)}"'

    def list(self) -> list[RemoteFile]:
        """Zwykłe pliki katalogu kopii o poprawnych nazwach (pozostałe są pomijane)."""
        output = self._run(f'ls -l "{self._remote_dir()}"\n', "lista")
        files = []
        for line in output.splitlines():
            parts = line.split(maxsplit=8)
            if len(parts) == 9 and parts[0].startswith("-") and parts[4].isdigit() and REMOTE_NAME.match(parts[8]):
                files.append(RemoteFile(parts[8], int(parts[4])))
        return files

    def download(self, name: str, local: Path) -> None:
        self._run(f'get {self._remote(name)} "{_local_path(local)}"\n', "pobranie")

    def upload(self, local: Path, name: str) -> None:
        self._run(f'put "{_local_path(local)}" {self._remote(name)}\n', "wysłanie")

    def remove(self, name: str) -> None:
        self._run(f"rm {self._remote(name)}\n", "usunięcie")
