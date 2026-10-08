"""Przenoszenie i kopiowanie pliku lub katalogu do wskazanego katalogu na tym samym serwerze (operacje `przenies` i `kopiuj`).

Działają jak reszta eksploratora (`danaco-diagnostic pliki <operacja> -`, jako root, parametry w pierwszym wierszu wejścia).
Konflikt nazwy w katalogu docelowym rozwiązuje się tak samo jak przy przywracaniu z kosza: `zapytaj` zwraca `status: konflikt`
z proponowaną nazwą, `nowa-nazwa` dopisuje do nazwy czas operacji, `zamien` wysyła obecny wpis do kosza (gdy nakładka rm go tam
nie przeniesie, nic nie jest zamieniane). Dowiązania są przenoszone i kopiowane jako dowiązania, kosz jest tylko do odczytu,
a wpisów chronionych (katalogi systemowe i usług) nie da się przenieść. Przeniesienie na inny dysk to kopia z porównaniem drzewa,
a dopiero potem usunięcie źródła; zawartość innych montowań wewnątrz katalogu nie jest kopiowana.
"""

import errno
import os
import stat
import subprocess
import time
from dataclasses import dataclass
from typing import Any

from . import eksplorator
from .eksplorator import BladPliku, ZasadyKosza
from .kosz_wpisy import (
    KONFLIKTY,
    Korzen,
    _teraz,
    _usun_na_stale,
    nowa_nazwa,
    przemianuj_bez_nadpisania,
    sciezki_jednego_montowania,
    skopiuj_obok,
    w_koszu,
    zastap_obecny,
)

OPERACJE = ("przenies", "kopiuj")
LIMIT_KOPIOWANIA_S = 1800
PODPOWIEDZ_ZAMIANY = "Wybierz inną nazwę."
SLOWA_NOWEJ_NAZWY = {"przenies": "przeniesione", "kopiuj": "kopia"}


@dataclass(frozen=True)
class Miejsce:
    """Gdzie ma trafić wpis: katalog, ostateczna nazwa, pełna ścieżka i czy trzeba wcześniej wysłać do kosza obecny wpis."""

    katalog: str
    nazwa: str
    sciezka: str
    zamien: bool


def jest_pseudosystemem(p: str) -> bool:
    """Ścieżka w /proc, /sys, /dev lub /run (także przez dowiązanie w katalogu nadrzędnym): bez stałej zawartości."""
    rzeczywista = os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))
    return any(s == k or s.startswith(k + "/") for s in (p, rzeczywista) for k in eksplorator.POMIJANE_PRZY_SZUKANIU)


def poza_koszem(p: str, korzenie: list[Korzen]) -> None:
    if w_koszu(p, korzenie) or w_koszu(os.path.realpath(p), korzenie):
        raise BladPliku("kosz-tylko-odczyt", "Kosz jest tylko do odczytu. Przywróć wpis, żeby go zmienić.")


def konflikt_z_parametrow(parametry: dict[str, Any]) -> str:
    konflikt = parametry.get("konflikt", "zapytaj")
    if konflikt not in KONFLIKTY:
        raise BladPliku("dane-niepoprawne", "Niepoprawny sposób rozwiązania konfliktu nazw.")
    return konflikt


def nazwa_z_parametrow(parametry: dict[str, Any], domyslna: str) -> str:
    nazwa = parametry.get("nazwa")
    return domyslna if nazwa is None or nazwa == "" else eksplorator.nazwa_pliku(nazwa)


def zrodlo_wpisu(parametry: dict[str, Any], korzenie: list[Korzen]) -> tuple[str, os.stat_result]:
    zrodlo = eksplorator.sciezka(parametry.get("sciezka"))
    poza_koszem(zrodlo, korzenie)
    try:
        return zrodlo, os.lstat(zrodlo)
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, zrodlo) from blad


def katalog_docelowy(tekst: Any, korzenie: list[Korzen]) -> str:
    katalog = eksplorator.sciezka(tekst)
    poza_koszem(katalog, korzenie)
    if not os.path.exists(katalog):
        raise BladPliku("nie-ma", f"Nie ma katalogu {katalog}.")
    if not os.path.isdir(katalog):
        raise BladPliku("nie-katalog", f"{katalog} nie jest katalogiem.")
    return katalog


def _rodzaj(p: str) -> str:
    st = os.lstat(p)
    return "katalog" if stat.S_ISDIR(st.st_mode) else "dowiazanie" if stat.S_ISLNK(st.st_mode) else "plik"


