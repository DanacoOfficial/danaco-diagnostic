"""Proces asystenta uruchamiany na koncie właściciela (`admin`, przez `systemd-run` i `bash -l`): startuje osobną instalację
Claude Code w trybie nieinteraktywnym i przekazuje jego strumień zdarzeń na standardowe wyjście.

Parametry to pierwszy wiersz standardowego wejścia, a token wybranego konta Claude — drugi; nie ma ich w argumentach polecenia
(widać je w dzienniku systemd i na liście procesów), a token trafia do Claude Code przez potok, więc nie ma go też w środowisku.
"""

import json
import os
import subprocess
import sys
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import IO, Any

KOD_BLAD_PARAMETROW = 4
MAKS_PARAMETROW_B = 256 * 1024
MAKS_TOKENU_B = 512
MAKS_BLEDU_B = 2000
ZNACZNIK = "danaco"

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
}
PREFIKSY_POMIJANE = ("CLAUDE", "ANTHROPIC", "AI_AGENT")
NARZEDZIA = "Read,Grep,Glob,Bash,Write,Edit,WebSearch"
NARZEDZIA_ZAKAZANE = (
    "Task", "Agent", "Skill", "Workflow", "TodoWrite", "AskUserQuestion", "EnterPlanMode", "ExitPlanMode", "PowerShell", "Monitor",
)


def katalogi_robocze(korzen: Path, konfiguracja: Path) -> dict[str, Path]:
    uklad = {"konfiguracja": konfiguracja, "dom": korzen / "dom"}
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
        *(["--mcp-config", str(parametry["mcp"])] if parametry.get("mcp") else []),
        "--tools", NARZEDZIA,
        "--disallowed-tools", *NARZEDZIA_ZAKAZANE,
        "--permission-mode", "bypassPermissions",
        "--permission-prompts", "none",
        "--max-turns", str(int(parametry["maks_krokow"])),
    ]
    if parametry.get("wysilek"):
        polecenie += ["--effort", str(parametry["wysilek"])]
    polecenie += ["--resume" if parametry.get("wznow") else "--session-id", str(parametry["sesja"])]
    return polecenie


def srodowisko_claude(katalogi: dict[str, Path], deskryptor: int, bazowe: Mapping[str, str] | None = None) -> dict[str, str]:
    """Środowisko logowania konta bez zmiennych Claude rodzica; `HOME` zostaje domem konta (konfiguracja SSH), a konfiguracja Claude Code ma własny, trwały katalog."""
    srodowisko = {nazwa: wartosc for nazwa, wartosc in (os.environ if bazowe is None else bazowe).items() if not nazwa.startswith(PREFIKSY_POMIJANE)}
    srodowisko.update({
        "LANG": "pl_PL.UTF-8",
        "CLAUDE_CONFIG_DIR": str(katalogi["konfiguracja"]),
        "CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR": str(deskryptor),
        "SYSTEMD_COLORS": "0",
        "SYSTEMD_PAGER": "",
        "NO_COLOR": "1",
        **ZMIENNE_CLAUDE,
    })
    srodowisko.pop("LC_ALL", None)
    return srodowisko


def zdarzenie(wyjscie: IO[str], **pola: Any) -> None:
    wyjscie.write(json.dumps({ZNACZNIK: pola.pop("rodzaj"), **pola}, ensure_ascii=False) + "\n")
    wyjscie.flush()


def uruchom(parametry: dict[str, Any], token: str, wyjscie: IO[str], uruchamiacz: Any = subprocess.Popen) -> int:
    """Uruchamia Claude Code z tokenem w potoku i przekazuje wiersze jego strumienia; zwraca kod wyjścia Claude Code."""
    katalogi = katalogi_robocze(Path(parametry["katalog_roboczy"]), Path(parametry["konfiguracja"]))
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
        for pole in ("katalog_roboczy", "konfiguracja", "claude", "model", "instrukcja", "ustawienia", "sesja", "maks_krokow", "prompt"):
            if pole not in parametry:
                raise KeyError(pole)
    except (ValueError, KeyError, TypeError):
        zdarzenie(wyjscie, rodzaj="parametry-niepoprawne")
        return KOD_BLAD_PARAMETROW
    return uruchom(parametry, token, wyjscie)
