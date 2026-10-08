"""Proces asystenta uruchamiany na koncie bez uprawnień administratora (przez `systemd-run`): startuje Claude Code w trybie
nieinteraktywnym i przekazuje jego strumień zdarzeń na standardowe wyjście.

Parametry to pierwszy wiersz standardowego wejścia, a token wybranego przez usługę konta Claude — drugi; nie ma ich w argumentach
polecenia, bo argumenty widać w dzienniku systemd i na liście procesów, a w parametrach jest treść rozmowy. Token trafia do
Claude Code przez potok (`CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR`), więc nie ma go także w zmiennych środowiska procesu.
Ten moduł nie wczytuje ustawień usługi — ma być uruchamialny przez konto, które ich nie czyta, i nie ma wglądu w katalog z tokenami.
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import IO, Any

KOD_BLAD_PARAMETROW = 4
MAKS_PARAMETROW_B = 256 * 1024
MAKS_TOKENU_B = 512
MAKS_BLEDU_B = 2000
ZNACZNIK = "danaco"

# Zmienne procesu Claude Code: bez automatycznych aktualizacji, pamięci, plików CLAUDE.md i wtyczek — asystent ma
# pracować wyłącznie według własnej instrukcji, a nie według instrukcji kont administracyjnych serwera.
ZMIENNE_CLAUDE = {
    "DISABLE_AUTOUPDATER": "1",
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
    "CLAUDE_CODE_DISABLE_POLICY_SKILLS": "1",
    "CLAUDE_CODE_DISABLE_FAST_MODE": "1",
    "CLAUDE_CODE_DISABLE_ADVISOR_TOOL": "1",
    "CLAUDE_CODE_DISABLE_ARTIFACT": "1",
    "CLAUDE_CODE_DISABLE_CRON": "1",
    "CLAUDE_CODE_STARTUP_FAILURE_RESULTS": "1",
    "CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS": "1",
    "CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "0",
    # Hook obowiązku opisu (konfiguracja zarządzana serwera) wymaga przeczytania opisu programu narzędziem MCP, którego asystent
    # nie ma. Bez katalogu programów hook niczego nie blokuje (tak opisuje to sam hook); zakres poleceń asystenta ogranicza
    # i tak lista dozwolonych poleceń odczytu, a nie ten hook.
    "DANACO_KATALOG": "/nieistnieje",
}
NARZEDZIA = "Read,Grep,Glob,Bash"
NARZEDZIA_ZAKAZANE = (
    "Write", "Edit", "MultiEdit", "NotebookEdit", "WebFetch", "WebSearch", "Task", "Agent", "Skill", "Workflow", "TodoWrite",
    "AskUserQuestion", "EnterPlanMode", "ExitPlanMode", "PowerShell", "Monitor",
)
# Polecenia powłoki dozwolone asystentowi: wyłącznie odczyt stanu systemu. Reszta jest odrzucana w trybie dontAsk.
POLECENIA_ODCZYTU = (
    "journalctl:*", "systemctl status:*", "systemctl show:*", "systemctl list-units:*", "systemctl list-timers:*", "systemctl is-active:*",
    "systemctl is-enabled:*", "systemctl is-failed:*", "df:*", "du:*", "free:*", "uptime:*", "uname:*", "ps:*", "ss:*", "ls:*", "stat:*",
    "wc:*", "head:*", "tail:*", "cat:*", "grep:*", "jq:*", "date:*", "hostname:*", "id:*", "lsblk:*", "findmnt:*", "ip addr:*",
    "ip route:*", "ip link:*",
)
NARZEDZIA_DOZWOLONE = ("Read", "Grep", "Glob", *(f"Bash({polecenie})" for polecenie in POLECENIA_ODCZYTU))


def katalogi_robocze(korzen: Path) -> dict[str, Path]:
    uklad = {"konfiguracja": korzen / "claude", "dom": korzen / "dom", "tmp": korzen / "tmp"}
    for katalog in uklad.values():
        katalog.mkdir(parents=True, exist_ok=True, mode=0o700)
    return uklad


def polecenie_claude(parametry: dict[str, Any]) -> list[str]:
    """Wiersz polecenia Claude Code; treść pytania idzie przez standardowe wejście, instrukcja i ustawienia przez pliki."""
    polecenie = [
        str(parametry["claude"]), "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
        "--model", str(parametry["model"]),
        "--system-prompt-file", str(parametry["instrukcja"]),
        "--settings", str(parametry["ustawienia"]),
        "--setting-sources", "",
        "--strict-mcp-config",
        "--tools", NARZEDZIA,
        "--allowed-tools", *NARZEDZIA_DOZWOLONE,
        "--disallowed-tools", *NARZEDZIA_ZAKAZANE,
        "--permission-mode", "dontAsk",
        "--permission-prompts", "none",
        "--max-turns", str(int(parametry["maks_krokow"])),
    ]
    if parametry.get("wysilek"):
        polecenie += ["--effort", str(parametry["wysilek"])]
    polecenie += ["--resume" if parametry.get("wznow") else "--session-id", str(parametry["sesja"])]
    return polecenie


def srodowisko_claude(katalogi: dict[str, Path], deskryptor: int) -> dict[str, str]:
    """Zmienne procesu Claude Code: tylko to, co potrzebne; katalog konfiguracji i dom są w katalogu roboczym asystenta."""
    srodowisko = {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "LANG": "pl_PL.UTF-8",
        "LC_ALL": "pl_PL.UTF-8",
        "HOME": str(katalogi["dom"]),
        "TMPDIR": str(katalogi["tmp"]),
        "CLAUDE_CONFIG_DIR": str(katalogi["konfiguracja"]),
        "CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR": str(deskryptor),
        "SYSTEMD_COLORS": "0",
        "SYSTEMD_PAGER": "",
        "NO_COLOR": "1",
        **ZMIENNE_CLAUDE,
    }
    return srodowisko


def zdarzenie(wyjscie: IO[str], **pola: Any) -> None:
    wyjscie.write(json.dumps({ZNACZNIK: pola.pop("rodzaj"), **pola}, ensure_ascii=False) + "\n")
    wyjscie.flush()


def uruchom(parametry: dict[str, Any], token: str, wyjscie: IO[str], uruchamiacz: Any = subprocess.Popen) -> int:
    """Uruchamia Claude Code z tokenem w potoku i przekazuje wiersze jego strumienia; zwraca kod wyjścia Claude Code."""
    katalogi = katalogi_robocze(Path(parametry["katalog_roboczy"]))
    odczyt, zapis = os.pipe()
    try:
        # Token mieści się w buforze potoku, więc zapis nie czeka na czytelnika.
        os.write(zapis, (token + "\n").encode("utf-8"))
    finally:
        os.close(zapis)
    try:
        proces = uruchamiacz(
            polecenie_claude(parametry), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
            env=srodowisko_claude(katalogi, odczyt), cwd=katalogi["dom"], pass_fds=(odczyt,), close_fds=True,
        )
    except OSError as blad:
        zdarzenie(wyjscie, rodzaj="nie-uruchomiono", opis=blad.strerror or "błąd uruchomienia")
        return KOD_BLAD_PARAMETROW
    finally:
        os.close(odczyt)
    bledy: list[str] = []
    czytnik_bledow = threading.Thread(target=lambda: bledy.append(proces.stderr.read(MAKS_BLEDU_B)), daemon=True)
    czytnik_bledow.start()
    try:
        proces.stdin.write(str(parametry["prompt"]))
        proces.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    for wiersz in proces.stdout:
        wyjscie.write(wiersz if wiersz.endswith("\n") else wiersz + "\n")
        wyjscie.flush()
    kod = proces.wait()
    czytnik_bledow.join(5)
    if bledy and bledy[0].strip():
        zdarzenie(wyjscie, rodzaj="stderr", tekst=bledy[0].strip()[:MAKS_BLEDU_B])
    return kod


def main(wejscie: IO[bytes] | None = None, wyjscie: IO[str] | None = None) -> int:
    """Wejście polecenia `danaco-diagnostic asystent -`: parametry w pierwszym wierszu standardowego wejścia, token w drugim."""
    wejscie = wejscie or sys.stdin.buffer
    wyjscie = wyjscie or sys.stdout
    try:
        parametry = json.loads(wejscie.readline(MAKS_PARAMETROW_B))
        token = wejscie.readline(MAKS_TOKENU_B).decode("utf-8").strip()
        if not isinstance(parametry, dict) or not token:
            raise ValueError("brak parametrów albo tokenu")
        for pole in ("katalog_roboczy", "claude", "model", "instrukcja", "ustawienia", "sesja", "maks_krokow", "prompt"):
            if pole not in parametry:
                raise KeyError(pole)
    except (ValueError, KeyError, TypeError):
        zdarzenie(wyjscie, rodzaj="parametry-niepoprawne")
        return KOD_BLAD_PARAMETROW
    return uruchom(parametry, token, wyjscie)