def rozwiaz_miejsce(katalog: str, nazwa: str, konflikt: str, jest_plikiem: bool, slowo: str) -> Miejsce | dict[str, Any]:
    """Miejsce docelowe albo (`konflikt` = `zapytaj`, gdy nazwa jest zajęta) odpowiedź `status: konflikt` z proponowaną nazwą."""
    cel = os.path.join(katalog, nazwa)
    if not os.path.lexists(cel):
        return Miejsce(katalog, nazwa, cel, False)
    if konflikt == "zapytaj":
        return {"status": "konflikt", "cel": cel, "cel_typ": _rodzaj(cel),
                "proponowana_nazwa": nowa_nazwa(nazwa, katalog, jest_plikiem, _teraz(), slowo)}
    if konflikt == "nowa-nazwa":
        nowa = nowa_nazwa(nazwa, katalog, jest_plikiem, _teraz(), slowo)
        return Miejsce(katalog, nowa, os.path.join(katalog, nowa), False)
    return Miejsce(katalog, nazwa, cel, True)


def _rzeczywista(p: str) -> str:
    return os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))


def sprawdz_zamiane(zrodlo: str, miejsce: Miejsce) -> None:
    """Zamiana nie może usunąć samego źródła ani katalogu, w którym ono leży."""
    try:
        wzor, cel = os.lstat(zrodlo), os.lstat(miejsce.sciezka)
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
    if (wzor.st_dev, wzor.st_ino) == (cel.st_dev, cel.st_ino):
        raise BladPliku("to-samo-miejsce", "Nie można zastąpić wpisu nim samym. Wybierz inną nazwę.")
    if _rzeczywista(zrodlo).startswith(_rzeczywista(miejsce.sciezka) + "/"):
        raise BladPliku("cel-w-zrodle", "Nie można zastąpić katalogu, w którym leży ten wpis.")


def _sprawdz_katalog_docelowy(zrodlo: str, st: os.stat_result, katalog: str) -> None:
    """Katalog nie trafi do własnego wnętrza."""
    if not stat.S_ISDIR(st.st_mode):
        return
    wnetrze, korzen = os.path.realpath(katalog), _rzeczywista(zrodlo)
    if wnetrze == korzen or wnetrze.startswith(korzen + "/"):
        raise BladPliku("cel-w-zrodle", "Katalogu nie można umieścić w nim samym ani w jego podkatalogu.")


def _zniknelo(zrodlo: str) -> BladPliku:
    return BladPliku("nie-ma", f"Nie ma {zrodlo}.")


def _przenies_kopiujac(zrodlo: str, miejsce: Miejsce, zasady: ZasadyKosza) -> dict[str, Any]:
    tymczasowy = skopiuj_obok(zrodlo, miejsce.katalog, miejsce.nazwa, czynnosc="przenieść", prefiks=".danaco-przenoszenie",
                              zniknelo=lambda: _zniknelo(zrodlo), jeden_system=True, termin=time.monotonic() + LIMIT_KOPIOWANIA_S)
    if miejsce.zamien:
        zastap_obecny(miejsce.sciezka, zasady, tymczasowy, PODPOWIEDZ_ZAMIANY)
    try:
        przemianuj_bez_nadpisania(tymczasowy, miejsce.sciezka)
    except OSError as blad:
        _usun_na_stale(tymczasowy)
        raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
    wynik: dict[str, Any] = {"status": "przeniesiono", "sciezka": zrodlo, "cel": miejsce.sciezka, "miedzy_dyskami": True}
    try:
        _usun_na_stale(zrodlo)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if os.path.lexists(zrodlo):
        wynik["ostrzezenie"] = "Wpis jest już w nowym miejscu, ale nie udało się całkiem usunąć go ze starego."
    return wynik


def _na_innym_dysku(zrodlo: str, katalog: str) -> bool:
    return os.lstat(zrodlo).st_dev != os.stat(katalog).st_dev


