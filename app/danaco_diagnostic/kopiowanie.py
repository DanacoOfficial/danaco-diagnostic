"""Przenoszenie i kopiowanie pliku lub katalogu do wskazanego katalogu na tym samym serwerze (operacje `przenies` i `kopiuj`).

Działają jak reszta eksploratora (`danaco-diagnostic pliki <operacja> -`, jako root, parametry w pierwszym wierszu wejścia).
Konflikt nazwy w katalogu docelowym rozwiązuje się tak samo jak przy przywracaniu z kosza: `zapytaj` zwraca `status: konflikt`
z proponowaną nazwą, `nowa-nazwa` dopisuje do nazwy czas operacji, `zamien` wysyła obecny wpis do kosza (gdy nakładka rm go tam
nie przeniesie, nic nie jest zamieniane). Dowiązania są przenoszone i kopiowane jako dowiązania, kosz jest tylko do odczytu,
a wpisów chronionych (katalogi systemowe i usług) ani punktów montowania nie da się przenieść. Przeniesienie na inny dysk to kopia
z porównaniem drzewa, a dopiero potem usunięcie źródła; zawartość innych montowań wewnątrz katalogu nie jest kopiowana.

Katalog źródła i katalog docelowy są otwierane raz (`O_PATH|O_DIRECTORY|O_NOFOLLOW` po rozwiązaniu dowiązań) i wszystkie dalsze
sprawdzenia oraz operacje (`renameat2`, `cp`, liczenie rozmiaru) idą przez ścieżki `/proc/<pid>/fd/<fd>/…`, które wskazują zawsze
na ten sam otwarty katalog. Podmiana katalogu na dowiązanie po otwarciu nie przekieruje więc operacji. Sprawdzenia chronionych,
kosza i „celu w źródle” liczone są na ścieżkach odczytanych z tych deskryptorów.
"""

import contextlib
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
    LIMIT_SPRZATANIA_S,
    _na_systemie_plikow,
    _odczyt_montowan,
    _teraz,
    _usun_na_stale,
    nowa_nazwa,
    przemianuj_bez_nadpisania,
    skopiuj_obok,
    w_koszu,
    zastap_obecny,
)

OPERACJE = ("przenies", "kopiuj")
LIMIT_KOPIOWANIA_S = 1800
LIMIT_USUNIECIA_ZRODLA_S = 90
PODPOWIEDZ_ZAMIANY = "Wybierz inną nazwę."
SLOWA_NOWEJ_NAZWY = {"przenies": "przeniesione", "kopiuj": "kopia"}
FLAGI_KATALOGU = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
MASKA_BITOW_SPECJALNYCH = stat.S_ISUID | stat.S_ISGID
SUFIKS_USUNIETEGO = " (deleted)"


@dataclass(frozen=True)
class Katalog:
    """Otwarty katalog: `rzeczywista` to jego ścieżka bez dowiązań w chwili otwarcia, `dostep` to ścieżki przez deskryptor."""

    fd: int
    rzeczywista: str

    def dostep(self, nazwa: str | None = None) -> str:
        podstawa = f"/proc/{os.getpid()}/fd/{self.fd}"
        return podstawa if nazwa is None else f"{podstawa}/{nazwa}"

    def opis(self, nazwa: str) -> str:
        return os.path.join(self.rzeczywista, nazwa)

    def zgodny_ze_sciezka(self) -> bool:
        """Czy ścieżka katalogu nadal prowadzi do tego samego katalogu (przed krokiem, który rozwiązuje ją od nowa)."""
        try:
            return os.path.realpath(self.rzeczywista) == self.rzeczywista and os.path.samestat(os.stat(self.rzeczywista), os.fstat(self.fd))
        except OSError:
            return False


@dataclass(frozen=True)
class Wpis:
    katalog: Katalog
    nazwa: str
    st: os.stat_result

    @property
    def sciezka(self) -> str:
        return self.katalog.opis(self.nazwa)

    @property
    def dostep(self) -> str:
        return self.katalog.dostep(self.nazwa)


@dataclass(frozen=True)
class Miejsce:
    """Gdzie ma trafić wpis: katalog, ostateczna nazwa i czy trzeba wcześniej wysłać do kosza obecny wpis."""

    katalog: Katalog
    nazwa: str
    zamien: bool

    @property
    def sciezka(self) -> str:
        return self.katalog.opis(self.nazwa)

    @property
    def dostep(self) -> str:
        return self.katalog.dostep(self.nazwa)


