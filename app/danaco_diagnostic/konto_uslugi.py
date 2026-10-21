"""Tryb konta usługi (W11 warunek 5, plan P6.5): usługa działa na koncie `danaco-diagnostic-service`, nie jako root.

W tym trybie panel nie zmienia konta procesów sam (bez CAP_SETUID): asystent startuje na koncie miejsca przez sudo i nakładkę usług
Code CLI (`sudoers.d/danaco-diagnostic-service`, pomocnik `danaco-session-namespace` zawęża miejsce do `danaco-official/asystent`),
a ssh do sąsiada działa na koncie usługi z konfiguracją `/etc/danaco/diagnostic/ssh_config` (klucz `danaco-agent`). Jako root
(dotychczasowa jednostka) program działa jak dotąd — tryb rozstrzyga nazwa konta procesu, więc testy na innych kontach go nie włączają.
"""

import os
import pwd
import subprocess
from pathlib import Path

KONTO_USLUGI = "danaco-diagnostic-service"
KONFIGURACJA_SSH_USLUGI = Path("/etc/danaco/diagnostic/ssh_config")
NAKLADKA_USLUG = "claude-z-miejsca-produkcja"
# Nazwa zmiennej z `env_keep` reguły sudoers `danaco-diagnostic-service` i z programu uruchamiającego miejsca (danaco-config, po zmianie nazw).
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
    """`sudo -n -u <konto> <magazyn>/bin/claude-z-miejsca-produkcja <argumenty>` — jedyna droga asystenta w trybie konta usługi.

    Miejsce, token i katalog konfiguracji idą zmiennymi z `env_keep` reguły sudoers (nie argumentami: te widać na liście procesów)."""
    return ["sudo", "-n", "-u", konto, "--", str(magazyn / "bin" / NAKLADKA_USLUG), *argumenty]


def udostepnij(sciezka: Path, konto: str, katalog: bool, uruchom=subprocess.run) -> bool:
    """ACL dla konta asystenta na katalogu albo pliku usługi (właściciel ustawia ACL bez roota): katalog `rwx` z ACL domyślnym,
    żeby pliki zakładane przez usługę i przez asystenta były dostępne dla obu; plik — odczyt. Zwraca, czy `setfacl` się udał."""
    wpisy = f"u:{konto}:rwx,d:u:{konto}:rwx,d:u:{konto_procesu()}:rwx" if katalog else f"u:{konto}:r"
    try:
        wynik = uruchom(["setfacl", "-m", wpisy, "--", str(sciezka)], capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return wynik.returncode == 0


def srodowisko_nakladki(bazowe: dict[str, str], miejsce: str, token: str, konfiguracja: str) -> dict[str, str]:
    srodowisko = dict(bazowe)
    srodowisko.update({ZMIENNA_MIEJSCA_USLUGI: miejsce, ZMIENNA_TOKENU: token, ZMIENNA_KATALOGU_KONFIGURACJI: konfiguracja})
    return srodowisko
