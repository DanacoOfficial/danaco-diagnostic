"""Pakowanie pliku lub katalogu do archiwum ZIP obok źródła albo w wybranym katalogu na tym samym serwerze (operacja `spakuj`).

Działa jak reszta eksploratora (`danaco-diagnostic pliki <operacja> -`, jako root). Archiwum powstaje pod nazwą tymczasową w
katalogu docelowym i dopiero gotowe trafia na swoje miejsce, więc nie powstaje nigdy niepełny plik pod docelową nazwą. Dowiązania
są zapisywane jako dowiązania (bez podążania za nimi), pliki specjalne są pomijane, a katalogi na innych systemach plików
zapisują się jako puste. Archiwum zawsze należy do konta, na którym działa program (root), z prawami 0600: zawiera treść plików
niezależnie od ich praw, więc nie dziedziczy ani praw źródła, ani właściciela katalogu docelowego.

Katalog nadrzędny źródła i katalog docelowy są otwierane raz jako deskryptory, a drzewo źródła jest przechodzone i czytane przez
`openat` z `O_NOFOLLOW` na każdym członie ścieżki (`_otworz_sciezke`), więc podmiana podkatalogu na dowiązanie w trakcie pakowania
kończy się odmową zamiast odczytu cudzych plików. Limity: rozmiar danych źródłowych, liczba wpisów i jeden termin czasu na całość.
Konflikt nazwy jak przy kopiowaniu.
"""

import contextlib
import os
import stat
import time
import zipfile
from dataclasses import dataclass
from typing import Any

from . import eksplorator
from .eksplorator import BladPliku, ZasadyKosza
from .kopiowanie import (
    FLAGI_KATALOGU,
    Wpis,
    jest_pseudosystemem,
    katalog_docelowy,
    konflikt_z_parametrow,
    nazwa_z_parametrow,
    rozwiaz_miejsce,
    sprawdz_zamiane,
    zastap_wskazany,
    zrodlo_wpisu,
)
from .kosz_wpisy import Korzen, przemianuj_bez_nadpisania

OPERACJA = "spakuj"
MAKS_DANYCH_B = 2 * 1024 ** 3
MAKS_WPISOW = 100_000
LIMIT_PAKOWANIA_S = 900
ZAPAS_MIEJSCA_B = 256 * 1024 ** 2
ROZSZERZENIE = ".zip"
PIERWSZY_ROK_ZIP = 1980
CO_ILE_SPRAWDZAC_CZAS = 64
TYP_KATALOGU_ZIP = 0x10
PRAWA_ARCHIWUM = 0o600
FLAGI_ODCZYTU = os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY
KOMUNIKAT_CZASU = "Pakowanie trwa zbyt długo. Spakuj mniejszy katalog."


@dataclass(frozen=True)
class WpisArchiwum:
    czesci: tuple[str, ...]
    nazwa: str
    st: os.stat_result


def _otworz_sciezke(korzen_fd: int, czesci: tuple[str, ...], flagi: int) -> int:
    """Otwiera ostatni człon ścieżki względem `korzen_fd`; każdy człon po drodze jako katalog bez podążania za dowiązaniami."""
    biezacy = os.dup(korzen_fd)
    try:
        for czesc in czesci[:-1]:
            nastepny = os.open(czesc, FLAGI_KATALOGU, dir_fd=biezacy)
            os.close(biezacy)
            biezacy = nastepny
        return os.open(czesci[-1], flagi | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=biezacy)
    finally:
        os.close(biezacy)


def _otworz_rodzica(korzen_fd: int, czesci: tuple[str, ...]) -> int:
    return os.dup(korzen_fd) if len(czesci) == 1 else _otworz_sciezke(korzen_fd, czesci[:-1], FLAGI_KATALOGU)


def _nazwa_w_archiwum(czesci: tuple[str, ...]) -> str:
    return "/".join(czesci).encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def _stat_elementu(element: os.DirEntry[str]) -> os.stat_result | None:
    """`stat` wpisu czytanego przez deskryptor musi nastąpić przed jego zamknięciem; zniknięty wpis to `None`."""
    try:
        return element.stat(follow_symlinks=False)
    except FileNotFoundError:
        return None