def otworz_katalog(stos: contextlib.ExitStack, sciezka: str) -> Katalog:
    """Otwiera katalog (po rozwinięciu dowiązań) jako stały uchwyt i zamyka go razem ze `stos`."""
    rozwiazana = os.path.realpath(sciezka)
    try:
        fd = os.open(rozwiazana, FLAGI_KATALOGU)
    except NotADirectoryError as blad:
        raise BladPliku("nie-katalog", f"{sciezka} nie jest katalogiem.") from blad
    except FileNotFoundError as blad:
        raise BladPliku("nie-ma", f"Nie ma katalogu {sciezka}.") from blad
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, sciezka) from blad
    stos.callback(os.close, fd)
    rzeczywista = os.readlink(f"/proc/{os.getpid()}/fd/{fd}")
    if rzeczywista.endswith(SUFIKS_USUNIETEGO):
        raise BladPliku("nie-ma", f"Nie ma katalogu {sciezka}.")
    return Katalog(fd, rzeczywista)


def otworz_wpis(stos: contextlib.ExitStack, sciezka: str) -> Wpis:
    """Wpis (bez rozwijania dowiązania na końcu) razem z otwartym katalogiem nadrzędnym."""
    katalog = otworz_katalog(stos, os.path.dirname(sciezka))
    nazwa = os.path.basename(sciezka)
    try:
        st = os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False)
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, sciezka) from blad
    return Wpis(katalog, nazwa, st)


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


def zrodlo_wpisu(stos: contextlib.ExitStack, parametry: dict[str, Any], korzenie: list[Korzen]) -> Wpis:
    """Źródło z żądania: otwarte, poza koszem (sprawdzone na ścieżce odczytanej z deskryptora) i niebędące wpisem chronionym."""
    podane = eksplorator.sciezka(parametry.get("sciezka"))
    wpis = otworz_wpis(stos, podane)
    poza_koszem(podane, korzenie)
    poza_koszem(wpis.sciezka, korzenie)
    return wpis


def katalog_docelowy(stos: contextlib.ExitStack, tekst: Any, korzenie: list[Korzen]) -> Katalog:
    podany = eksplorator.sciezka(tekst)
    katalog = otworz_katalog(stos, podany)
    poza_koszem(podany, korzenie)
    poza_koszem(katalog.rzeczywista, korzenie)
    return katalog


def _rodzaj(sciezka: str) -> str:
    st = os.lstat(sciezka)
    return "katalog" if stat.S_ISDIR(st.st_mode) else "dowiazanie" if stat.S_ISLNK(st.st_mode) else "plik"


def rozwiaz_miejsce(katalog: Katalog, nazwa: str, konflikt: str, jest_plikiem: bool, slowo: str) -> Miejsce | dict[str, Any]:
    """Miejsce docelowe albo (`konflikt` = `zapytaj`, gdy nazwa jest zajęta) odpowiedź `status: konflikt` z proponowaną nazwą."""
    if not os.path.lexists(katalog.dostep(nazwa)):
        return Miejsce(katalog, nazwa, False)
    if konflikt == "zapytaj":
        return {"status": "konflikt", "cel": katalog.opis(nazwa), "cel_typ": _rodzaj(katalog.dostep(nazwa)),
                "proponowana_nazwa": nowa_nazwa(nazwa, katalog.dostep(), jest_plikiem, _teraz(), slowo)}
    if konflikt == "nowa-nazwa":
        return Miejsce(katalog, nowa_nazwa(nazwa, katalog.dostep(), jest_plikiem, _teraz(), slowo), False)
    return Miejsce(katalog, nazwa, True)


def sprawdz_zamiane(zrodlo: Wpis, miejsce: Miejsce) -> None:
    """Zamiana nie może usunąć samego źródła ani katalogu, w którym ono leży."""
    try:
        cel = os.lstat(miejsce.dostep)
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
    if os.path.samestat(zrodlo.st, cel):
        raise BladPliku("to-samo-miejsce", "Nie można zastąpić wpisu nim samym. Wybierz inną nazwę.")
    if zrodlo.sciezka.startswith(miejsce.sciezka + "/"):
        raise BladPliku("cel-w-zrodle", "Nie można zastąpić katalogu, w którym leży ten wpis.")


def zastap_wskazany(miejsce: Miejsce, zasady: ZasadyKosza, tymczasowy: str | None) -> None:
    """Obecny wpis trafia do kosza. Nakładka rm dostaje ścieżkę nazwaną (nie przez deskryptor, bo tylko po niej ocenia, czy
    wpis trafi do kosza), więc tuż przed tym sprawdzam, że ta ścieżka nadal prowadzi do otwartego katalogu."""
    if not miejsce.katalog.zgodny_ze_sciezka():
        if tymczasowy is not None:
            _usun_na_stale(tymczasowy, LIMIT_SPRZATANIA_S)
        raise BladPliku("plik-zmieniony", "Katalog docelowy zmienił się w trakcie operacji. Spróbuj jeszcze raz.")
    zastap_obecny(miejsce.sciezka, zasady, tymczasowy, PODPOWIEDZ_ZAMIANY)


