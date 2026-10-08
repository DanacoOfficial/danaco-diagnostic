"""Pakowanie pliku lub katalogu do archiwum ZIP obok źródła albo w wybranym katalogu na tym samym serwerze (operacja `spakuj`).

Działa jak reszta eksploratora (`danaco-diagnostic pliki <operacja> -`, jako root). Archiwum powstaje pod nazwą tymczasową w
katalogu docelowym i dopiero gotowe trafia na swoje miejsce, więc nie powstaje nigdy niepełny plik pod docelową nazwą. Dowiązania
są zapisywane jako dowiązania (bez podążania za nimi), pliki specjalne są pomijane, a katalogi na innych systemach plików
zapisują się jako puste. Limity: rozmiar danych źródłowych, liczba wpisów i czas. Konflikt nazwy jak przy kopiowaniu.
"""

import os
import stat
import time
import zipfile
from dataclasses import dataclass
from typing import Any

from . import eksplorator
from .eksplorator import BladPliku, ZasadyKosza
from .kopiowanie import (
    PODPOWIEDZ_ZAMIANY,
    Miejsce,
    jest_pseudosystemem,
    katalog_docelowy,
    konflikt_z_parametrow,
    nazwa_z_parametrow,
    rozwiaz_miejsce,
    zrodlo_wpisu,
)
from .kosz_wpisy import Korzen, przemianuj_bez_nadpisania, zastap_obecny

OPERACJA = "spakuj"
MAKS_DANYCH_B = 2 * 1024 ** 3
MAKS_WPISOW = 100_000
LIMIT_PAKOWANIA_S = 900
ZAPAS_MIEJSCA_B = 256 * 1024 ** 2
ROZSZERZENIE = ".zip"
PIERWSZY_ROK_ZIP = 1980
CO_ILE_SPRAWDZAC_CZAS = 64
TYP_KATALOGU_ZIP = 0x10
PRAWA_PRYWATNE = 0o600
PRAWA_ZWYKLE = 0o644


@dataclass(frozen=True)
class WpisArchiwum:
    sciezka: str
    nazwa: str
    st: os.stat_result


def _nazwa_w_archiwum(korzen: str, sciezka: str) -> str:
    wzgledna = os.path.join(os.path.basename(korzen), os.path.relpath(sciezka, korzen)) if sciezka != korzen else os.path.basename(korzen)
    return wzgledna.replace(os.sep, "/").encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def _zbierz(korzen: str, st_korzenia: os.stat_result) -> tuple[list[WpisArchiwum], int, dict[str, int]]:
    """Wpisy do zapisania w kolejności nazw, suma rozmiarów plików i liczby pominiętych. Przekroczenie limitu to odmowa, nie skrócenie."""
    wpisy = [WpisArchiwum(korzen, _nazwa_w_archiwum(korzen, korzen), st_korzenia)]
    razem = 0
    pominiete = {"montowania": 0, "specjalne": 0}
    stos = [korzen] if stat.S_ISDIR(st_korzenia.st_mode) else []
    while stos:
        katalog = stos.pop()
        try:
            with os.scandir(katalog) as elementy:
                zawartosc = sorted(elementy, key=lambda e: e.name)
        except OSError as blad:
            raise eksplorator._odmowa_systemu(blad, katalog) from blad
        for element in zawartosc:
            try:
                st = element.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            except OSError as blad:
                raise eksplorator._odmowa_systemu(blad, element.path) from blad
            if len(wpisy) >= MAKS_WPISOW:
                raise BladPliku("limit-wpisow", f"W drzewie jest więcej niż {MAKS_WPISOW} wpisów, więc nie spakuję go naraz. Spakuj mniejszy katalog.")
            if stat.S_ISDIR(st.st_mode):
                if st.st_dev != st_korzenia.st_dev:
                    pominiete["montowania"] += 1
                else:
                    stos.append(element.path)
            elif stat.S_ISREG(st.st_mode):
                razem += st.st_size
                if razem > MAKS_DANYCH_B:
                    raise BladPliku("za-duzy", "Dane do spakowania przekraczają limit 2 GiB. Spakuj mniejszy katalog albo pobierz pliki osobno.")
            elif not stat.S_ISLNK(st.st_mode):
                pominiete["specjalne"] += 1
                continue
            wpisy.append(WpisArchiwum(element.path, _nazwa_w_archiwum(korzen, element.path), st))
    if stat.S_ISREG(st_korzenia.st_mode):
        razem = st_korzenia.st_size
        if razem > MAKS_DANYCH_B:
            raise BladPliku("za-duzy", "Dane do spakowania przekraczają limit 2 GiB. Pobierz plik bez pakowania.")
    wpisy.sort(key=lambda w: w.nazwa)
    return wpisy, razem, pominiete


