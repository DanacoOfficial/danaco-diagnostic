# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Wdrożenie i testy katalogów repozytorium konfiguracji przez istniejące narzędzia tych katalogów.

Każdy katalog repozytorium `danaco-config` ma własne narzędzie wdrożenia (`deploy/`) i własne testy (`tests/`). Ten moduł
tylko je uruchamia (jako root, w katalogu repozytorium), ogranicza czas i rozmiar zapisywanej odpowiedzi i zwraca kod
wyjścia z końcem wyjścia narzędzia; sam niczego nie wdraża ani nie sprawdza. Dozwolone są wyłącznie polecenia z tabeli
`NARZEDZIA`: nazwy testów i obszary wdrożenia z żądania są sprawdzane, zanim trafią do wiersza polecenia.
"""

import os
import re
import signal
import stat
import subprocess
import time
from dataclasses import dataclass
from typing import Any

from .explorer import BladPliku

LIMIT_WDROZENIA_S = 900
LIMIT_TESTOW_S = 900
MAKS_WYJSCIA_B = 16 * 1024
MAKS_OBSZAROW = 50
KATALOGI_PROGRAMOW = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
TRYBY = ("sprawdz", "wdroz")


@dataclass(frozen=True)
class Narzedzia:
    """Polecenia katalogu względem jego głównego katalogu. `obszar`: wdrożenie przyjmuje `--area <plik>`. Testy: `przedrostek_testow`
    to interpreter (jeśli jest), `skrypt_testow` skrypt katalogu (jeśli jest), nazwy wybranych testów dochodzą jako argumenty
    w jednym uruchomieniu; `komplet_bez_nazw` pomija nazwy, gdy wybrano wszystkie. `skrypty_testow` to osobne zestawy katalogu
    (nazwa testu i jego skrypt), uruchamiane każdy własnym poleceniem `sh <skrypt>` i liczone do `nazwy_testow`."""

    wdrozenie: str
    argumenty_sprawdzenia: tuple[str, ...]
    argumenty_wdrozenia: tuple[str, ...]
    obszar: bool
    przedrostek_testow: tuple[str, ...]
    skrypt_testow: str | None
    nazwy_testow: tuple[str, ...]
    komplet_bez_nazw: bool = False
    skrypty_testow: tuple[tuple[str, str], ...] = ()


# Lista testów to wzorzec: `dostepne_testy` zostawia z niej tylko testy, których pliki istnieją w repozytorium, i dopisuje testy z tablicy
# `WSZYSTKIE=(…)` skryptu katalogu, bo układ katalogów testów zmienia się (11.10.2026 część testów usunięto, a nowe doszły).
NARZEDZIA = {
    "danaco-server-config": Narzedzia(
        "deploy/danaco-config-deploy", ("--check",), ("--deploy",), True, (), "tests/danaco-config-tests",
        ("wykaz", "skladnia", "jednostki", "caddy", "zgodnosc", "proba", "sekrety", "stare-sciezki", "przeprowadzka", "zajetosc", "opisy",
         "konto", "hooki-i-straze"),
        komplet_bez_nazw=True, skrypty_testow=(("hooki-i-straze", "tests/danaco-hooki-testy"),)),
    "danaco-code-cli-config": Narzedzia(
        "deploy/danaco-code-cli-deploy", ("--check",), ("--deploy",), False, ("/usr/bin/python3", "-m", "unittest"), None,
        ("tests.test_repository", "tests.test_deploy", "tests.test_skills", "tests.test_managed_settings", "standardy", "managed-deploy"),
        skrypty_testow=(("standardy", "tests/run-tests.sh"), ("managed-deploy", "tests/test_managed_deploy.sh"))),
    # Rejestracja serwerów MCP na kontach: `--check` porównuje wpisy, bez argumentu rejestruje; katalog nie ma testów ani `--area`.
    "danaco-mcp-config": Narzedzia("deploy/danaco-mcp-deploy", ("--check",), (), False, (), None, ()),
    # Ten sam katalog pod nową nazwą (`config_rejestr.katalog_mcp`): bez tego wpisu repozytorium nie pokazywało dla niego ani sprawdzenia, ani wdrożenia.
    "danaco-mcp-programs-config": Narzedzia("deploy/danaco-mcp-deploy", ("--check",), (), False, (), None, ()),
}
WZOR_TABLICY_TESTOW = re.compile(r"^WSZYSTKIE=\(([^)\n]*)\)", re.M)
WZOR_NAZWY_TESTU = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MAKS_SKRYPTU_TESTOW_B = 256 * 1024


def katalog_pliku(sciezka: str) -> str | None:
    """Katalog konfiguracji, do którego należy plik (pierwszy człon ścieżki), albo None dla pliku spoza katalogów z narzędziami."""
    pierwszy = sciezka.split("/", 1)[0]
    return pierwszy if "/" in sciezka and pierwszy in NARZEDZIA else None


def _narzedzia(katalog: Any) -> Narzedzia:
    if not isinstance(katalog, str) or katalog not in NARZEDZIA:
        raise BladPliku("dane-niepoprawne", "Nieznany katalog konfiguracji.")
    return NARZEDZIA[katalog]


def _skrypt(korzen: str, katalog: str, wzgledna: str) -> str:
    sciezka = os.path.join(korzen, katalog, wzgledna)
    try:
        st = os.lstat(sciezka)
    except OSError as blad:
        raise BladPliku("narzedzie-niedostepne", f"Katalog {katalog} nie ma narzędzia {wzgledna}.") from blad
    if not stat.S_ISREG(st.st_mode) or not os.path.realpath(sciezka).startswith(os.path.realpath(korzen) + "/"):
        raise BladPliku("narzedzie-niedostepne", f"Narzędzie {wzgledna} w katalogu {katalog} nie jest zwykłym plikiem repozytorium.")
    return sciezka


def _uruchom(polecenie: list[str], cwd: str, limit_s: float) -> dict[str, Any]:
    poczatek = time.monotonic()
    try:
        proces = subprocess.Popen(polecenie, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
                                  env={"PATH": KATALOGI_PROGRAMOW, "LC_ALL": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"})
    except OSError as blad:
        raise BladPliku("narzedzie-niedostepne", f"Nie udało się uruchomić {os.path.basename(polecenie[0])}: {blad.strerror}.") from blad
    przekroczono = False
    try:
        wyjscie, _ = proces.communicate(timeout=limit_s)
    except subprocess.TimeoutExpired:
        przekroczono = True
        try:
            os.killpg(proces.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass  # proces zdążył się zakończyć między upływem czasu a zabiciem grupy
        wyjscie, _ = proces.communicate()
    obcieto = len(wyjscie) > MAKS_WYJSCIA_B
    return {
        "polecenie": " ".join(polecenie), "kod": None if przekroczono else proces.returncode, "przekroczono_czas": przekroczono,
        "wyjscie": wyjscie[-MAKS_WYJSCIA_B:].decode("utf-8", errors="replace"), "obcieto": obcieto, "czas_s": round(time.monotonic() - poczatek, 1),
    }


def wymagaj_liczby_obszarow(liczba: int) -> None:
    """Ograniczenie wdrożenia do obszarów nie może po cichu rozszerzyć się na cały katalog, więc nadmiar jest odmową."""
    if liczba > MAKS_OBSZAROW:
        raise BladPliku("dane-niepoprawne", f"Za dużo plików do wdrożenia jednym ograniczeniem (limit {MAKS_OBSZAROW}). Wdróż katalog w całości.")


def wdroz(korzen: str, katalog: Any, tryb: Any, obszary: list[str] | None = None, limit_s: float = LIMIT_WDROZENIA_S) -> dict[str, Any]:
    """Sprawdzenie zgodności (`sprawdz`) albo wdrożenie (`wdroz`) katalogu narzędziem z jego `deploy/`. `obszary` to pliki katalogu
    (ścieżki względne), do których narzędzie ma ograniczyć pracę; narzędzia bez takiej opcji wdrażają cały katalog."""
    narzedzia = _narzedzia(katalog)
    if tryb not in TRYBY:
        raise BladPliku("dane-niepoprawne", "Tryb wdrożenia to sprawdz albo wdroz.")
    skrypt = _skrypt(korzen, katalog, narzedzia.wdrozenie)
    argumenty = list(narzedzia.argumenty_sprawdzenia if tryb == "sprawdz" else narzedzia.argumenty_wdrozenia)
    if narzedzia.obszar and obszary:
        wymagaj_liczby_obszarow(len(obszary))
        for obszar in obszary:
            if not isinstance(obszar, str) or not obszar or obszar.startswith(("/", "-")) or ".." in obszar.split("/"):
                raise BladPliku("dane-niepoprawne", "Niepoprawny obszar wdrożenia.")
            argumenty += ["--area", obszar]
    wynik = _uruchom([skrypt, *argumenty], os.path.join(korzen, katalog), limit_s)
    return {"katalog": katalog, "tryb": tryb, "ok": wynik["kod"] == 0, **wynik}


def _jest_plikiem_repozytorium(korzen: str, katalog: str, wzgledna: str) -> bool:
    try:
        _skrypt(korzen, katalog, wzgledna)
    except BladPliku:
        return False
    return True


def _nazwy_ze_skryptu(sciezka: str) -> tuple[str, ...] | None:
    """Nazwy testów z tablicy `WSZYSTKIE=(…)` skryptu katalogu (to skrypt wie, jakie testy ma); None, gdy skryptu albo tablicy nie da się odczytać."""
    try:
        with open(sciezka, encoding="utf-8", errors="replace") as plik:
            tablica = WZOR_TABLICY_TESTOW.search(plik.read(MAKS_SKRYPTU_TESTOW_B))
    except OSError:
        return None
    nazwy = tuple(n for n in tablica.group(1).split() if WZOR_NAZWY_TESTU.match(n)) if tablica else ()
    return nazwy or None


def dostepne_testy(korzen: str, katalog: Any) -> list[str]:
    """Testy katalogu, które da się teraz uruchomić: z listy `nazwy_testow` tylko te, których plik (moduł albo skrypt) istnieje w repozytorium, a przy
    skrypcie z tablicą `WSZYSTKIE` także występują w tej tablicy, oraz dopisane z niej testy spoza listy. Układ katalogów testów się zmienia, więc
    lista z kodu nie może zastępować tego, co leży w repozytorium."""
    narzedzia = _narzedzia(katalog)
    skrypty = dict(narzedzia.skrypty_testow)
    ze_skryptu: tuple[str, ...] | None = None
    skrypt_jest = False
    if narzedzia.skrypt_testow is not None:
        skrypt_jest = _jest_plikiem_repozytorium(korzen, katalog, narzedzia.skrypt_testow)
        ze_skryptu = _nazwy_ze_skryptu(os.path.join(korzen, katalog, narzedzia.skrypt_testow)) if skrypt_jest else None
    wynik: list[str] = []
    for nazwa in narzedzia.nazwy_testow:
        if nazwa in skrypty:
            dostepny = _jest_plikiem_repozytorium(korzen, katalog, skrypty[nazwa])
        elif narzedzia.skrypt_testow is not None:
            dostepny = skrypt_jest and (ze_skryptu is None or nazwa in ze_skryptu)
        else:
            dostepny = _jest_plikiem_repozytorium(korzen, katalog, nazwa.replace(".", "/") + ".py")
        if dostepny:
            wynik.append(nazwa)
    wynik += [n for n in ze_skryptu or () if n not in wynik and n not in skrypty]
    return wynik


def _interpreter_skryptu(sciezka: str) -> str:
    """`bash`, gdy skrypt tak się przedstawia w wierszu `#!` (tablice i inne składnie bash nie przejdą w `sh`), inaczej `sh`."""
    try:
        with open(sciezka, "rb") as plik:
            pierwszy = plik.readline(128)
    except OSError:
        return "sh"
    return "bash" if pierwszy.startswith(b"#!") and b"bash" in pierwszy else "sh"


def _wybrane_testy(dostepne: list[str], nazwy: Any) -> list[str]:
    if nazwy is None:
        return list(dostepne)
    if isinstance(nazwy, list) and nazwy and all(isinstance(n, str) and n in dostepne for n in nazwy):
        return list(dict.fromkeys(nazwy))
    raise BladPliku("dane-niepoprawne", "Niepoprawne nazwy testów katalogu.")


def testy(korzen: str, katalog: Any, nazwy: Any = None, limit_s: float = LIMIT_TESTOW_S) -> dict[str, Any]:
    """Testy katalogu jego własnym zestawem: `nazwy` to podzbiór testów z `dostepne_testy` (domyślnie komplet bez testów
    z prawdziwą sesją Claude); kod wyjścia każdego uruchomienia 0 oznacza zaliczenie."""
    narzedzia = _narzedzia(katalog)
    dostepne = dostepne_testy(korzen, katalog)
    if not dostepne:
        raise BladPliku("narzedzie-niedostepne", f"Katalog {katalog} nie ma w repozytorium testów, które da się uruchomić.")
    wybrane = _wybrane_testy(dostepne, nazwy)
    skrypty = dict(narzedzia.skrypty_testow)
    zwykle = [n for n in wybrane if n not in skrypty]
    uruchomienia: list[list[str]] = []
    if zwykle:
        podstawa = list(narzedzia.przedrostek_testow)
        if narzedzia.skrypt_testow is not None:
            podstawa.append(_skrypt(korzen, katalog, narzedzia.skrypt_testow))
        komplet = [n for n in dostepne if n not in skrypty]
        uruchomienia.append(podstawa if narzedzia.komplet_bez_nazw and zwykle == komplet else [*podstawa, *zwykle])
    for nazwa in (n for n in wybrane if n in skrypty):
        sciezka = _skrypt(korzen, katalog, skrypty[nazwa])
        uruchomienia.append([_interpreter_skryptu(sciezka), sciezka])
    koniec = time.monotonic() + limit_s
    wyniki: list[dict[str, Any]] = []
    for polecenie in uruchomienia:
        pozostalo = koniec - time.monotonic()
        if pozostalo <= 0:
            wyniki.append({"polecenie": " ".join(polecenie), "kod": None, "przekroczono_czas": True, "wyjscie": "", "obcieto": False, "czas_s": 0.0})
            break
        wyniki.append(_uruchom(polecenie, os.path.join(korzen, katalog), pozostalo))
    return {"katalog": katalog, "ok": all(w["kod"] == 0 for w in wyniki), "nazwy": wybrane, "uruchomienia": wyniki}