def _sprawdz_katalog_docelowy(zrodlo: Wpis, katalog: Katalog) -> None:
    """Katalog nie trafi do własnego wnętrza."""
    if stat.S_ISDIR(zrodlo.st.st_mode) and (katalog.rzeczywista == zrodlo.sciezka or katalog.rzeczywista.startswith(zrodlo.sciezka + "/")):
        raise BladPliku("cel-w-zrodle", "Katalogu nie można umieścić w nim samym ani w jego podkatalogu.")


def _zniknelo(zrodlo: str) -> BladPliku:
    return BladPliku("nie-ma", f"Nie ma {zrodlo}.")


def _na_innym_dysku(zrodlo: Wpis, katalog: Katalog) -> bool:
    return zrodlo.st.st_dev != os.fstat(katalog.fd).st_dev


def sprawdz_punkt_montowania(zrodlo: Wpis) -> None:
    """Punkt montowania nie jest zwykłym katalogiem: jego przeniesienie na inny dysk skopiowałoby cały system plików i go skasowało."""
    punkty = {punkt for _, _, punkt in _odczyt_montowan()}
    if zrodlo.st.st_dev != os.fstat(zrodlo.katalog.fd).st_dev or zrodlo.sciezka in punkty:
        raise BladPliku("punkt-montowania", f"{zrodlo.sciezka} jest punktem montowania systemu plików, więc nie można go przenieść.")


def zdejmij_bity_specjalne(sciezka: str, termin: float) -> None:
    """Zdejmuje SUID i SGID z kopii pliku lub katalogu i wszystkiego w środku; idzie przez deskryptory, bez rozwijania dowiązań.
    Kopia leży w katalogu niedostępnym dla innych kont, więc każdy błąd (także `ELOOP`: wpis zamieniony na dowiązanie) to błąd
    operacji, a nie powód do ciszy. Pliki specjalne (gniazda, potoki, urządzenia) i dowiązania są pomijane po typie z `lstat`."""
    flagi = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC
    otwarte: list[int] = []

    def otworz(nazwa: str, dir_fd: int | None) -> int | None:
        tryb = os.stat(nazwa, dir_fd=dir_fd, follow_symlinks=False).st_mode
        if not (stat.S_ISREG(tryb) or stat.S_ISDIR(tryb)):
            return None
        fd = os.open(nazwa, flagi | (os.O_DIRECTORY if stat.S_ISDIR(tryb) else 0), dir_fd=dir_fd)
        otwarte.append(fd)
        return fd

    try:
        korzen = otworz(sciezka, None)
        stos = [] if korzen is None else [korzen]
        while stos:
            if time.monotonic() > termin:
                raise TimeoutError("zdejmowanie bitów specjalnych trwa zbyt długo")
            fd = stos.pop()
            tryb = os.fstat(fd).st_mode
            if tryb & MASKA_BITOW_SPECJALNYCH:
                os.fchmod(fd, stat.S_IMODE(tryb) & ~MASKA_BITOW_SPECJALNYCH)
            if stat.S_ISDIR(tryb):
                with os.scandir(fd) as elementy:
                    nazwy = [e.name for e in elementy]
                stos.extend(dziecko for dziecko in (otworz(nazwa, fd) for nazwa in nazwy) if dziecko is not None)
            otwarte.remove(fd)
            os.close(fd)
    finally:
        for fd in otwarte:
            os.close(fd)


def _przenies_kopiujac(stos: contextlib.ExitStack, zrodlo: Wpis, miejsce: Miejsce, zasady: ZasadyKosza, termin: float) -> dict[str, Any]:
    tymczasowy = skopiuj_obok(zrodlo.dostep, miejsce.katalog.dostep(), miejsce.nazwa, czynnosc="przenieść", prefiks=".danaco-przenoszenie",
                              zniknelo=lambda: _zniknelo(zrodlo.sciezka), stos=stos, jeden_system=True, termin=termin, katalog_opis=miejsce.katalog.rzeczywista)
    if miejsce.zamien:
        zastap_wskazany(miejsce, zasady, tymczasowy)
    try:
        przemianuj_bez_nadpisania(tymczasowy, miejsce.dostep)
    except OSError as blad:
        _usun_na_stale(tymczasowy, LIMIT_SPRZATANIA_S)
        raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
    wynik: dict[str, Any] = {"status": "przeniesiono", "sciezka": zrodlo.sciezka, "cel": miejsce.sciezka, "miedzy_dyskami": True}
    try:
        if os.path.samestat(os.lstat(zrodlo.dostep), zrodlo.st):
            _usun_na_stale(zrodlo.dostep, LIMIT_USUNIECIA_ZRODLA_S)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if os.path.lexists(zrodlo.dostep):
        wynik["ostrzezenie"] = "Wpis jest już w nowym miejscu, ale nie udało się całkiem usunąć go ze starego."
    return wynik


