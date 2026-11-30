# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Wiersz polecenia procesu asystenta z miejsca Code CLI (`danaco-code-cli command <projekt>/<miejsce>`).

Program, argumenty, zmienne środowiska i właściwości jednostki pochodzą z konfiguracji złożonej miejsca w `danaco-config`
(profil wzorcowy `asystent-aplikacji` z plikiem miejsca). Program diagnostyczny dokłada tylko to, co zależy od rozmowy: plik instrukcji
z okna ustawień, identyfikator sesji i katalog konfiguracji Claude Code. Instrukcja miejsca w sposobie `zastap` przychodzi jako
`--system-prompt-file`; wtedy instrukcja programu jest do niej dopisywana. Gdy polecenia miejsca nie da się pobrać, asystent nie
startuje: nie ma drugiej, zapasowej konfiguracji w programie.
"""

import json
import os
import re
import socket
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .context import SRODOWISKO_POLECEN
from .cleanup import maskuj_tekst

CZAS_POLECENIA_S = 20.0
MAKS_POWODU = 300
PREFIKS_BLEDU_CODE_CLI = "danaco-code-cli: "
ZMIENNA_KATALOGU_KONFIGURACJI = "CLAUDE_CONFIG_DIR"
ZMIENNA_PROJEKTU = "CLAUDE_CODE_PROJECT_DIR_NAME"
# Argumenty, które dokłada program; w poleceniu miejsca oznaczałyby drugie źródło instrukcji albo sesji.
ARGUMENTY_PROGRAMU = ("--system-prompt", "--append-system-prompt", "--session-id", "--resume", "--continue")
# Instrukcja miejsca złożona w sposobie `zastap`; program wyjmuje ją z argumentów i podaje sam przed swoją instrukcją.
ARGUMENT_INSTRUKCJI_MIEJSCA = "--system-prompt-file"
# Składanie ustawia RuntimeMaxSec jako limit odpowiedzi z profilu plus ten zapas na zakończenie procesu.
ZAPAS_JEDNOSTKI_S = 30
# Wartość może zawierać spacje (np. CapabilityBoundingSet=CAP_A CAP_B), ale nie nowy wiersz.
WZOR_WLASCIWOSCI = re.compile(r"[A-Z][A-Za-z]{1,63}=[^\n]*")
WZOR_MIEJSCA = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}/[a-z0-9][a-z0-9-]{0,62}$")
# Launcher Danaco Code CLI: profil asystenta panelu `code-cli/danaco-diagnostic-agent`. Konfigurację profilu podaje
# próba na sucho `--check <profil>` (JSON: konto, argumenty Code CLI), a proces startuje `launcher --profile <profil> -p …`;
# środowisko, konfigurację systemową, ustawienia i poświadczenie bramy składa launcher, nie panel.
LAUNCHER = Path("/") / socket.gethostname().split(".")[0] / "danaco-services/danaco-code-cli/bin/danaco-code-cli-launcher"
PROFILE_FLAG = "--profile"
CHECK_FLAG = "--check"


class BladMiejsca(Exception):
    """Konfiguracja miejsca jest niedostępna albo niepoprawna; `komunikat` jest dla użytkownika, `szczegol` dla dziennika."""

    def __init__(self, komunikat: str, szczegol: str) -> None:
        super().__init__(komunikat)
        self.komunikat = komunikat
        self.szczegol = szczegol


@dataclass(frozen=True)
class PolecenieMiejsca:
    miejsce: str
    program: str
    argumenty: tuple[str, ...]
    zmienne: tuple[tuple[str, str], ...]
    jednostka: tuple[str, ...]
    instrukcja: str | None = None
    # Profil launchera: `argumenty` to wywołanie launchera (`--profile <profil>`), a `profile_arguments` to argumenty Code CLI profilu
    # z próby na sucho — wyłącznie do odczytu modelu, wysiłku i limitu kroków.
    profile_arguments: tuple[str, ...] = ()
    launcher: bool = False

    def argument(self, nazwa: str) -> str | None:
        """Wartość flagi z argumentów (`--model x` daje `x`); `None`, gdy flagi nie ma."""
        zrodlo = self.profile_arguments if self.launcher else self.argumenty
        if nazwa not in zrodlo:
            return None
        indeks = zrodlo.index(nazwa) + 1
        return zrodlo[indeks] if indeks < len(zrodlo) else None

    def wlasciwosc(self, nazwa: str) -> str | None:
        for wpis in self.jednostka:
            klucz, _, wartosc = wpis.partition("=")
            if klucz == nazwa:
                return wartosc
        return None

    @property
    def model(self) -> str | None:
        return self.argument("--model")

    @property
    def wysilek(self) -> str | None:
        return self.argument("--effort")

    @property
    def maks_krokow(self) -> int | None:
        wartosc = self.argument("--max-turns")
        return int(wartosc) if wartosc and wartosc.isdigit() else None

    @property
    def konto(self) -> str | None:
        return self.wlasciwosc("User")

    @property
    def limit_czasu_s(self) -> int | None:
        """Limit odpowiedzi pilnowany przez usługę: `RuntimeMaxSec` jednostki bez zapasu, który dodaje składanie."""
        wartosc = self.wlasciwosc("RuntimeMaxSec")
        return max(int(wartosc) - ZAPAS_JEDNOSTKI_S, 0) if wartosc and wartosc.isdigit() else None

    @property
    def ustawienia(self) -> Path | None:
        """Plik ustawień Code CLI miejsca; profil launchera ma ustawienia w katalogu sesji, który powstaje dopiero przy starcie."""
        if self.launcher:
            return None
        wartosc = self.argument("--settings")
        return Path(wartosc) if wartosc else None

    @property
    def nazwa_projektu(self) -> str | None:
        return dict(self.zmienne).get(ZMIENNA_PROJEKTU)

    def zmienne_uruchomienia(self, katalog_konfiguracji: Path) -> dict[str, str]:
        """Zmienne procesu z wypełnionym katalogiem konfiguracji (w poleceniu miejsca to pole `<…>`, które ustawia uruchomienie)."""
        wynik = dict(self.zmienne)
        wynik[ZMIENNA_KATALOGU_KONFIGURACJI] = str(katalog_konfiguracji)
        return wynik


def _blad_danych(miejsce: str, opis: str) -> BladMiejsca:
    return BladMiejsca(f"Konfiguracja Code CLI asystenta (miejsce {miejsce}) jest niepoprawna: {opis}.", f"polecenie miejsca {miejsce}: {opis}")


def z_danych(dane: Any, miejsce: str) -> PolecenieMiejsca:
    """Sprawdza wynik `danaco-code-cli command` i zwraca go jako `PolecenieMiejsca`."""
    if not isinstance(dane, dict):
        raise _blad_danych(miejsce, "wynik nie jest obiektem JSON")
    program, argumenty, zmienne, jednostka = dane.get("program"), dane.get("argumenty"), dane.get("zmienne"), dane.get("jednostka")
    if not isinstance(program, str) or not os.path.isabs(program):
        raise _blad_danych(miejsce, "brak bezwzględnej ścieżki programu")
    if not isinstance(argumenty, list) or not all(isinstance(a, str) for a in argumenty):
        raise _blad_danych(miejsce, "argumenty nie są listą tekstów")
    if not isinstance(zmienne, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in zmienne.items()):
        raise _blad_danych(miejsce, "zmienne nie są słownikiem tekstów")
    if not isinstance(jednostka, list) or not all(isinstance(w, str) and WZOR_WLASCIWOSCI.fullmatch(w) for w in jednostka):
        raise _blad_danych(miejsce, "właściwości jednostki nie mają postaci Nazwa=wartość")
    sporne = sorted(set(argumenty) & set(ARGUMENTY_PROGRAMU))
    if sporne:
        raise _blad_danych(miejsce, f"argumenty {', '.join(sporne)} ustawia program diagnostyczny (instrukcją programu zarządza okno ustawień)")
    argumenty, instrukcja = _wyjmij_instrukcje(argumenty, miejsce)
    nieustawione = sorted(k for k, v in zmienne.items() if v.startswith("<") and k != ZMIENNA_KATALOGU_KONFIGURACJI)
    if nieustawione:
        raise _blad_danych(miejsce, f"zmienne bez wartości, których program nie ustawia: {', '.join(nieustawione)}")
    wynik = PolecenieMiejsca(miejsce, program, tuple(argumenty), tuple(sorted(zmienne.items())), tuple(jednostka), instrukcja)
    if not wynik.konto:
        raise _blad_danych(miejsce, "jednostka nie wskazuje konta (User=)")
    if not os.access(program, os.X_OK):
        raise BladMiejsca(f"Program Claude Code miejsca {miejsce} ({program}) nie istnieje albo nie jest wykonywalny.", f"polecenie miejsca {miejsce}: brak programu {program}")
    return wynik


def _wyjmij_instrukcje(argumenty: list[str], miejsce: str) -> tuple[list[str], str | None]:
    """Zdejmuje z argumentów `--system-prompt-file <ścieżka>` miejsca; plik czyta Code CLI na koncie miejsca, nie usługa."""
    if ARGUMENT_INSTRUKCJI_MIEJSCA not in argumenty:
        return argumenty, None
    if argumenty.count(ARGUMENT_INSTRUKCJI_MIEJSCA) > 1:
        raise _blad_danych(miejsce, f"argument {ARGUMENT_INSTRUKCJI_MIEJSCA} występuje więcej niż raz")
    indeks = argumenty.index(ARGUMENT_INSTRUKCJI_MIEJSCA)
    sciezka = argumenty[indeks + 1] if indeks + 1 < len(argumenty) else ""
    if not os.path.isabs(sciezka):
        raise _blad_danych(miejsce, f"argument {ARGUMENT_INSTRUKCJI_MIEJSCA} nie wskazuje bezwzględnej ścieżki pliku instrukcji")
    return argumenty[:indeks] + argumenty[indeks + 2:], sciezka


def _powod(tekst: str) -> str:
    wiersze = [w.strip() for w in tekst.splitlines() if w.strip()]
    powod = wiersze[-1] if wiersze else "brak opisu błędu"
    return maskuj_tekst(powod.removeprefix(PREFIKS_BLEDU_CODE_CLI))[:MAKS_POWODU]


def wczytaj(code_cli: Path, miejsce: str, uruchom: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> PolecenieMiejsca:
    """Pobiera wiersz polecenia miejsca; każdy problem kończy się `BladMiejsca` z opisem dla użytkownika i dla dziennika."""
    if not WZOR_MIEJSCA.match(miejsce):
        raise _blad_danych(miejsce, "nazwa miejsca nie ma postaci projekt/miejsce")
    # Dowiązanie (np. /usr/local/sbin/danaco-code-cli) uruchamia launcher w trybie programu o nazwie dowiązania,
    # więc próba na sucho i późniejszy start idą przez sam plik launchera.
    launcher = LAUNCHER.name in (Path(code_cli).name, Path(code_cli).resolve().name)
    if launcher:
        code_cli = Path(code_cli).resolve()
    command = [str(code_cli), CHECK_FLAG, miejsce] if launcher else [str(code_cli), "command", miejsce]
    try:
        wynik = uruchom(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                        timeout=CZAS_POLECENIA_S, env={**SRODOWISKO_POLECEN, "LC_ALL": "C.UTF-8"}, check=False)
    except FileNotFoundError as blad:
        raise BladMiejsca(f"Na tym serwerze nie ma polecenia {code_cli}, z którego asystent bierze konfigurację Code CLI.", f"brak polecenia {code_cli}") from blad
    except subprocess.TimeoutExpired as blad:
        raise BladMiejsca(f"Polecenie {code_cli} nie podało konfiguracji asystenta w ciągu {CZAS_POLECENIA_S:g} s.", f"{code_cli} polecenie {miejsce}: przekroczony czas") from blad
    except OSError as blad:
        raise BladMiejsca(f"Nie udało się uruchomić polecenia {code_cli} ({blad.strerror}).", f"{code_cli} polecenie {miejsce}: {blad}") from blad
    if wynik.returncode != 0:
        powod = _powod(wynik.stderr.decode("utf-8", errors="replace"))
        raise BladMiejsca(f"Konfiguracja Code CLI asystenta (miejsce {miejsce}) jest niedostępna na tym serwerze: {powod}",
                          f"{code_cli} polecenie {miejsce}: kod {wynik.returncode}: {powod}")
    try:
        dane = json.loads(wynik.stdout)
    except ValueError as blad:
        raise _blad_danych(miejsce, "wynik nie jest poprawnym JSON") from blad
    return from_launcher_check(dane, miejsce, Path(code_cli)) if launcher else z_danych(dane, miejsce)


def from_launcher_check(data: Any, profile: str, launcher: Path) -> PolecenieMiejsca:
    """Wynik próby na sucho launchera (`--check <profil>`) jako `PolecenieMiejsca`: proces startuje `launcher --profile <profil>`,
    konto pochodzi z profilu, a argumenty Code CLI profilu służą tylko do odczytu modelu, wysiłku i limitu kroków."""
    if not isinstance(data, dict) or data.get("result") != "ok":
        raise _blad_danych(profile, "próba na sucho launchera nie zwróciła wyniku ok")
    account, arguments = data.get("account"), data.get("arguments")
    if data.get("profile") != profile:
        raise _blad_danych(profile, f"próba na sucho dotyczy innego profilu ({data.get('profile')!r})")
    if not isinstance(account, str) or not account:
        raise _blad_danych(profile, "próba na sucho nie podaje konta profilu")
    if not isinstance(arguments, list) or not all(isinstance(a, str) for a in arguments):
        raise _blad_danych(profile, "argumenty profilu nie są listą tekstów")
    if not os.access(launcher, os.X_OK):
        raise BladMiejsca(f"Launcher Danaco Code CLI ({launcher}) nie istnieje albo nie jest wykonywalny.", f"brak launchera {launcher}")
    return PolecenieMiejsca(profile, str(launcher), (PROFILE_FLAG, profile), (), (f"User={account}",), None,
                            profile_arguments=tuple(arguments), launcher=True)
