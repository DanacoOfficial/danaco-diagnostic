"""Proces asystenta uruchamiany na koncie z ustawień (przez `systemd-run` i `bash -l`): startuje Code CLI w trybie nieinteraktywnym
i przekazuje jego strumień zdarzeń na standardowe wyjście.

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

# Zmienne procesu Code CLI pochodzą z pliku `zmienne.txt` profilu asystenta (generator danaco-code-cli-config i nakładka asystenta);
# tu są tylko te, które zależą od uruchomienia: katalogi konfiguracji i projektu oraz deskryptor tokenu.
PREFIKSY_POMIJANE = ("CLAUDE", "ANTHROPIC", "AI_AGENT")
NAZWA_PROJEKTU_CLI = "asystent"
NARZEDZIA = "Read,Edit,Write,Glob,Grep,Bash,WebSearch,ToolSearch"


def zmienne_z_pliku(plik: Path) -> dict[str, str]:
    """Zmienne z wierszy `NAZWA=wartość` pliku `zmienne.txt`; wartości w nawiasach ostrych (`<…>`) to miejsca, które ustawia uruchomienie."""
    wynik = {}
    for wiersz in plik.read_text(encoding="utf-8").splitlines():
        nazwa, rowna, wartosc = wiersz.strip().partition("=")
        if rowna and nazwa and not wartosc.startswith("<"):
            wynik[nazwa] = wartosc
    return wynik


def katalogi_robocze(korzen: Path, konfiguracja: Path) -> dict[str, Path]:
    uklad = {"konfiguracja": konfiguracja, "dom": korzen / "dom"}
    for katalog in uklad.values():
        katalog.mkdir(parents=True, exist_ok=True, mode=0o700)
    return uklad


def polecenie_claude(parametry: dict[str, Any]) -> list[str]:
    """Wiersz polecenia Code CLI według profilu asystenta (`flagi.txt`); treść pytania idzie standardowym wejściem, instrukcja i ustawienia plikami."""
    polecenie = [
        str(parametry["claude"]), "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
        "--model", str(parametry["model"]),
        "--setting-sources", "",
        "--settings", str(parametry["ustawienia"]),
        "--tools", NARZEDZIA,
        "--permission-mode", "bypassPermissions",
        "--permission-prompts", "none",
        "--disable-slash-commands",
        "--system-prompt-file", str(parametry["instrukcja"]),
        "--system-prompt-snapshot", "off",
        "--max-turns", str(int(parametry["maks_krokow"])),
    ]
    if parametry.get("mcp"):
        polecenie += ["--mcp-config", str(parametry["mcp"])]
    polecenie.append("--strict-mcp-config")
    if parametry.get("wysilek"):
        polecenie += ["--effort", str(parametry["wysilek"])]
    polecenie += ["--resume" if parametry.get("wznow") else "--session-id", str(parametry["sesja"])]
    return polecenie


def srodowisko_claude(katalogi: dict[str, Path], deskryptor: int, zmienne: Mapping[str, str], bazowe: Mapping[str, str] | None = None) -> dict[str, str]:
    """Środowisko logowania konta bez zmiennych Claude rodzica, zmienne profilu asystenta i zmienne uruchomienia.

    `HOME` zostaje domem konta (konfiguracja SSH); konfiguracja Code CLI ma własny, trwały katalog (`CLAUDE_CONFIG_DIR` z `CLAUDE_CODE_PROJECT_DIR_NAME`)."""
    srodowisko = {nazwa: wartosc for nazwa, wartosc in (os.environ if bazowe is None else bazowe).items() if not nazwa.startswith(PREFIKSY_POMIJANE)}
    srodowisko.update(zmienne)
    srodowisko.update({
        "LANG": "pl_PL.UTF-8",
        "CLAUDE_CONFIG_DIR": str(katalogi["konfiguracja"]),
        "CLAUDE_CODE_PROJECT_DIR_NAME": NAZWA_PROJEKTU_CLI,
        "CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR": str(deskryptor),
        "SYSTEMD_COLORS": "0",
        "SYSTEMD_PAGER": "",
        "NO_COLOR": "1",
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
            env=srodowisko_claude(katalogi, odczyt, zmienne_z_pliku(Path(parametry["zmienne"]))), cwd=katalogi["dom"], pass_fds=(odczyt,), close_fds=True,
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
        for pole in ("katalog_roboczy", "konfiguracja", "claude", "model", "instrukcja", "ustawienia", "zmienne", "sesja", "maks_krokow", "prompt"):
            if pole not in parametry:
                raise KeyError(pole)
    except (ValueError, KeyError, TypeError):
        zdarzenie(wyjscie, rodzaj="parametry-niepoprawne")
        return KOD_BLAD_PARAMETROW
    return uruchom(parametry, token, wyjscie)