def _zbierz(korzen_fd: int, nazwa: str, st_korzenia: os.stat_result, termin: float) -> tuple[list[WpisArchiwum], int, dict[str, int]]:
    """Wpisy do zapisania w kolejności nazw, suma rozmiarów plików i liczby pominiętych. Przekroczenie limitu to odmowa, nie skrócenie."""
    wpisy = [WpisArchiwum((nazwa,), _nazwa_w_archiwum((nazwa,)), st_korzenia)]
    razem = 0
    pominiete = {"montowania": 0, "specjalne": 0}
    stos = [(nazwa,)] if stat.S_ISDIR(st_korzenia.st_mode) else []
    while stos:
        if time.monotonic() > termin:
            raise BladPliku("limit-czasu", KOMUNIKAT_CZASU)
        czesci = stos.pop()
        try:
            katalog_fd = _otworz_sciezke(korzen_fd, czesci, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with os.scandir(katalog_fd) as elementy:
                    zawartosc = sorted(((e.name, _stat_elementu(e)) for e in elementy), key=lambda para: para[0])
            finally:
                os.close(katalog_fd)
        except OSError as blad:
            raise eksplorator._odmowa_systemu(blad, "/".join(czesci)) from blad
        for nazwa_elementu, st in zawartosc:
            if st is None:
                continue
            if len(wpisy) >= MAKS_WPISOW:
                raise BladPliku("limit-wpisow", f"W drzewie jest więcej niż {MAKS_WPISOW} wpisów, więc nie spakuję go naraz. Spakuj mniejszy katalog.")
            potomek = (*czesci, nazwa_elementu)
            if stat.S_ISDIR(st.st_mode):
                if st.st_dev != st_korzenia.st_dev:
                    pominiete["montowania"] += 1
                else:
                    stos.append(potomek)
            elif stat.S_ISREG(st.st_mode):
                razem += st.st_size
                if razem > MAKS_DANYCH_B:
                    raise BladPliku("za-duzy", "Dane do spakowania przekraczają limit 2 GiB. Spakuj mniejszy katalog albo pobierz pliki osobno.")
            elif not stat.S_ISLNK(st.st_mode):
                pominiete["specjalne"] += 1
                continue
            wpisy.append(WpisArchiwum(potomek, _nazwa_w_archiwum(potomek), st))
    if stat.S_ISREG(st_korzenia.st_mode):
        razem = st_korzenia.st_size
        if razem > MAKS_DANYCH_B:
            raise BladPliku("za-duzy", "Dane do spakowania przekraczają limit 2 GiB. Pobierz plik bez pakowania.")
    wpisy.sort(key=lambda w: w.nazwa)
    return wpisy, razem, pominiete


def _informacje(wpis: WpisArchiwum, st: os.stat_result) -> zipfile.ZipInfo:
    czas = time.gmtime(max(st.st_mtime, 0))
    data = (czas.tm_year, czas.tm_mon, czas.tm_mday, czas.tm_hour, czas.tm_min, czas.tm_sec)
    if czas.tm_year < PIERWSZY_ROK_ZIP:
        data = (PIERWSZY_ROK_ZIP, 1, 1, 0, 0, 0)
    nazwa = wpis.nazwa + "/" if stat.S_ISDIR(st.st_mode) else wpis.nazwa
    informacje = zipfile.ZipInfo(nazwa, data)
    informacje.create_system = 3
    informacje.external_attr = (st.st_mode & 0xFFFF) << 16 | (TYP_KATALOGU_ZIP if stat.S_ISDIR(st.st_mode) else 0)
    informacje.compress_type = zipfile.ZIP_STORED if not stat.S_ISREG(st.st_mode) else zipfile.ZIP_DEFLATED
    return informacje


def _zapisz_plik(archiwum: zipfile.ZipFile, korzen_fd: int, wpis: WpisArchiwum, termin: float) -> int:
    """Zapisuje zwykły plik w tylu bajtach, ile miał przy otwarciu (rosnący plik nie rozepchnie limitu). Zwraca liczbę bajtów."""
    try:
        deskryptor = _otworz_sciezke(korzen_fd, wpis.czesci, FLAGI_ODCZYTU)
    except FileNotFoundError:
        return 0
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, wpis.nazwa) from blad
    try:
        st = os.fstat(deskryptor)
        if not stat.S_ISREG(st.st_mode):
            return 0
        informacje = _informacje(wpis, st)
        informacje.file_size = st.st_size
        pozostalo = st.st_size
        with archiwum.open(informacje, "w", force_zip64=st.st_size >= zipfile.ZIP64_LIMIT) as cel:
            while pozostalo > 0:
                if time.monotonic() > termin:
                    raise BladPliku("limit-czasu", KOMUNIKAT_CZASU)
                kawalek = os.read(deskryptor, min(eksplorator.KAWALEK_B, pozostalo))
                if not kawalek:
                    break
                cel.write(kawalek)
                pozostalo -= len(kawalek)
        return st.st_size - pozostalo
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, wpis.nazwa) from blad
    finally:
        os.close(deskryptor)


def _zapisz_dowiazanie(archiwum: zipfile.ZipFile, korzen_fd: int, wpis: WpisArchiwum) -> None:
    try:
        rodzic = _otworz_rodzica(korzen_fd, wpis.czesci)
    except FileNotFoundError:
        return
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, wpis.nazwa) from blad
    try:
        cel = os.readlink(wpis.czesci[-1], dir_fd=rodzic)
    except FileNotFoundError:
        return
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, wpis.nazwa) from blad
    finally:
        os.close(rodzic)
    archiwum.writestr(_informacje(wpis, wpis.st), os.fsencode(cel))