def _zejdz(stos: contextlib.ExitStack, korzen_fd: int, czesci: list[str]) -> int:
    """Schodzi z `korzen_fd` do podkatalogu przez `openat` z `O_NOFOLLOW` na każdym członie; deskryptory zamyka `stos`."""
    fd = korzen_fd
    for czesc in czesci:
        fd = os.open(czesc, FLAGI_KATALOGU, dir_fd=fd)
        stos.callback(os.close, fd)
    return fd


def przemianuj_przez_wspolne_montowanie(zrodlo: Wpis, miejsce: Miejsce) -> bool:
    """Przeniesienie między dwoma montowaniami wiązanymi jednego dysku (np. `/danaco-server` i osobno `/danaco-projects`): zwykłe
    `renameat2` daje wtedy `EXDEV`, choć dane leżą na jednym dysku. Otwieram montowanie obejmujące oba katalogi, schodzę do ich
    odpowiedników przez `openat` z `O_NOFOLLOW`, sprawdzam, że to te same katalogi co już otwarte (`samestat`), i dopiero wtedy
    przemianowuję między nimi. Zwraca False, gdy takiego montowania nie ma albo coś się nie zgadza (wtedy zostaje kopia)."""
    urzadzenie = zrodlo.st.st_dev
    if os.fstat(miejsce.katalog.fd).st_dev != urzadzenie:
        return False
    montowania = _odczyt_montowan()
    w_zrodle = _na_systemie_plikow(zrodlo.katalog.rzeczywista, urzadzenie, montowania)
    w_celu = _na_systemie_plikow(miejsce.katalog.rzeczywista, urzadzenie, montowania)
    if w_zrodle is None or w_celu is None:
        return False
    for dev, korzen, punkt in sorted(montowania, key=lambda m: len(m[1])):
        podstawa = korzen.rstrip("/")
        if dev != urzadzenie or not all(p == podstawa or p.startswith(podstawa + "/") for p in (w_zrodle, w_celu)):
            continue
        try:
            with contextlib.ExitStack() as lokalny:
                montowanie_fd = os.open(punkt, FLAGI_KATALOGU)
                lokalny.callback(os.close, montowanie_fd)
                if os.fstat(montowanie_fd).st_dev != urzadzenie:
                    continue
                zrodlowy = _zejdz(lokalny, montowanie_fd, [c for c in os.path.relpath(w_zrodle, podstawa or "/").split("/") if c != "."])
                docelowy = _zejdz(lokalny, montowanie_fd, [c for c in os.path.relpath(w_celu, podstawa or "/").split("/") if c != "."])
                if not (os.path.samestat(os.fstat(zrodlowy), os.fstat(zrodlo.katalog.fd)) and os.path.samestat(os.fstat(docelowy), os.fstat(miejsce.katalog.fd))):
                    continue
                przemianuj_bez_nadpisania(f"/proc/{os.getpid()}/fd/{zrodlowy}/{zrodlo.nazwa}", f"/proc/{os.getpid()}/fd/{docelowy}/{miejsce.nazwa}")
                return True
        except OSError as blad:
            if blad.errno not in (errno.EXDEV, errno.ENOENT, errno.ELOOP, errno.ENOTDIR, errno.EACCES):
                raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
    return False


def _przenies_wpis(stos: contextlib.ExitStack, zrodlo: Wpis, miejsce: Miejsce, zasady: ZasadyKosza, termin: float) -> dict[str, Any]:
    if _na_innym_dysku(zrodlo, miejsce.katalog):
        return _przenies_kopiujac(stos, zrodlo, miejsce, zasady, termin)
    if miejsce.zamien:
        zastap_wskazany(miejsce, zasady, None)
    wynik = {"status": "przeniesiono", "sciezka": zrodlo.sciezka, "cel": miejsce.sciezka}
    try:
        przemianuj_bez_nadpisania(zrodlo.dostep, miejsce.dostep)
    except OSError as blad:
        if blad.errno != errno.EXDEV:
            raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
        if przemianuj_przez_wspolne_montowanie(zrodlo, miejsce):
            return wynik
        return _przenies_kopiujac(stos, zrodlo, Miejsce(miejsce.katalog, miejsce.nazwa, False), zasady, termin)
    return wynik


