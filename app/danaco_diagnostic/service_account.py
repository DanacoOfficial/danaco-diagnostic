# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Tryb konta usługi (W11 warunek 5, plan P6.5): usługa działa na koncie `danaco-diagnostic-service`, nie jako root.
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Tryb konta usługi: usługa działa na koncie `danaco-diagnostic-service`, nie jako root.

Asystent startuje przez launcher Danaco Code CLI z profilem panelu; ssh do sąsiada działa na koncie usługi
z konfiguracją `config/ssh_config`. Tryb rozstrzyga nazwa konta procesu.
"""

import os
import pwd
import socket
import subprocess
from pathlib import Path

KONTO_USLUGI = "danaco-diagnostic-service"
KONFIGURACJA_SSH_USLUGI = Path("/") / socket.gethostname().split(".")[0] / "danaco-services/danaco-diagnostic/config/ssh_config"
NAKLADKA_USLUG = "claude-z-miejsca-produkcja"
LAUNCHER_NAME = "danaco-code-cli-launcher"
PROFILE_FLAG = "--profile"
ZMIENNA_MIEJSCA_USLUGI = "DANACO_PROFILE_SERVICE"
ZMIENNA_TOKENU = "CLAUDE_CODE_OAUTH_TOKEN"
ZMIENNA_KATALOGU_KONFIGURACJI = "CLAUDE_CONFIG_DIR"


def konto_procesu() -> str:
    try:
        return pwd.getpwuid(os.geteuid()).pw_name
    except KeyError:
        return str(os.geteuid())


def tryb_konta_uslugi() -> bool:
    return konto_procesu() == KONTO_USLUGI


def polecenie_nakladki(magazyn: Path, konto: str, argumenty: list[str]) -> list[str]:
    """Wiersz procesu asystenta: argumenty `--profile …` idą do launchera z magazynu (sudo i zmianę konta robi launcher),
    pozostałe dawną drogą `sudo -n -u <konto>` do programu `claude-z-miejsca-produkcja`."""
    if argumenty[:1] == [PROFILE_FLAG]:
        return [str(magazyn / "bin" / LAUNCHER_NAME), *argumenty]
    return ["sudo", "-n", "-u", konto, "--", str(magazyn / "bin" / NAKLADKA_USLUG), *argumenty]


def udostepnij(sciezka: Path, konto: str, katalog: bool, uruchom=subprocess.run) -> bool:
    """ACL konta asystenta na katalogu (`rwx` z ACL domyślnym dla obu kont) albo pliku usługi (odczyt); prawda, gdy `setfacl` się udał."""
    wpisy = f"u:{konto}:rwx,d:u:{konto}:rwx,d:u:{konto_procesu()}:rwx" if katalog else f"u:{konto}:r"
    try:
        wynik = uruchom(["setfacl", "-m", wpisy, "--", str(sciezka)], capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return wynik.returncode == 0


def srodowisko_nakladki(bazowe: dict[str, str], miejsce: str, token: str, konfiguracja: str, launcher: bool = False) -> dict[str, str]:
    """Środowisko procesu asystenta; launcher składa środowisko Code CLI sam i dostaje wyłącznie zmienne bazowe."""
    srodowisko = dict(bazowe)
    if launcher:
        return srodowisko
    srodowisko.update({ZMIENNA_MIEJSCA_USLUGI: miejsce, ZMIENNA_TOKENU: token, ZMIENNA_KATALOGU_KONFIGURACJI: konfiguracja})
    return srodowisko
