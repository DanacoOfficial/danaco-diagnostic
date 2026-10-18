"""Proces asystenta uruchamiany na koncie miejsca Code CLI (przez `systemd-run` i `bash -l`): startuje Code CLI w trybie nieinteraktywnym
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
# Język procesu asystenta (jednostka `systemd-run` usługi i środowisko Code CLI); jedyna definicja, `asystent` ją importuje.
JEZYK_ASYSTENTA = "pl_PL.UTF-8"

# Program, argumenty i zmienne Code CLI składa usługa z polecenia miejsca (`danaco-code-cli command danaco-official/asystent`);
# tu dochodzą tylko zmienne zależne od uruchomienia: deskryptor tokenu, język i wyłączenie kolorów.
PREFIKSY_POMIJANE = ("CLAUDE", "ANTHROPIC", "AI_AGENT")
# `tresc` to pytanie właściciela z kontekstem ekranu i skrótem stanu (treść dla modelu); idzie standardowym wejściem Code CLI.
POLA_PARAMETROW = ("katalog_roboczy", "konfiguracja", "program", "argumenty", "zmienne", "tresc")


def katalogi_robocze(korzen: Path, konfiguracja: Path) -> dict[str, Path]:
    """Katalog konfiguracji Code CLI i katalog pracy Code CLI (`cwd` procesu; `HOME` zostaje domem konta). Na dysku katalog pracy nazywa się
    nadal `dom`: pod tą ścieżką Code CLI zapisał sesje wcześniejszych rozmów, a zmiana nazwy to zmiana układu plików danych."""
    uklad = {"konfiguracja": konfiguracja, "katalog_pracy_cli": korzen / "dom"}
    for katalog in uklad.values():
        katalog.mkdir(parents=True, exist_ok=True, mode=0o700)
    return uklad


def polecenie_claude(parametry: dict[str, Any]) -> list[str]:
    """Wiersz polecenia Code CLI złożony przez usługę z polecenia miejsca; treść pytania idzie standardowym wejściem."""
    return [str(parametry["program"]), *(str(a) for a in parametry["argumenty"])]


def srodowisko_claude(deskryptor: int, zmienne: Mapping[str, str], bazowe: Mapping[str, str] | None = None) -> dict[str, str]:
    """Środowisko logowania konta bez zmiennych Claude rodzica, zmienne miejsca (z katalogiem konfiguracji `CLAUDE_CONFIG_DIR`) i zmienne uruchomienia.

    `HOME` zostaje domem konta (konfiguracja SSH); konfiguracja Code CLI ma własny, trwały katalog."""
    srodowisko = {nazwa: wartosc for nazwa, wartosc in (os.environ if bazowe is None else bazowe).items() if not nazwa.startswith(PREFIKSY_POMIJANE)}
    srodowisko.update(zmienne)
    srodowisko.update({
        "LANG": JEZYK_ASYSTENTA,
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


def _czytaj_bledy(strumien: IO[str], bledy: list[str]) -> None:
    """Początek stderr Code CLI do raportu; reszta jest czytana i odrzucana, bo zapełniony potok (64 KiB) zatrzymałby proces w zapisie."""
    bledy.append(strumien.read(MAKS_BLEDU_B))
    while strumien.read(65536):
        pass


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
            env=srodowisko_claude(odczyt, {str(k): str(v) for k, v in parametry["zmienne"].items()}), cwd=katalogi["katalog_pracy_cli"], pass_fds=(odczyt,), close_fds=True,
        )
    except OSError as blad:
        zdarzenie(wyjscie, rodzaj="nie-uruchomiono", opis=blad.strerror or "błąd uruchomienia")
        return KOD_BLAD_PARAMETROW
    finally:
        os.close(odczyt)
    bledy: list[str] = []
    czytnik_bledow = threading.Thread(target=_czytaj_bledy, args=(proces.stderr, bledy), daemon=True)
    czytnik_bledow.start()
    try:
        proces.stdin.write(str(parametry["tresc"]))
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
        for pole in POLA_PARAMETROW:
            if pole not in parametry:
                raise KeyError(pole)
        if not isinstance(parametry["argumenty"], list) or not isinstance(parametry["zmienne"], dict):
            raise TypeError("argumenty albo zmienne w złej postaci")
    except (ValueError, KeyError, TypeError):
        zdarzenie(wyjscie, rodzaj="parametry-niepoprawne")
        return KOD_BLAD_PARAMETROW
    return uruchom(parametry, token, wyjscie)
