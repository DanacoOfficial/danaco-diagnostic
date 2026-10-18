"""Pakowanie pliku lub katalogu do archiwum ZIP obok źródła albo w wybranym katalogu na tym samym serwerze (operacja `spakuj`).

Działa jak reszta eksploratora (`danaco-diagnostic pliki <operacja> -`, jako root). Archiwum powstaje pod nazwą tymczasową w
katalogu docelowym i dopiero gotowe trafia na swoje miejsce, więc nie powstaje nigdy niepełny plik pod docelową nazwą. Dowiązania
są zapisywane jako dowiązania (bez podążania za nimi), pliki specjalne są pomijane, a katalogi na innych systemach plików
zapisują się jako puste. Archiwum zawsze należy do konta, na którym działa program (root), z prawami 0600: zawiera treść plików
niezależnie od ich praw, więc nie dziedziczy ani praw źródła, ani właściciela katalogu docelowego.

Katalog nadrzędny źródła i katalog docelowy są otwierane raz jako deskryptory, a drzewo źródła jest przechodzone i czytane przez
`openat` z `O_NOFOLLOW` na każdym członie ścieżki (`_otworz_sciezke`), więc podmiana podkatalogu na dowiązanie w trakcie pakowania
kończy się odmową zamiast odczytu cudzych plików. Limity: rozmiar danych źródłowych, liczba wpisów i jeden termin czasu na całość.
Konflikt nazwy jak przy kopiowaniu. Z parametrem `nazwy` jedno archiwum obejmuje kilka wpisów jednego katalogu (zaznaczonych w
eksploratorze); limity liczą się wtedy łącznie.
"""

import contextlib
import os
import stat
import time
import zipfile
from dataclasses import dataclass
from typing import Any

from ...wspolne.sciezki import FLAGI_KATALOGU, BladPliku
from ...wspolne.zasady_kosza import ZasadyKosza
from . import eksplorator
from .kopiowanie import (
    Wpis,
    jest_pseudosystemem,
    katalog_docelowy,
    konflikt_z_parametrow,
    nazwa_z_parametrow,
    poza_koszem_na_deskryptorze,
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
OSTATNI_ROK_ZIP = 2107
CO_ILE_SPRAWDZAC_CZAS = 64
TYP_KATALOGU_ZIP = 0x10
PRAWA_ARCHIWUM = 0o600
FLAGI_ODCZYTU = os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY
KOMUNIKAT_CZASU = "Pakowanie trwa zbyt długo. Spakuj mniejszy katalog."
# Wpisy zaznaczone w jednym katalogu eksploratora (parametr `nazwy`) i nazwa archiwum, gdy pakowany jest wybór z katalogu głównego.
MAKS_NAZW = 1000
NAZWA_ARCHIWUM_KORZENIA = "archiwum"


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
    # Format ZIP nie niesie strefy czasu, więc czas wpisu jest czasem lokalnym serwera: po rozpakowaniu na komputerze w tej samej strefie
    # pliki mają tę samą godzinę co na serwerze (z `gmtime` były wcześniejsze o 1–2 godziny).
    czas = time.localtime(max(st.st_mtime, 0))
    data = (czas.tm_year, czas.tm_mon, czas.tm_mday, czas.tm_hour, czas.tm_min, czas.tm_sec)
    if czas.tm_year < PIERWSZY_ROK_ZIP:
        data = (PIERWSZY_ROK_ZIP, 1, 1, 0, 0, 0)
    elif czas.tm_year > OSTATNI_ROK_ZIP:
        data = (OSTATNI_ROK_ZIP, 12, 31, 23, 59, 58)  # ZIP nie zapisze późniejszej daty; plik z datą z przyszłości też da się spakować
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


def _nazwa_archiwum(parametry: dict[str, Any], domyslna: str) -> str:
    # Domyślna nazwa (nazwa źródła) o prawie maksymalnej długości jest skracana, żeby z rozszerzeniem mieściła się w limicie nazwy pliku.
    maks = eksplorator.MAKS_DLUGOSC_NAZWY - len(ROZSZERZENIE) - 1
    if len(domyslna.encode("utf-8", "surrogateescape")) > maks:
        domyslna = domyslna.encode("utf-8", "surrogateescape")[:maks].decode("utf-8", "ignore")
    nazwa = nazwa_z_parametrow(parametry, domyslna + ROZSZERZENIE)
    return nazwa if nazwa.lower().endswith(ROZSZERZENIE) else eksplorator.nazwa_pliku(nazwa + ROZSZERZENIE)


def _sprawdz_zrodlo(zrodlo: Wpis) -> None:
    st = zrodlo.st
    if stat.S_ISLNK(st.st_mode):
        raise BladPliku("nie-plik", f"{zrodlo.sciezka} jest dowiązaniem. Wskaż wpis, na który wskazuje.")
    if jest_pseudosystemem(zrodlo.sciezka):
        raise BladPliku("nie-plik", f"{zrodlo.sciezka} leży w systemie pseudoplików, więc nie ma stałej zawartości do spakowania.")
    if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
        raise BladPliku("nie-plik", f"{zrodlo.sciezka} nie jest plikiem ani katalogiem.")


def _zrodla(stos: contextlib.ExitStack, parametry: dict[str, Any], korzenie: list[Korzen]) -> tuple[list[Wpis], str]:
    """Wpisy do spakowania i nazwa archiwum bez rozszerzenia. Bez `nazwy`: jeden wpis `sciezka`. Z `nazwy`: wpisy o tych nazwach w katalogu
    `sciezka` (zaznaczone w eksploratorze), wszystkie otwarte względem jednego deskryptora tego katalogu."""
    if "nazwy" not in parametry:
        zrodlo = zrodlo_wpisu(stos, parametry, korzenie)
        return [zrodlo], zrodlo.nazwa
    nazwy = parametry.get("nazwy")
    if not isinstance(nazwy, list) or not nazwy or len(nazwy) > MAKS_NAZW:
        raise BladPliku("dane-niepoprawne", f"Wskaż od 1 do {MAKS_NAZW} wpisów do spakowania.")
    katalog = katalog_docelowy(stos, parametry.get("sciezka"), korzenie)
    zrodla: list[Wpis] = []
    for nazwa in dict.fromkeys(eksplorator.nazwa_pliku(n) for n in nazwy):
        try:
            st = os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False)
        except OSError as blad:
            raise eksplorator._odmowa_systemu(blad, katalog.opis(nazwa)) from blad
        # Jak przy jednym źródle: zaznaczony wpis nie może być koszem (np. katalog kosza wśród wpisów katalogu głównego serwera).
        poza_koszem_na_deskryptorze(katalog, st, korzenie)
        zrodla.append(Wpis(katalog, nazwa, st))
    return zrodla, os.path.basename(katalog.rzeczywista) or NAZWA_ARCHIWUM_KORZENIA


