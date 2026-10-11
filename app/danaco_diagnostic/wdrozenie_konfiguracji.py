"""Wdrożenie i testy katalogów repozytorium konfiguracji przez istniejące narzędzia tych katalogów.

Każdy katalog repozytorium `danaco-config` ma własne narzędzie wdrożenia (`deploy/`) i własne testy (`tests/`). Ten moduł
tylko je uruchamia (jako root, w katalogu repozytorium), ogranicza czas i rozmiar zapisywanej odpowiedzi i zwraca kod
wyjścia z końcem wyjścia narzędzia; sam niczego nie wdraża ani nie sprawdza. Dozwolone są wyłącznie polecenia z tabeli
`NARZEDZIA`: nazwy testów i obszary wdrożenia z żądania są sprawdzane, zanim trafią do wiersza polecenia.
"""

import os
import signal
import stat
import subprocess
import time
from dataclasses import dataclass
from typing import Any

from .eksplorator import BladPliku

LIMIT_WDROZENIA_S = 900
LIMIT_TESTOW_S = 900
MAKS_WYJSCIA_B = 16 * 1024
MAKS_OBSZAROW = 50
KATALOGI_PROGRAMOW = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
TRYBY = ("sprawdz", "wdroz")


@dataclass(frozen=True)
class Narzedzia:
    """Polecenia katalogu względem jego głównego katalogu. `obszar`: wdrożenie przyjmuje `--obszar <plik>`. Testy: `przedrostek_testow`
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


NARZEDZIA = {
    "danaco-serwer-config": Narzedzia(
        "deploy/danaco-config-wdroz", ("--sprawdz",), ("--wdroz",), True, (), "tests/danaco-config-testy",
        ("wykaz", "skladnia", "jednostki", "caddy", "zgodnosc", "proba", "sekrety", "stare-sciezki", "przeprowadzka", "zajetosc", "opisy",
         "konto", "hooki-i-straze"),
        komplet_bez_nazw=True, skrypty_testow=(("hooki-i-straze", "tests/danaco-hooki-testy"),)),
    "danaco-code-cli-config": Narzedzia(
        "deploy/danaco-code-cli-wdroz", ("--sprawdz",), ("--wdroz",), False, ("/usr/bin/python3", "-m", "unittest"), None,
        ("tests.test_repository", "tests.test_deploy", "tests.test_skills", "tests.test_przydzialy", "tests.test_ustawienia_zarzadzane", "standardy"),
        skrypty_testow=(("standardy", "tests/run-tests.sh"),)),
}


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
        os.killpg(proces.pid, signal.SIGKILL)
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
            argumenty += ["--obszar", obszar]
    wynik = _uruchom([skrypt, *argumenty], os.path.join(korzen, katalog), limit_s)
    return {"katalog": katalog, "tryb": tryb, "ok": wynik["kod"] == 0, **wynik}


def _wybrane_testy(narzedzia: Narzedzia, nazwy: Any) -> list[str]:
    if nazwy is None:
        return list(narzedzia.nazwy_testow)
    if isinstance(nazwy, list) and nazwy and all(isinstance(n, str) and n in narzedzia.nazwy_testow for n in nazwy):
        return list(dict.fromkeys(nazwy))
    raise BladPliku("dane-niepoprawne", "Niepoprawne nazwy testów katalogu.")


def testy(korzen: str, katalog: Any, nazwy: Any = None, limit_s: float = LIMIT_TESTOW_S) -> dict[str, Any]:
    """Testy katalogu jego własnym zestawem: `nazwy` to podzbiór `NARZEDZIA[katalog].nazwy_testow` (domyślnie komplet bez testów
    z prawdziwą sesją Claude); kod wyjścia każdego uruchomienia 0 oznacza zaliczenie."""
    narzedzia = _narzedzia(katalog)
    wybrane = _wybrane_testy(narzedzia, nazwy)
    skrypty = dict(narzedzia.skrypty_testow)
    zwykle = [n for n in wybrane if n not in skrypty]
    uruchomienia: list[list[str]] = []
    if zwykle:
        podstawa = list(narzedzia.przedrostek_testow)
        if narzedzia.skrypt_testow is not None:
            podstawa.append(_skrypt(korzen, katalog, narzedzia.skrypt_testow))
        komplet = [n for n in narzedzia.nazwy_testow if n not in skrypty]
        uruchomienia.append(podstawa if narzedzia.komplet_bez_nazw and zwykle == komplet else [*podstawa, *zwykle])
    uruchomienia += [["sh", _skrypt(korzen, katalog, skrypty[n])] for n in wybrane if n in skrypty]
    koniec = time.monotonic() + limit_s
    wyniki: list[dict[str, Any]] = []
    for polecenie in uruchomienia:
        pozostalo = koniec - time.monotonic()
        if pozostalo <= 0:
            wyniki.append({"polecenie": " ".join(polecenie), "kod": None, "przekroczono_czas": True, "wyjscie": "", "obcieto": False, "czas_s": 0.0})
            break
        wyniki.append(_uruchom(polecenie, os.path.join(korzen, katalog), pozostalo))
    return {"katalog": katalog, "ok": all(w["kod"] == 0 for w in wyniki), "nazwy": wybrane, "uruchomienia": wyniki}