def _informacje(wpis: WpisArchiwum) -> zipfile.ZipInfo:
    czas = time.gmtime(max(wpis.st.st_mtime, 0))
    data = (czas.tm_year, czas.tm_mon, czas.tm_mday, czas.tm_hour, czas.tm_min, czas.tm_sec)
    if czas.tm_year < PIERWSZY_ROK_ZIP:
        data = (PIERWSZY_ROK_ZIP, 1, 1, 0, 0, 0)
    nazwa = wpis.nazwa + "/" if stat.S_ISDIR(wpis.st.st_mode) else wpis.nazwa
    informacje = zipfile.ZipInfo(nazwa, data)
    informacje.create_system = 3
    informacje.external_attr = (wpis.st.st_mode & 0xFFFF) << 16 | (TYP_KATALOGU_ZIP if stat.S_ISDIR(wpis.st.st_mode) else 0)
    informacje.compress_type = zipfile.ZIP_STORED if not stat.S_ISREG(wpis.st.st_mode) else zipfile.ZIP_DEFLATED
    return informacje


def _zapisz_plik(archiwum: zipfile.ZipFile, wpis: WpisArchiwum, termin: float) -> int:
    """Zapisuje zwykły plik w tylu bajtach, ile miał przy otwarciu (rosnący plik nie rozepchnie limitu). Zwraca liczbę bajtów."""
    try:
        deskryptor = os.open(wpis.sciezka, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY)
    except FileNotFoundError:
        return 0
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, wpis.sciezka) from blad
    try:
        st = os.fstat(deskryptor)
        if not stat.S_ISREG(st.st_mode):
            return 0
        informacje = _informacje(WpisArchiwum(wpis.sciezka, wpis.nazwa, st))
        informacje.file_size = st.st_size
        pozostalo = st.st_size
        with archiwum.open(informacje, "w", force_zip64=st.st_size >= zipfile.ZIP64_LIMIT) as cel:
            while pozostalo > 0:
                if time.monotonic() > termin:
                    raise BladPliku("limit-czasu", "Pakowanie trwa zbyt długo. Spakuj mniejszy katalog.")
                kawalek = os.read(deskryptor, min(eksplorator.KAWALEK_B, pozostalo))
                if not kawalek:
                    break
                cel.write(kawalek)
                pozostalo -= len(kawalek)
        return st.st_size - pozostalo
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, wpis.sciezka) from blad
    finally:
        os.close(deskryptor)


def _zapisz_archiwum(plik: Any, wpisy: list[WpisArchiwum], termin: float) -> None:
    with zipfile.ZipFile(plik, "w", allowZip64=True) as archiwum:
        for numer, wpis in enumerate(wpisy):
            if numer % CO_ILE_SPRAWDZAC_CZAS == 0 and time.monotonic() > termin:
                raise BladPliku("limit-czasu", "Pakowanie trwa zbyt długo. Spakuj mniejszy katalog.")
            if stat.S_ISREG(wpis.st.st_mode):
                _zapisz_plik(archiwum, wpis, termin)
            elif stat.S_ISDIR(wpis.st.st_mode):
                archiwum.writestr(_informacje(wpis), b"")
            else:
                try:
                    cel = os.readlink(wpis.sciezka)
                except FileNotFoundError:
                    continue
                except OSError as blad:
                    raise eksplorator._odmowa_systemu(blad, wpis.sciezka) from blad
                archiwum.writestr(_informacje(wpis), os.fsencode(cel))