def _przenies_wpis(zrodlo: str, miejsce: Miejsce, zasady: ZasadyKosza) -> dict[str, Any]:
    if _na_innym_dysku(zrodlo, miejsce.katalog):
        return _przenies_kopiujac(zrodlo, miejsce, zasady)
    if miejsce.zamien:
        zastap_obecny(miejsce.sciezka, zasady, None, PODPOWIEDZ_ZAMIANY)
    wynik = {"status": "przeniesiono", "sciezka": zrodlo, "cel": miejsce.sciezka}
    try:
        przemianuj_bez_nadpisania(zrodlo, miejsce.sciezka)
        return wynik
    except OSError as blad:
        if blad.errno != errno.EXDEV:
            raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
    # Dwa montowania wiązane jednego dysku: przeniesienie przez montowanie obejmujące oba miejsca.
    pary = sciezki_jednego_montowania(zrodlo, miejsce.katalog, miejsce.nazwa)
    if pary is not None:
        try:
            przemianuj_bez_nadpisania(*pary)
            return wynik
        except OSError as blad:
            if blad.errno != errno.EXDEV:
                raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
    return _przenies_kopiujac(zrodlo, Miejsce(miejsce.katalog, miejsce.nazwa, miejsce.sciezka, False), zasady)


def przenies(parametry: dict[str, Any], zasady: ZasadyKosza, korzenie: list[Korzen]) -> dict[str, Any]:
    zrodlo, st = zrodlo_wpisu(parametry, korzenie)
    eksplorator._chroniona(zrodlo)
    katalog = katalog_docelowy(parametry.get("katalog"), korzenie)
    nazwa = nazwa_z_parametrow(parametry, os.path.basename(zrodlo))
    konflikt = konflikt_z_parametrow(parametry)
    _sprawdz_katalog_docelowy(zrodlo, st, katalog)
    if os.path.realpath(os.path.dirname(zrodlo)) == os.path.realpath(katalog) and nazwa == os.path.basename(zrodlo):
        raise BladPliku("to-samo-miejsce", "Ten wpis już jest w tym katalogu pod tą nazwą.")
    miejsce = rozwiaz_miejsce(katalog, nazwa, konflikt, not stat.S_ISDIR(st.st_mode), SLOWA_NOWEJ_NAZWY["przenies"])
    if isinstance(miejsce, dict):
        return {"sciezka": zrodlo, **miejsce}
    if miejsce.zamien:
        sprawdz_zamiane(zrodlo, miejsce)
    return _przenies_wpis(zrodlo, miejsce, zasady) | ({"zastapiono": True} if miejsce.zamien else {})


def kopiuj(parametry: dict[str, Any], zasady: ZasadyKosza, korzenie: list[Korzen]) -> dict[str, Any]:
    zrodlo, st = zrodlo_wpisu(parametry, korzenie)
    if jest_pseudosystemem(zrodlo):
        raise BladPliku("nie-plik", f"{zrodlo} leży w systemie pseudoplików, więc nie ma stałej zawartości do skopiowania.")
    katalog = katalog_docelowy(parametry.get("katalog"), korzenie)
    nazwa = nazwa_z_parametrow(parametry, os.path.basename(zrodlo))
    konflikt = konflikt_z_parametrow(parametry)
    _sprawdz_katalog_docelowy(zrodlo, st, katalog)
    miejsce = rozwiaz_miejsce(katalog, nazwa, konflikt, not stat.S_ISDIR(st.st_mode), SLOWA_NOWEJ_NAZWY["kopiuj"])
    if isinstance(miejsce, dict):
        return {"sciezka": zrodlo, **miejsce}
    if miejsce.zamien:
        sprawdz_zamiane(zrodlo, miejsce)
    tymczasowy = skopiuj_obok(zrodlo, katalog, miejsce.nazwa, czynnosc="skopiować", prefiks=".danaco-kopiowanie",
                              zniknelo=lambda: _zniknelo(zrodlo), porownaj=False, jeden_system=True, termin=time.monotonic() + LIMIT_KOPIOWANIA_S)
    if miejsce.zamien:
        zastap_obecny(miejsce.sciezka, zasady, tymczasowy, PODPOWIEDZ_ZAMIANY)
    try:
        przemianuj_bez_nadpisania(tymczasowy, miejsce.sciezka)
    except OSError as blad:
        _usun_na_stale(tymczasowy)
        raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
    return {"status": "skopiowano", "sciezka": zrodlo, "cel": miejsce.sciezka, **({"zastapiono": True} if miejsce.zamien else {})}


def wykonaj(operacja: str, parametry: dict[str, Any], zasady: ZasadyKosza, korzenie: list[Korzen]) -> dict[str, Any]:
    if operacja == "przenies":
        return przenies(parametry, zasady, korzenie)
    return kopiuj(parametry, zasady, korzenie)