def _zapisz_archiwum(plik: Any, korzen_fd: int, wpisy: list[WpisArchiwum], termin: float) -> None:
    with zipfile.ZipFile(plik, "w", allowZip64=True) as archiwum:
        for numer, wpis in enumerate(wpisy):
            if numer % CO_ILE_SPRAWDZAC_CZAS == 0 and time.monotonic() > termin:
                raise BladPliku("limit-czasu", KOMUNIKAT_CZASU)
            if stat.S_ISREG(wpis.st.st_mode):
                _zapisz_plik(archiwum, korzen_fd, wpis, termin)
            elif stat.S_ISDIR(wpis.st.st_mode):
                archiwum.writestr(_informacje(wpis, wpis.st), b"")
            else:
                _zapisz_dowiazanie(archiwum, korzen_fd, wpis)


def _nazwa_archiwum(parametry: dict[str, Any], zrodlo: Wpis) -> str:
    nazwa = nazwa_z_parametrow(parametry, zrodlo.nazwa + ROZSZERZENIE)
    return nazwa if nazwa.lower().endswith(ROZSZERZENIE) else eksplorator.nazwa_pliku(nazwa + ROZSZERZENIE)


def spakuj(parametry: dict[str, Any], zasady: ZasadyKosza, korzenie: list[Korzen]) -> dict[str, Any]:
    termin = time.monotonic() + LIMIT_PAKOWANIA_S
    with contextlib.ExitStack() as stos:
        zrodlo = zrodlo_wpisu(stos, parametry, korzenie)
        st = zrodlo.st
        if stat.S_ISLNK(st.st_mode):
            raise BladPliku("nie-plik", f"{zrodlo.sciezka} jest dowiązaniem. Wskaż wpis, na który wskazuje.")
        if jest_pseudosystemem(zrodlo.sciezka):
            raise BladPliku("nie-plik", f"{zrodlo.sciezka} leży w systemie pseudoplików, więc nie ma stałej zawartości do spakowania.")
        if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
            raise BladPliku("nie-plik", f"{zrodlo.sciezka} nie jest plikiem ani katalogiem.")
        katalog = katalog_docelowy(stos, parametry["katalog"], korzenie) if parametry.get("katalog") else zrodlo.katalog
        miejsce = rozwiaz_miejsce(katalog, _nazwa_archiwum(parametry, zrodlo), konflikt_z_parametrow(parametry), True, "spakowane")
        if isinstance(miejsce, dict):
            return {"sciezka": zrodlo.sciezka, **miejsce}
        if miejsce.zamien:
            sprawdz_zamiane(zrodlo, miejsce)
        nazwa_tymczasowa = f".{miejsce.nazwa}.danaco-pakowanie-{os.getpid()}"
        wpisy, razem, pominiete = _zbierz(zrodlo.katalog.fd, zrodlo.nazwa, st, termin)
        wolne = os.statvfs(katalog.dostep())
        if razem + ZAPAS_MIEJSCA_B > wolne.f_bavail * wolne.f_frsize:
            raise BladPliku("brak-miejsca", f"Za mało miejsca na dysku w {katalog.rzeczywista}, żeby spakować {zrodlo.nazwa}.")
        tymczasowy = katalog.dostep(nazwa_tymczasowa)
        try:
            deskryptor = os.open(nazwa_tymczasowa, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, PRAWA_ARCHIWUM, dir_fd=katalog.fd)
            with os.fdopen(deskryptor, "wb") as plik:
                _zapisz_archiwum(plik, zrodlo.katalog.fd, wpisy, termin)
                plik.flush()
                os.fsync(plik.fileno())
                rozmiar = os.fstat(plik.fileno()).st_size
            if miejsce.zamien:
                zastap_wskazany(miejsce, zasady, tymczasowy)
            przemianuj_bez_nadpisania(tymczasowy, miejsce.dostep)
        except OSError as blad:
            _usun_tymczasowy(tymczasowy)
            raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
        except BaseException:
            _usun_tymczasowy(tymczasowy)
            raise
        return {"status": "spakowano", "sciezka": zrodlo.sciezka, "cel": miejsce.sciezka, "rozmiar_b": rozmiar, "wpisy": len(wpisy),
                "dane_zrodlowe_b": razem, "pominiete": pominiete, **({"zastapiono": True} if miejsce.zamien else {})}


def _usun_tymczasowy(sciezka: str) -> None:
    with contextlib.suppress(FileNotFoundError):
        os.unlink(sciezka)