def _miejsce_archiwum(parametry: dict[str, Any], zrodlo: str, korzenie: list[Korzen]) -> tuple[str, Miejsce | dict[str, Any]]:
    katalog = katalog_docelowy(parametry["katalog"] if parametry.get("katalog") else os.path.dirname(zrodlo), korzenie)
    nazwa = nazwa_z_parametrow(parametry, os.path.basename(zrodlo) + ROZSZERZENIE)
    if not nazwa.lower().endswith(ROZSZERZENIE):
        nazwa = eksplorator.nazwa_pliku(nazwa + ROZSZERZENIE)
    return katalog, rozwiaz_miejsce(katalog, nazwa, konflikt_z_parametrow(parametry), True, "spakowane")


def spakuj(parametry: dict[str, Any], zasady: ZasadyKosza, korzenie: list[Korzen]) -> dict[str, Any]:
    zrodlo, st = zrodlo_wpisu(parametry, korzenie)
    if stat.S_ISLNK(st.st_mode):
        raise BladPliku("nie-plik", f"{zrodlo} jest dowiązaniem. Wskaż wpis, na który wskazuje.")
    if jest_pseudosystemem(zrodlo):
        raise BladPliku("nie-plik", f"{zrodlo} leży w systemie pseudoplików, więc nie ma stałej zawartości do spakowania.")
    if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
        raise BladPliku("nie-plik", f"{zrodlo} nie jest plikiem ani katalogiem.")
    katalog, miejsce = _miejsce_archiwum(parametry, zrodlo, korzenie)
    if isinstance(miejsce, dict):
        return {"sciezka": zrodlo, **miejsce}
    if miejsce.zamien and os.path.realpath(miejsce.sciezka) == os.path.realpath(zrodlo):
        raise BladPliku("to-samo-miejsce", "Archiwum nie może zastąpić pakowanego wpisu. Wybierz inną nazwę.")
    tymczasowy = os.path.join(katalog, f".{miejsce.nazwa}.danaco-pakowanie-{os.getpid()}")
    wpisy, razem, pominiete = _zbierz(zrodlo, st)
    wolne = os.statvfs(katalog)
    if razem + ZAPAS_MIEJSCA_B > wolne.f_bavail * wolne.f_frsize:
        raise BladPliku("brak-miejsca", f"Za mało miejsca na dysku w {katalog}, żeby spakować {os.path.basename(zrodlo)}.")
    prawa = PRAWA_ZWYKLE if st.st_mode & 0o004 else PRAWA_PRYWATNE
    termin = time.monotonic() + LIMIT_PAKOWANIA_S
    try:
        deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, PRAWA_PRYWATNE)
        with os.fdopen(deskryptor, "wb") as plik:
            _zapisz_archiwum(plik, wpisy, termin)
            plik.flush()
            wlasciciel = os.stat(katalog)
            os.fchown(plik.fileno(), wlasciciel.st_uid, wlasciciel.st_gid)
            os.fchmod(plik.fileno(), prawa)
            os.fsync(plik.fileno())
            rozmiar = os.fstat(plik.fileno()).st_size
        if miejsce.zamien:
            zastap_obecny(miejsce.sciezka, zasady, tymczasowy, PODPOWIEDZ_ZAMIANY)
        przemianuj_bez_nadpisania(tymczasowy, miejsce.sciezka)
    except OSError as blad:
        _usun_tymczasowy(tymczasowy)
        raise eksplorator._odmowa_systemu(blad, miejsce.sciezka) from blad
    except BaseException:
        _usun_tymczasowy(tymczasowy)
        raise
    return {"status": "spakowano", "sciezka": zrodlo, "cel": miejsce.sciezka, "rozmiar_b": rozmiar, "wpisy": len(wpisy),
            "dane_zrodlowe_b": razem, "pominiete": pominiete, **({"zastapiono": True} if miejsce.zamien else {})}


def _usun_tymczasowy(sciezka: str) -> None:
    if os.path.lexists(sciezka):
        os.unlink(sciezka)