def spakuj(parametry: dict[str, Any], zasady: ZasadyKosza, korzenie: list[Korzen]) -> dict[str, Any]:
    termin = time.monotonic() + LIMIT_PAKOWANIA_S
    with contextlib.ExitStack() as stos:
        zrodla, domyslna = _zrodla(stos, parametry, korzenie)
        for zrodlo in zrodla:
            _sprawdz_zrodlo(zrodlo)
        katalog_zrodel = zrodla[0].katalog
        opis = zrodla[0].sciezka if "nazwy" not in parametry else katalog_zrodel.rzeczywista
        katalog = katalog_docelowy(stos, parametry["katalog"], korzenie) if parametry.get("katalog") else katalog_zrodel
        miejsce = rozwiaz_miejsce(katalog, _nazwa_archiwum(parametry, domyslna), konflikt_z_parametrow(parametry), True, "spakowane")
        if isinstance(miejsce, dict):
            return {"sciezka": opis, **miejsce}
        if miejsce.zamien:
            for zrodlo in zrodla:
                sprawdz_zamiane(zrodlo, miejsce)
        nazwa_tymczasowa = eksplorator.nazwa_tymczasowa(miejsce.nazwa, "danaco-pakowanie")
        wpisy: list[WpisArchiwum] = []
        razem = 0
        pominiete = {"montowania": 0, "specjalne": 0}
        for zrodlo in zrodla:
            czesciowe, rozmiar_czesci, pominiete_czesci = _zbierz(katalog_zrodel.fd, zrodlo.nazwa, zrodlo.st, termin)
            wpisy += czesciowe
            razem += rozmiar_czesci
            for klucz, liczba in pominiete_czesci.items():
                pominiete[klucz] += liczba
            if len(wpisy) > MAKS_WPISOW:
                raise BladPliku("limit-wpisow", f"W zaznaczonych wpisach jest więcej niż {MAKS_WPISOW} plików i katalogów, więc nie spakuję ich naraz. Zaznacz mniej.")
            if razem > MAKS_DANYCH_B:
                raise BladPliku("za-duzy", "Dane do spakowania przekraczają limit 2 GiB. Zaznacz mniej albo pobierz pliki osobno.")
        wpisy.sort(key=lambda w: w.nazwa)
        wolne = os.statvfs(katalog.dostep())
        if razem + ZAPAS_MIEJSCA_B > wolne.f_bavail * wolne.f_frsize:
            raise BladPliku("brak-miejsca", f"Za mało miejsca na dysku w {katalog.rzeczywista}, żeby spakować {domyslna}.")
        tymczasowy = katalog.dostep(nazwa_tymczasowa)
        try:
            deskryptor = os.open(nazwa_tymczasowa, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, PRAWA_ARCHIWUM, dir_fd=katalog.fd)
            with os.fdopen(deskryptor, "wb") as plik:
                _zapisz_archiwum(plik, katalog_zrodel.fd, wpisy, termin)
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
        return {"status": "spakowano", "sciezka": opis, **({"nazwy": [z.nazwa for z in zrodla]} if "nazwy" in parametry else {}),
                "cel": miejsce.sciezka, "rozmiar_b": rozmiar, "wpisy": len(wpisy),
                "dane_zrodlowe_b": razem, "pominiete": pominiete, **({"zastapiono": True} if miejsce.zamien else {})}


def _usun_tymczasowy(sciezka: str) -> None:
    with contextlib.suppress(FileNotFoundError):
        os.unlink(sciezka)