def przenies(parametry: dict[str, Any], zasady: ZasadyKosza, korzenie: list[Korzen]) -> dict[str, Any]:
    termin = time.monotonic() + LIMIT_KOPIOWANIA_S
    eksplorator._chroniona(eksplorator.sciezka(parametry.get("sciezka")))
    with contextlib.ExitStack() as stos:
        zrodlo = zrodlo_wpisu(stos, parametry, korzenie)
        eksplorator._chroniona(zrodlo.sciezka)
        sprawdz_punkt_montowania(zrodlo)
        katalog = katalog_docelowy(stos, parametry.get("katalog"), korzenie)
        nazwa = nazwa_z_parametrow(parametry, zrodlo.nazwa)
        konflikt = konflikt_z_parametrow(parametry)
        _sprawdz_katalog_docelowy(zrodlo, katalog)
        if os.path.samestat(os.fstat(zrodlo.katalog.fd), os.fstat(katalog.fd)) and nazwa == zrodlo.nazwa:
            raise BladPliku("to-samo-miejsce", "Ten wpis już jest w tym katalogu pod tą nazwą.")
        miejsce = rozwiaz_miejsce(katalog, nazwa, konflikt, not stat.S_ISDIR(zrodlo.st.st_mode), SLOWA_NOWEJ_NAZWY["przenies"])
        if isinstance(miejsce, dict):
            return {"sciezka": zrodlo.sciezka, **miejsce}
        if miejsce.zamien:
            sprawdz_zamiane(zrodlo, miejsce)
        return _przenies_wpis(stos, zrodlo, miejsce, zasady, termin) | ({"zastapiono": True} if miejsce.zamien else {})


def kopiuj(parametry: dict[str, Any], zasady: ZasadyKosza, korzenie: list[Korzen]) -> dict[str, Any]:
    termin = time.monotonic() + LIMIT_KOPIOWANIA_S
    with contextlib.ExitStack() as stos:
        zrodlo = zrodlo_wpisu(stos, parametry, korzenie)
        if jest_pseudosystemem(zrodlo.sciezka):
            raise BladPliku("nie-plik", f"{zrodlo.sciezka} leży w systemie pseudoplików, więc nie ma stałej zawartości do skopiowania.")
        katalog = katalog_docelowy(stos, parametry.get("katalog"), korzenie)
        nazwa = nazwa_z_parametrow(parametry, zrodlo.nazwa)
        konflikt = konflikt_z_parametrow(parametry)
        _sprawdz_katalog_docelowy(zrodlo, katalog)
        miejsce = rozwiaz_miejsce(katalog, nazwa, konflikt, not stat.S_ISDIR(zrodlo.st.st_mode), SLOWA_NOWEJ_NAZWY["kopiuj"])
        if isinstance(miejsce, dict):
            return {"sciezka": zrodlo.sciezka, **miejsce}
        if miejsce.zamien:
            sprawdz_zamiane(zrodlo, miejsce)
        tymczasowy = skopiuj_obok(zrodlo.dostep, katalog.dostep(), miejsce.nazwa, czynnosc="skopiować", prefiks=".danaco-kopiowanie",
                                  zniknelo=lambda: _zniknelo(zrodlo.sciezka), stos=stos, porownaj=False, jeden_system=True, termin=termin,
                                  katalog_opis=katalog.rzeczywista, po_kopii=lambda sciezka: zdejmij_bity_specjalne(sciezka, termin))
        if miejsce.zamien:
            zastap_wskazany(miejsce, zasady, tymczasowy)
        try:
            przemianuj_bez_nadpisania(tymczasowy, miejsce.dostep)
        except OSError as blad:
            _usun_na_stale(tymczasowy, LIMIT_SPRZATANIA_S)
            raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
        return {"status": "skopiowano", "sciezka": zrodlo.sciezka, "cel": miejsce.sciezka, **({"zastapiono": True} if miejsce.zamien else {})}


def wykonaj(operacja: str, parametry: dict[str, Any], zasady: ZasadyKosza, korzenie: list[Korzen]) -> dict[str, Any]:
    if operacja == "przenies":
        return przenies(parametry, zasady, korzenie)
    return kopiuj(parametry, zasady, korzenie)
