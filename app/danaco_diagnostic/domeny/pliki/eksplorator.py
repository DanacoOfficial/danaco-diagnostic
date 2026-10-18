"""Operacje eksploratora plików na tym serwerze: lista katalogu, odczyt i zapis pliku tekstowego, nowy katalog, zmiana
nazwy, usunięcie do kosza, pobranie i wysłanie pliku, szukanie.

Uruchamiane jako `danaco-diagnostic pliki <operacja> -` (parametry JSON w pierwszym wierszu wejścia, dalsze bajty to dane operacji) z uprawnieniami roota: na serwerze naprawczym
przez `systemd-run` (poza sandboxem usługi), na pozostałych przez SSH z serwera naprawczego (`sudo -n`). Wynik to JSON na stdout, odmowa to JSON
`{"kod", "komunikat"}` na stderr i kod wyjścia 2. O koszu decyduje nakładka rm serwera (`rm_kosz`), a operacje zmieniające
działają na deskryptorach katalogów otwartych bez podążania za dowiązaniami.

Prymitywy ścieżek (bezpieczne otwieranie katalogów, tożsamości, obiekty krytyczne, zapis obok, odmowy z błędów systemu) leżą w
`wspolne/sciezki.py`, zasady kosza w `wspolne/zasady_kosza.py`, a rozpoznanie i sprawdzanie plików krytycznych w `pliki_krytyczne.py`;
ten moduł reeksportuje je (lista `__all__`), bo klienci dawnej ścieżki `danaco_diagnostic.eksplorator` importują je stąd — do fali 3.
"""

import contextlib
import json
import mimetypes
import os
import re
import secrets
import stat
import subprocess
import sys
import time
from collections.abc import Callable
from typing import Any, BinaryIO

from ...wspolne.sciezki import (
    ATRYBUTY_POMIJANE_BLEDY, AT_FDCWD, BladPliku, FLAGI_KATALOGU, KATALOGI_KRYTYCZNE, KATALOGI_KRYTYCZNE_WZORCE, KAWALEK_B,
    KORZEN_SYSTEMU, Katalog, MAKS_DLUGOSC_NAZWY, MAKS_DLUGOSC_SCIEZKI, MAKS_PRZODKOW, NAZWA_KATALOGU_PROGRAMOW,
    NAZWA_KATALOGU_USLUG, OPISY_BLEDOW_SYSTEMU, RENAME_NOREPLACE, SUFIKS_USUNIETEGO, Tozsamosc, WZORZEC_KORZENIA_DANACO,
    WZORZEC_SUROGATOW, ZbiorKrytycznych, _grupa, _iso, _katalog_krytyczny, _konto, _kopiuj_atrybuty_rozszerzone,
    _krytyczna_tekstowo, _otworz_od_korzenia, _pasuje_do_krytycznych, _podmieniony, _staty_przodkow, _tozsamosc_katalogu,
    _tozsamosc_wpisu, _wlasciciel_katalogu, _wpisy_katalogu, _zapisz_obok, _zapisz_w_miejscu, czytelny_tekst,
    krytyczne_w_katalogu, nazwa_pliku, nazwa_tymczasowa, nieczytelny_tekst, obiekt_krytyczny, oczysc_dla_json, otworz_katalog,
    przemianuj_bez_nadpisania, przodkowie, sciezka, sciezka_krytyczna, sciezka_krytyczna_tekstowo, tozsamosc, w_poddrzewie,
    w_poddrzewie_sciezki, wpis_katalogu, wpis_krytyczny, zakoduj_json, zbior_krytycznych, id_montowania, oczysc_wpis,
    odmowa_systemu, punkt_montowania, _id_montowania, _oczysc_wpis, _odmowa_systemu, _punkt_montowania,
)
from ...wspolne.zasady_kosza import (
    KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU, ZasadyKosza, odmow_kosza,
)
from .pliki_krytyczne import KRYTYCZNE, rodzaj_pliku_krytycznego, sprawdz_krytyczny

# Dawna nazwa prywatna: podstawiają ją testy zapisu w repozytorium konfiguracji, a operacje zapisu wołają właśnie tę nazwę (alias do fali 3).
_sprawdz_krytyczny = sprawdz_krytyczny

# Publiczne nazwy modułu i reeksport prymitywów z `wspolne` i `pliki_krytyczne` dla klientów dawnej ścieżki (do fali 3).
__all__ = [
    "ATRYBUTY_POMIJANE_BLEDY", "AT_FDCWD", "BladPliku", "FLAGI_KATALOGU", "KATALOGI_KRYTYCZNE", "KATALOGI_KRYTYCZNE_WZORCE",
    "KAWALEK_B", "KOD_ODMOWY", "KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU", "KORZEN_SYSTEMU", "KRYTYCZNE", "Katalog",
    "LIMIT_SZUKANIA_S", "LIMIT_USUWANIA_S", "MAKS_DLUGOSC_NAZWY", "MAKS_DLUGOSC_SCIEZKI", "MAKS_PRZODKOW", "MAKS_TEKST_B",
    "MAKS_WPISOW", "MAKS_WYNIKOW_SZUKANIA", "NAZWA_KATALOGU_PROGRAMOW", "NAZWA_KATALOGU_USLUG", "OPISY_BLEDOW_SYSTEMU",
    "POMIJANE_PRZY_SZUKANIU", "PRZEDROSTEK_PROBKI_KOSZA", "RENAME_NOREPLACE", "SUFIKS_USUNIETEGO", "TYPY_PODGLADU",
    "Tozsamosc", "WZORZEC_KORZENIA_DANACO", "WZORZEC_SEKRETU", "WZORZEC_SUROGATOW", "WZORZEC_WERSJI", "ZasadyKosza",
    "ZbiorKrytycznych", "_grupa", "_id_montowania", "_iso", "_katalog_krytyczny", "_konto", "_kopiuj_atrybuty_rozszerzone",
    "_krytyczna_tekstowo", "_oczysc_wpis", "_odmowa_systemu", "_otworz_od_korzenia", "_pasuje_do_krytycznych", "_podmieniony",
    "_punkt_montowania", "_staty_przodkow", "_tozsamosc_katalogu", "_tozsamosc_wpisu", "_wlasciciel_katalogu",
    "_wpisy_katalogu", "_zapisz_obok", "_zapisz_w_miejscu", "czytelny_tekst", "id_montowania", "katalog",
    "krytyczne_w_katalogu", "lista", "main", "nazwa_pliku", "nazwa_tymczasowa", "nazwy_zmienia_tylko_zaufany",
    "nieczytelny_tekst", "obiekt_krytyczny", "oczysc_dla_json", "oczysc_wpis", "odmow_kosza", "odmowa_systemu",
    "otworz_katalog", "otworz_zwykly", "pobierz", "przemianuj_bez_nadpisania", "przodkowie", "punkt_montowania",
    "rodzaj_pliku_krytycznego", "sciezka", "sciezka_krytyczna", "sciezka_krytyczna_tekstowo", "sprawdz_krytyczny", "szukaj",
    "tekst", "tozsamosc", "usun", "usun_trwale", "usun_wpis", "w_poddrzewie", "w_poddrzewie_sciezki", "wersja_pliku",
    "wpis_katalogu", "wpis_krytyczny", "wykonaj", "wyslij", "zakoduj_json", "zapisz", "zapisz_w_katalogu", "zbior_krytycznych",
    "zmien_nazwe",
]

MAKS_TEKST_B = 2 * 1024 * 1024


MAKS_WPISOW = 5000


LIMIT_USUWANIA_S = 600


KOD_ODMOWY = 2


MAKS_WYNIKOW_SZUKANIA = 500


LIMIT_SZUKANIA_S = 20.0


# Systemy pseudoplikowe pomijane przy szukaniu (ogromne i bez prawdziwych plików).
POMIJANE_PRZY_SZUKANIU = frozenset({"/proc", "/sys", "/dev", "/run"})


# Podgląd w przeglądarce: tylko typy, które przeglądarka pokaże bezpiecznie (bez HTML i SVG ze skryptami).
TYPY_PODGLADU = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp", "image/avif", "image/bmp", "application/pdf"})


# Pusty katalog, który nakładka rm przenosi do kosza zamiast usuwanego wpisu (`_do_kosza_przez_probke`).
PRZEDROSTEK_PROBKI_KOSZA = ".danaco-kosz-probka-"


def _katalog_lub_brak(stos: contextlib.ExitStack, sciezka: str) -> Katalog:
    """Jak `otworz_katalog`, ale plik w miejscu katalogu to też „nie ma” (tak zgłaszały to operacje na ścieżkach)."""
    try:
        return otworz_katalog(stos, sciezka)
    except BladPliku as blad:
        if blad.kod == "nie-katalog":
            raise BladPliku("nie-ma", f"Nie ma katalogu {sciezka}.") from blad
        raise


def _konta_zaufane() -> frozenset[int]:
    return frozenset({0, os.geteuid()})


def _czlon_bezpieczny(katalog_czlonu: os.stat_result, czlon: os.stat_result | None, zaufane: frozenset[int]) -> bool:
    """Czy wpisu `czlon` w katalogu `katalog_czlonu` nie podmieni nikt poza kontami zaufanymi: katalog należy do zaufanego konta i nie ma
    zapisu dla grupy ani innych, albo ma sticky, a wpis należy do zaufanego konta (nieznany wpis nie jest zaufany)."""
    if katalog_czlonu.st_uid not in zaufane:
        return False
    if katalog_czlonu.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return bool(katalog_czlonu.st_mode & stat.S_ISVTX) and czlon is not None and czlon.st_uid in zaufane
    return True


def nazwy_zmienia_tylko_zaufany(katalog: Katalog, wpis: os.stat_result | None = None) -> bool:
    """Czy żadnego członu ścieżki wpisu nie podmieni nikt poza rootem i kontem procesu: ani samego wpisu w jego katalogu (`wpis` to jego
    `lstat`; bez niego katalog z zapisem dla grupy albo innych nie jest zaufany), ani żadnego z przodków (katalogi tych kont, bez zapisu
    dla grupy i innych albo ze sticky i członem zaufanego konta). Tylko taką ścieżkę wolno dać programowi, który rozwiązuje ją od nowa."""
    zaufane = _konta_zaufane()
    staty = _staty_przodkow(katalog.fd)
    if not _czlon_bezpieczny(staty[0], wpis, zaufane):
        return False
    return all(_czlon_bezpieczny(przodek, czlon, zaufane) for czlon, przodek in zip(staty, staty[1:], strict=False))


def _wpis(katalog: str, nazwa: str) -> dict[str, Any]:
    pelna = os.path.join(katalog, nazwa)
    st = os.lstat(pelna)
    wpis: dict[str, Any] = {
        "nazwa": nazwa, "typ": "inny", "rozmiar": None, "zmieniono": _iso(st.st_mtime), "prawa": stat.filemode(st.st_mode),
        "wlasciciel": _konto(st.st_uid), "grupa": _grupa(st.st_gid),
    }
    if stat.S_ISDIR(st.st_mode):
        wpis["typ"] = "katalog"
    elif stat.S_ISREG(st.st_mode):
        wpis["typ"], wpis["rozmiar"] = "plik", st.st_size
    elif stat.S_ISLNK(st.st_mode):
        wpis["typ"] = "dowiazanie"
        try:
            wpis["cel"] = os.readlink(pelna)
        except OSError:
            wpis["cel"] = None
        wpis["cel_katalog"] = os.path.isdir(pelna)
    return wpis


def _plik_krytyczny(katalog: str, rzeczywisty_katalog: str, wpis: dict[str, Any]) -> bool:
    """Czy wpis listy to plik krytyczny (`rodzaj_pliku_krytycznego`: sudoers, sshd, fstab, Caddy, jednostki systemd) pod ścieżką z żądania,
    pod rzeczywistą ścieżką katalogu albo — dla dowiązania — jego celem. Katalogi pomija: sprawdzenie programem narzędziowym dotyczy plików."""
    if wpis["typ"] == "katalog":
        return False
    pelna = os.path.join(katalog, wpis["nazwa"])
    if rodzaj_pliku_krytycznego(pelna) or rodzaj_pliku_krytycznego(os.path.join(rzeczywisty_katalog, wpis["nazwa"])):
        return True
    return wpis["typ"] == "dowiazanie" and rodzaj_pliku_krytycznego(os.path.realpath(pelna)) is not None


def lista(p: str, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    """Wpisy katalogu `p`. Z zasadami kosza każdy wpis ma `poza_koszem`: usunięcie nie przeniesie go do kosza, więc strona od razu
    pokazuje ostrzeżenie o trwałym usunięciu i przycisk „Usuń trwale” zamiast odmowy po pierwszej próbie. Wpis ma `krytyczny`, gdy jest
    krytyczny dla serwera (katalog systemowy albo Danaco) albo jest plikiem krytycznym; strona ostrzega o nim przy usuwaniu, zmianie
    nazwy i zastępowaniu wysłanym plikiem."""
    wpisy = []
    try:
        with os.scandir(p) as katalog:
            for pozycja in katalog:
                try:
                    wpisy.append(_wpis(p, pozycja.name))
                except OSError:
                    continue  # plik zniknął w trakcie czytania katalogu
    except OSError as blad:
        raise odmowa_systemu(blad, p) from blad
    wpisy.sort(key=lambda w: (not (w["typ"] == "katalog" or w.get("cel_katalog")), w["nazwa"].casefold()))
    widoczne = wpisy[:MAKS_WPISOW]
    krytyczne = krytyczne_w_katalogu(p, [w["nazwa"] for w in widoczne])
    rzeczywisty = os.path.realpath(p)
    for w in widoczne:
        w["krytyczny"] = w["nazwa"] in krytyczne or _plik_krytyczny(p, rzeczywisty, w)
        if kosz is not None:
            w["poza_koszem"] = not kosz.do_kosza(os.path.join(p, w["nazwa"]))
        oczysc_wpis(w)
    return {"sciezka": p, "wpisy": widoczne, "razem": len(wpisy), "obcieto": len(wpisy) > MAKS_WPISOW}


def _plik_zwykly(p: str) -> os.stat_result:
    try:
        st = os.stat(p)
    except OSError as blad:
        raise odmowa_systemu(blad, p) from blad
    if not stat.S_ISREG(st.st_mode):
        raise BladPliku("nie-plik", f"{p} nie jest zwykłym plikiem.")
    return st


WZORZEC_WERSJI = re.compile(r"^[0-9]+-[0-9]+-[0-9]+-[0-9]+$")


def wersja_pliku(st: os.stat_result) -> str:
    """Wersja pliku do wykrywania konfliktów: czas zmiany treści, czas zmiany metadanych, i-węzeł i rozmiar. Sam czas zmiany
    treści nie widzi podmiany pliku o tym samym czasie (np. po `cp -p` albo przywróceniu kopii); tekst, bo liczby w JSON
    traciłyby dokładność w przeglądarce (powyżej 2^53)."""
    return f"{st.st_mtime_ns}-{st.st_ctime_ns}-{st.st_ino}-{st.st_size}"


def otworz_zwykly(p: str) -> tuple[BinaryIO, os.stat_result]:
    """Plik zwykły otwarty do odczytu razem z jego `fstat` (z otwartego deskryptora, więc wersja pasuje do czytanej treści). Plik
    podmieniony po sprawdzeniu na kolejkę FIFO albo urządzenie nie zablokuje odczytu (otwarcie bez czekania, odmowa `nie-plik`)."""
    try:
        deskryptor = os.open(p, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)
    except OSError as blad:
        raise odmowa_systemu(blad, p) from blad
    plik = os.fdopen(deskryptor, "rb")
    try:
        st = os.fstat(plik.fileno())
        if not stat.S_ISREG(st.st_mode):
            raise BladPliku("nie-plik", f"{p} nie jest zwykłym plikiem.")
    except BaseException:
        plik.close()
        raise
    return plik, st


def tekst(p: str) -> dict[str, Any]:
    _plik_zwykly(p)
    try:
        plik, st = otworz_zwykly(p)
        with plik:
            if st.st_size > MAKS_TEKST_B:
                raise BladPliku("za-duzy", "Plik jest za duży do edycji na stronie (limit 2 MiB). Pobierz go.")
            dane = plik.read(MAKS_TEKST_B + 1)
    except OSError as blad:
        raise odmowa_systemu(blad, p) from blad
    try:
        if b"\x00" in dane[:8192]:
            raise UnicodeDecodeError("utf-8", b"", 0, 1, "bajt zerowy")
        tresc = dane.decode("utf-8")
    except UnicodeDecodeError as blad:
        raise BladPliku("plik-binarny", "To nie jest plik tekstowy. Możesz go pobrać.") from blad
    wynik = {"sciezka": p, "tresc": tresc, "zmieniono_ns": wersja_pliku(st), "rozmiar": st.st_size}
    if rodzaj_pliku_krytycznego(os.path.realpath(p)) is not None or rodzaj_pliku_krytycznego(p) is not None:
        wynik["krytyczny"] = True
    return wynik


# Nowe pliki z sekretami i konfiguracją programów Danaco dostają 0600.
WZORZEC_SEKRETU = re.compile(r"^/etc/danaco/|\.(env|token|key)$")


def zapisz(p: str, tresc: bytes, zmieniono_ns: str | None, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    """Zapis pliku tekstowego. Istniejący plik nadpisuje tylko, gdy nie zmienił się od odczytu (`zmieniono_ns`);
    bez `zmieniono_ns` tworzy nowy plik i nie nadpisuje istniejącego. Dowiązanie zostaje, zmienia się plik docelowy.
    `zmieniono_ns` to wersja pliku (`wersja_pliku`). Plik krytyczny (sudoers, sshd, fstab, Caddy, jednostki systemd) tylko ostrzega
    w oknie zapisu (zasada: potwierdzenie bez blokad — zaplecze nie wymaga dodatkowego parametru), a przed podmianą przechodzi sprawdzenie
    programem narzędziowym."""
    if len(tresc) > MAKS_TEKST_B:
        raise BladPliku("za-duzy", "Tekst jest za duży (limit 2 MiB).")
    rozwiazany = os.path.realpath(p)
    with contextlib.ExitStack() as stos:
        # Katalog docelowy jest otwarty raz, bez podążania za dowiązaniami: odczyt wersji, kontrola kosza, rozpoznanie pliku
        # krytycznego i sam zapis dotyczą tego samego katalogu, więc podmiana członu ścieżki niczego nie przekieruje.
        katalog = _katalog_lub_brak(stos, os.path.dirname(rozwiazany))
        return zapisz_w_katalogu(katalog, os.path.basename(rozwiazany), p, tresc, zmieniono_ns, kosz)


def zapisz_w_katalogu(katalog: Katalog, nazwa: str, p: str, tresc: bytes, zmieniono_ns: str | None, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    """Zapis `nazwy` w już otwartym katalogu (reguły jak w `zapisz`); `p` to ścieżka z żądania, używana w komunikatach i do
    rozpoznania pliku krytycznego. Wołający, który sam otworzył katalog bez dowiązań, ma gwarancję, że zapis nie wyjdzie poza niego."""
    if len(tresc) > MAKS_TEKST_B:
        raise BladPliku("za-duzy", "Tekst jest za duży (limit 2 MiB).")
    cel = katalog.opis(nazwa)
    try:
        st: os.stat_result | None = os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False)
    except FileNotFoundError:
        st = None
    except OSError as blad:
        raise odmowa_systemu(blad, p) from blad
    if st is not None and stat.S_ISLNK(st.st_mode):
        raise BladPliku("plik-zmieniony", f"Ścieżka {p} zmieniła się w trakcie operacji. Spróbuj jeszcze raz.")
    if st is not None and not stat.S_ISREG(st.st_mode):
        raise BladPliku("nie-plik", f"{p} nie jest zwykłym plikiem.")
    if st is not None and zmieniono_ns is None:
        raise BladPliku("istnieje", f"{p} już istnieje.")
    if st is None and zmieniono_ns is not None:
        raise BladPliku("plik-zmieniony", f"{p} został w międzyczasie usunięty.")
    if st is not None and wersja_pliku(st) != zmieniono_ns:
        raise BladPliku("plik-zmieniony", "Plik zmienił się po otwarciu. Otwórz go ponownie, żeby nie nadpisać zmian.")
    odmow_kosza(katalog, st, kosz)
    rodzaj = rodzaj_pliku_krytycznego(cel) or rodzaj_pliku_krytycznego(p)
    if rodzaj is not None:
        _sprawdz_krytyczny(rodzaj, cel, tresc, p)
    prawa_nowego = 0o600 if WZORZEC_SEKRETU.search(cel) else 0o644
    przez_deskryptor = katalog.dostep(nazwa)
    try:
        _zapisz_obok(przez_deskryptor, _Bajty(tresc), len(tresc), st, "danaco-zapis", prawa_nowego)
        nowy = os.stat(przez_deskryptor)
    except OSError as blad:
        raise odmowa_systemu(blad, p) from blad
    return {"sciezka": p, "zmieniono_ns": wersja_pliku(nowy), "rozmiar": nowy.st_size}


class _Bajty:
    def __init__(self, dane: bytes) -> None:
        self._dane = memoryview(dane)
        self._pozycja = 0

    def read(self, ile: int) -> bytes:
        kawalek = self._dane[self._pozycja:self._pozycja + ile]
        self._pozycja += len(kawalek)
        return bytes(kawalek)


def katalog(p: str, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    """Nowy katalog `p` (0755, właściciel jak katalog nadrzędny). Nazwa przechodzi tę samą kontrolę co nazwa pliku, więc
    za długa nazwa to `nazwa-niepoprawna`, nie błąd systemu."""
    nazwa = nazwa_pliku(os.path.basename(p))
    with contextlib.ExitStack() as stos:
        rodzic = _katalog_lub_brak(stos, os.path.dirname(p))
        odmow_kosza(rodzic, None, kosz)
        try:
            os.mkdir(nazwa, 0o755, dir_fd=rodzic.fd)
            nowy = os.open(nazwa, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=rodzic.fd)
            try:
                wlasciciel = os.fstat(rodzic.fd)
                os.fchown(nowy, wlasciciel.st_uid, wlasciciel.st_gid)
            finally:
                os.close(nowy)
        except OSError as blad:
            raise odmowa_systemu(blad, p) from blad
    return {"sciezka": p}


def _katalog_wpisu(stos: contextlib.ExitStack, p: str) -> Katalog:
    """Katalog nadrzędny wpisu `p` do zmiany albo usunięcia; brak katalogu to brak wpisu."""
    try:
        return otworz_katalog(stos, os.path.dirname(p))
    except BladPliku as blad:
        if blad.kod in ("nie-ma", "nie-katalog"):
            raise BladPliku("nie-ma", f"Nie ma {p}.") from blad
        raise


def zmien_nazwe(p: str, nowa: str, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    nowa_nazwa = nazwa_pliku(nowa)
    with contextlib.ExitStack() as stos:
        rodzic = _katalog_wpisu(stos, p)
        nazwa = os.path.basename(p)
        st = wpis_katalogu(rodzic, nazwa)
        odmow_kosza(rodzic, st, kosz)
        if st is None:
            raise BladPliku("nie-ma", f"Nie ma {p}.")
        cel = os.path.join(os.path.dirname(p), nowa_nazwa)
        if os.path.lexists(rodzic.dostep(nowa_nazwa)):
            raise BladPliku("istnieje", f"{cel} już istnieje.")
        try:
            przemianuj_bez_nadpisania(rodzic.dostep(nazwa), rodzic.dostep(nowa_nazwa))
        except FileExistsError as blad:
            raise BladPliku("istnieje", f"{cel} już istnieje.") from blad
        except OSError as blad:
            raise odmowa_systemu(blad, p) from blad
    return {"sciezka": cel}


def usun_trwale(katalog: Katalog, nazwa: str | list[str], *, wymus: bool = False, limit_s: float = LIMIT_USUWANIA_S) -> subprocess.CompletedProcess[bytes]:
    """`rm -r` wpisu (lub wpisów) z otwartego katalogu: rm pracuje w nim i dostaje same nazwy. `wymus` dodaje `-f`."""
    nazwy = [nazwa] if isinstance(nazwa, str) else nazwa
    return subprocess.run(["/usr/bin/rm", "-rf" if wymus else "-r", "--", *nazwy], cwd=katalog.dostep(), capture_output=True, timeout=limit_s,
                          check=False, stdin=subprocess.DEVNULL)


def _uruchom_nakladke(kosz: ZasadyKosza, sciezka: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run([str(kosz.program), "-r", "--", sciezka], capture_output=True, timeout=LIMIT_USUWANIA_S, check=False, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as blad:
        raise BladPliku("usuwanie-nieudane", f"Nie udało się usunąć {sciezka}.") from blad


def _odmowa_nieudanego(wynik: subprocess.CompletedProcess[bytes], p: str) -> BladPliku:
    opis = wynik.stderr.decode("utf-8", "replace").strip().splitlines()
    return BladPliku("usuwanie-nieudane", (opis[-1] if opis else f"Nie udało się usunąć {p}.")[:300])


def _do_kosza_przez_probke(katalog: Katalog, nazwa: str, st: os.stat_result, kosz: ZasadyKosza, p: str) -> bool:
    """Do kosza przez deskryptory, gdy ścieżkę katalogu może podmienić inne konto. Nakładka dostaje pusty katalog-próbkę utworzony
    obok wpisu (o miejscu w koszu decyduje nadal ona), a otwarty deskryptor próbki pokazuje, dokąd trafiła; wpis idzie tam przez
    `renameat2` z otwartego katalogu. False: nakładka nie przeniosła próbki przemianowaniem (kosz na innym dysku albo wyjątek), więc wpis zostaje."""
    if kosz.korzenie_kosza and os.fstat(katalog.fd).st_dev not in {urzadzenie for urzadzenie, _ in kosz.korzenie_kosza}:
        return False
    # Na innym montowaniu niż kosz nakładka skopiowałaby próbkę (EXDEV) i zostawiła ją w koszu: wtedy bez próbki.
    if kosz.katalogi_koszy and (os.fstat(katalog.fd).st_dev, id_montowania(katalog.fd)) not in _montowania_koszy(kosz):
        return False
    if punkt_montowania(katalog, nazwa):
        raise BladPliku("usuwanie-nieudane", f"Nie można usunąć {p}: to punkt montowania.")
    probka = PRZEDROSTEK_PROBKI_KOSZA + secrets.token_hex(8)
    with contextlib.ExitStack() as stos:
        try:
            os.mkdir(probka, 0o700, dir_fd=katalog.fd)
        except OSError as blad:
            raise odmowa_systemu(blad, p) from blad
        try:
            probka_fd = os.open(probka, FLAGI_KATALOGU, dir_fd=katalog.fd)
        except OSError as blad:
            with contextlib.suppress(OSError):
                os.rmdir(probka, dir_fd=katalog.fd)
            raise odmowa_systemu(blad, p) from blad
        stos.callback(os.close, probka_fd)
        # Także po nieudanej albo przerwanej nakładce: próbka nie zostaje ani obok wpisu, ani w koszu.
        stos.callback(_usun_probke, probka_fd)
        wynik = _uruchom_nakladke(kosz, katalog.opis(probka))
        polozenie = os.readlink(f"/proc/{os.getpid()}/fd/{probka_fd}")
        if polozenie.endswith(SUFIKS_USUNIETEGO):
            if wynik.returncode != 0:
                raise _odmowa_nieudanego(wynik, p)
            return False
        cel_fd = os.open("..", FLAGI_KATALOGU, dir_fd=probka_fd)
        stos.callback(os.close, cel_fd)
        cel = Katalog(cel_fd, os.path.dirname(polozenie))
        nazwa_probki = os.path.basename(polozenie)
        # Próbki nie przeniesie nikt poza nakładką (należy do roota, a do innego katalogu przenosi się katalog tylko z prawem zapisu
        # do niego), ale konto z zapisem do katalogu wpisu może ją przemianować w miejscu: wtedy nie wiadomo, gdzie jest kosz.
        if (os.path.samestat(os.fstat(cel_fd), os.fstat(katalog.fd)) or nazwa_probki.count(probka) != 1
                or (kosz.korzenie_kosza and not w_poddrzewie(cel_fd, None, kosz.korzenie_kosza))):
            raise _odmowa_nieudanego(wynik, p) if wynik.returncode != 0 else BladPliku("usuwanie-nieudane", f"Nie udało się usunąć {p}.")
        przed, _, po = nazwa_probki.partition(probka)
        nazwa_w_koszu = przed + nazwa + po
        try:
            if not os.path.samestat(os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False), st):
                raise BladPliku("plik-zmieniony", f"{p} zmienił się w trakcie operacji. Spróbuj jeszcze raz.")
            przemianuj_bez_nadpisania(katalog.dostep(nazwa), cel.dostep(nazwa_w_koszu))
        except FileNotFoundError as blad:
            raise BladPliku("plik-zmieniony", f"{p} zmienił się w trakcie operacji. Spróbuj jeszcze raz.") from blad
        except OSError as blad:
            raise BladPliku("usuwanie-nieudane", f"Nie udało się przenieść {p} do kosza: {blad.strerror or blad}.") from blad
        if not os.path.samestat(os.stat(nazwa_w_koszu, dir_fd=cel_fd, follow_symlinks=False), st):
            przemianuj_bez_nadpisania(cel.dostep(nazwa_w_koszu), katalog.dostep(nazwa))
            raise BladPliku("plik-zmieniony", f"{p} zmienił się w trakcie operacji. Spróbuj jeszcze raz.")
    return True


def _montowania_koszy(kosz: ZasadyKosza) -> set[tuple[int, str | None]]:
    wynik = set()
    for katalog_kosza in kosz.katalogi_koszy:
        try:
            fd = os.open(katalog_kosza, os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
        except OSError:
            continue
        try:
            wynik.add((os.fstat(fd).st_dev, id_montowania(fd)))
        finally:
            os.close(fd)
    return wynik


def _usun_probke(probka_fd: int) -> None:
    """Pusta próbka usuwana tam, gdzie jest teraz (obok wpisu albo w koszu); próbka już usunięta albo niepusta zostaje."""
    with contextlib.suppress(OSError):
        polozenie = os.readlink(f"/proc/{os.getpid()}/fd/{probka_fd}")
        if polozenie.endswith(SUFIKS_USUNIETEGO):
            return
        rodzic = os.open("..", FLAGI_KATALOGU, dir_fd=probka_fd)
        try:
            nazwa = os.path.basename(polozenie)
            if os.path.samestat(os.stat(nazwa, dir_fd=rodzic, follow_symlinks=False), os.fstat(probka_fd)):
                os.rmdir(nazwa, dir_fd=rodzic)
        finally:
            os.close(rodzic)


def usun_wpis(katalog: Katalog, nazwa: str, kosz: ZasadyKosza, *, trwale: bool = False, sciezka: str | None = None) -> dict[str, Any]:
    """Usunięcie wpisu `nazwa` z otwartego katalogu: do kosza według reguł nakładki rm serwera (`ZasadyKosza`), a gdy wpis nie trafi
    do kosza, bez `trwale` odmowa `bez-kosza` (strona pyta wtedy osobno o trwałe usunięcie). Ścieżkę tekstową dostaje nakładka tylko
    wtedy, gdy nikt poza rootem nie może podmienić żadnego jej członu — także samego wpisu w jego katalogu (`nazwy_zmienia_tylko_zaufany`);
    inaczej do kosza trafia próbka (`_do_kosza_przez_probke`). `sciezka`
    to ścieżka z żądania: tuż przed usunięciem sprawdzam, że nadal wskazuje ten sam wpis. Katalog pod innym montowaniem tego samego dysku
    co kosz (alias `/danaco`) jest otwierany przez montowanie kosza, a nakładka zapisuje w koszu ścieżkę rzeczywistą."""
    p = sciezka or katalog.opis(nazwa)
    st = wpis_katalogu(katalog, nazwa)
    odmow_kosza(katalog, st, kosz)
    if st is None:
        raise BladPliku("nie-ma", f"Nie ma {p}.")
    # Serwer bez nakładki kosza (np. dodany przyciskiem „Dodaj serwer”): usuwanie tylko trwałe, po osobnym potwierdzeniu.
    ma_kosz = kosz.program is not None and os.access(kosz.program, os.X_OK)
    with contextlib.ExitStack() as stos:
        if ma_kosz and kosz.katalogi_koszy and kosz.przez_montowanie_kosza is not None:
            katalog = kosz.przez_montowanie_kosza(stos, katalog, kosz.katalogi_koszy) or katalog
        return _usun_z_katalogu(katalog, nazwa, st, kosz, ma_kosz, trwale, sciezka, p)


def _usun_z_katalogu(katalog: Katalog, nazwa: str, st: os.stat_result, kosz: ZasadyKosza, ma_kosz: bool, trwale: bool, sciezka: str | None,
                     p: str) -> dict[str, Any]:
    rzeczywista = katalog.opis(nazwa)
    do_kosza = ma_kosz and kosz.do_kosza(rzeczywista)
    if not do_kosza and not trwale:
        powod = "na tym serwerze nie ma kosza" if not ma_kosz else "nie trafi do kosza na tym serwerze"
        raise BladPliku("bez-kosza", f"{p}: {powod} — usunięcie byłoby trwałe.")
    try:
        ten_sam_wpis = os.path.samestat(os.lstat(sciezka) if sciezka is not None else os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False), st)
    except OSError:
        ten_sam_wpis = False
    if not ten_sam_wpis:
        raise BladPliku("plik-zmieniony", f"{p} zmienił się w trakcie operacji. Spróbuj jeszcze raz.")
    if do_kosza and nazwy_zmienia_tylko_zaufany(katalog, st):
        wynik = _uruchom_nakladke(kosz, rzeczywista)
    elif do_kosza and _do_kosza_przez_probke(katalog, nazwa, st, kosz, p):
        return {"sciezka": p, "kosz": True}
    elif do_kosza and not trwale:
        raise BladPliku("bez-kosza", f"{p}: nie trafi bezpiecznie do kosza na tym serwerze (innym kontom wolno zmieniać jego katalog) — usunięcie byłoby trwałe.")
    else:
        do_kosza = False
        try:
            wynik = usun_trwale(katalog, nazwa)
        except (OSError, subprocess.TimeoutExpired) as blad:
            raise BladPliku("usuwanie-nieudane", f"Nie udało się usunąć {p}.") from blad
    if wynik.returncode != 0 or os.path.lexists(katalog.dostep(nazwa)):
        raise _odmowa_nieudanego(wynik, p)
    return {"sciezka": p, "kosz": do_kosza}


def usun(p: str, kosz: ZasadyKosza, trwale: bool = False) -> dict[str, Any]:
    """`usun_wpis` dla ścieżki z żądania (katalog nadrzędny otwierany przez `otworz_katalog`)."""
    with contextlib.ExitStack() as stos:
        return usun_wpis(_katalog_wpisu(stos, p), os.path.basename(p), kosz, trwale=trwale, sciezka=p)


def _montowanie_katalogu(sciezka_katalogu: str) -> str | None:
    """Identyfikator montowania katalogu (`id_montowania`) albo None, gdy katalogu nie da się otworzyć bez podążania za dowiązaniem."""
    try:
        fd = os.open(sciezka_katalogu, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return None
    try:
        return id_montowania(fd)
    finally:
        os.close(fd)


def _przeszukiwac(sciezka_katalogu: str, montowanie_startu: str | None) -> bool:
    """Czy szukanie ma wejść do podkatalogu: pomija systemy pseudoplikowe (także pod inną ścieżką — porównanie po `realpath`) i katalogi
    na innym montowaniu niż katalog startowy (inne dyski, montowania wiązane jak alias `/danaco` obok `/danaco-nexus`, kopie Veeam), bo ten sam
    plik wracałby w wynikach kilka razy, a limit czasu i wyników szedłby na powtórzenia."""
    if sciezka_katalogu in POMIJANE_PRZY_SZUKANIU or os.path.realpath(sciezka_katalogu) in POMIJANE_PRZY_SZUKANIU:
        return False
    return montowanie_startu is None or _montowanie_katalogu(sciezka_katalogu) == montowanie_startu


def szukaj(p: str, wzor: Any) -> dict[str, Any]:
    """Pliki i katalogi pod `p`, których nazwa zawiera `wzor` (bez rozróżniania wielkości liter); szukanie zostaje w montowaniu katalogu `p`
    (`_przeszukiwac`), więc inny dysk albo alias trzeba przeszukać od jego własnej ścieżki."""
    if not isinstance(wzor, str) or not wzor.strip() or len(wzor) > 200:
        raise BladPliku("dane-niepoprawne", "Wpisz, czego szukać.")
    if not os.path.isdir(p):
        raise BladPliku("nie-katalog", f"{p} nie jest katalogiem.")
    szukane = wzor.strip().casefold()
    termin = time.monotonic() + LIMIT_SZUKANIA_S
    wyniki: list[dict[str, Any]] = []
    przerwane = False
    montowanie_startu = _montowanie_katalogu(os.path.realpath(p))
    for katalog, podkatalogi, pliki in os.walk(p, onerror=lambda _blad: None):
        podkatalogi[:] = [d for d in podkatalogi if _przeszukiwac(os.path.join(katalog, d), montowanie_startu)]
        for nazwa in podkatalogi + pliki:
            if szukane in nazwa.casefold():
                try:
                    wpis = _wpis(katalog, nazwa)
                except OSError:
                    continue
                wpis["sciezka"] = os.path.join(katalog, nazwa)
                oczysc_wpis(wpis)
                wyniki.append(wpis)
        if len(wyniki) >= MAKS_WYNIKOW_SZUKANIA or time.monotonic() > termin:
            przerwane = True
            break
    return {"sciezka": p, "wzor": wzor.strip(), "wyniki": wyniki[:MAKS_WYNIKOW_SZUKANIA], "przerwane": przerwane}


def pobierz(p: str, wyjscie: BinaryIO, podglad: bool = False) -> None:
    _plik_zwykly(p)
    typ = mimetypes.guess_type(p)[0]
    if podglad and typ not in TYPY_PODGLADU:
        raise BladPliku("podglad-niedostepny", "Tego pliku nie da się pokazać na stronie. Możesz go pobrać.")
    try:
        plik, st = otworz_zwykly(p)
        with plik:
            # Rozmiar z otwartego pliku i dokładnie tyle bajtów: plik rosnący w trakcie (np. dziennik) nie rozjedzie się
            # z nagłówkiem Content-Length.
            rozmiar = st.st_size
            naglowek = {"nazwa": czytelny_tekst(os.path.basename(p)), "rozmiar": rozmiar, "typ": typ if podglad else None}
            wyjscie.write(json.dumps(naglowek, ensure_ascii=False).encode() + b"\n")
            pozostalo = rozmiar
            while pozostalo > 0 and (kawalek := plik.read(min(KAWALEK_B, pozostalo))):
                wyjscie.write(kawalek)
                pozostalo -= len(kawalek)
    except OSError as blad:
        raise odmowa_systemu(blad, p) from blad


def _stat_wpisu(katalog: Katalog, nazwa: str, opis: str) -> os.stat_result | None:
    try:
        return os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    except OSError as blad:
        raise odmowa_systemu(blad, opis) from blad


def _wczytaj_cala_tresc(wejscie: BinaryIO, rozmiar: int) -> bytes:
    """Dokładnie `rozmiar` bajtów z wejścia (do sprawdzenia przed zapisem); krótsze wejście to `przerwane`."""
    czesci: list[bytes] = []
    pozostalo = rozmiar
    while pozostalo > 0:
        kawalek = wejscie.read(min(KAWALEK_B, pozostalo))
        if not kawalek:
            raise BladPliku("przerwane", "Przesyłanie zostało przerwane.")
        czesci.append(kawalek)
        pozostalo -= len(kawalek)
    return b"".join(czesci)


def wyslij(katalog_docelowy: str, nazwa: str, rozmiar: Any, nadpisz: bool, wejscie: BinaryIO, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    """Zapis pliku przysłanego z przeglądarki do `katalog_docelowy` (bez `nadpisz` istniejący plik to `istnieje`). Plik krytyczny
    (sudoers, sshd, fstab, Caddy, jednostki systemd) przechodzi to samo sprawdzenie programem narzędziowym co zapis z edytora,
    więc jego treść jest najpierw buforowana w całości (do `MAKS_TEKST_B`); większy plik krytyczny nie jest przyjmowany."""
    if not isinstance(rozmiar, int) or rozmiar < 0:
        raise BladPliku("dane-niepoprawne", "Niepoprawny rozmiar pliku.")
    with contextlib.ExitStack() as stos:
        docelowy = _katalog_lub_brak(stos, katalog_docelowy)
        odmow_kosza(docelowy, None, kosz)
        nazwa_celu = nazwa_pliku(nazwa)
        cel = os.path.join(katalog_docelowy, nazwa_celu)
        st = _stat_wpisu(docelowy, nazwa_celu, cel)
        katalog_zapisu, nazwa_zapisu = docelowy, nazwa_celu
        if st is not None:
            if not nadpisz:
                raise BladPliku("istnieje", f"{cel} już istnieje.")
            if stat.S_ISLNK(st.st_mode):
                # Nadpisywany jest plik, na który wskazuje dowiązanie: jego katalog też jest otwierany raz, bez podążania za dowiązaniami.
                rzeczywisty = os.path.realpath(docelowy.dostep(nazwa_celu))
                katalog_zapisu, nazwa_zapisu = _katalog_lub_brak(stos, os.path.dirname(rzeczywisty)), os.path.basename(rzeczywisty)
                st = _stat_wpisu(katalog_zapisu, nazwa_zapisu, cel)
            if st is None or not stat.S_ISREG(st.st_mode):
                raise BladPliku("nie-plik", f"{cel} nie jest zwykłym plikiem.")
            odmow_kosza(katalog_zapisu, st, kosz)
        cel_rzeczywisty = katalog_zapisu.opis(nazwa_zapisu)
        zrodlo: BinaryIO = wejscie
        rodzaj = rodzaj_pliku_krytycznego(cel_rzeczywisty) or rodzaj_pliku_krytycznego(cel)
        if rodzaj is not None:
            if rozmiar > MAKS_TEKST_B:
                raise BladPliku("za-duzy", f"{cel} to plik krytyczny dla serwera, a jest większy niż {MAKS_TEKST_B // (1024 * 1024)} MiB, więc nie da się "
                                "go sprawdzić przed podmianą. Wysyłanie wstrzymano; zmień ten plik w terminalu.")
            tresc = _wczytaj_cala_tresc(wejscie, rozmiar)
            _sprawdz_krytyczny(rodzaj, cel_rzeczywisty, tresc, cel)
            zrodlo = _Bajty(tresc)
        prawa_nowego = 0o600 if WZORZEC_SEKRETU.search(cel_rzeczywisty) or WZORZEC_SEKRETU.search(cel) else 0o644
        try:
            _zapisz_obok(katalog_zapisu.dostep(nazwa_zapisu), zrodlo, rozmiar, st, "danaco-wysylanie", prawa_nowego)
        except OSError as blad:
            raise odmowa_systemu(blad, cel) from blad
    return {"sciezka": cel, "rozmiar": rozmiar}


def wykonaj(operacja: str, parametry: Any, kosz: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
    """Jedna operacja z wiersza poleceń; `None` oznacza, że wynik (pobranie) poszedł już na `wyjscie`."""
    if not isinstance(parametry, dict):
        raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
    if operacja == "wyslij":
        return wyslij(sciezka(parametry.get("katalog")), parametry.get("nazwa"), parametry.get("rozmiar"),
                      parametry.get("nadpisz") is True, wejscie, kosz)
    p = sciezka(parametry.get("sciezka"))
    if operacja == "lista":
        return lista(p, kosz)
    if operacja == "tekst":
        return tekst(p)
    if operacja == "zapisz":
        zmieniono = parametry.get("zmieniono_ns")
        if zmieniono is not None and not (isinstance(zmieniono, str) and WZORZEC_WERSJI.match(zmieniono)):
            raise BladPliku("dane-niepoprawne", "Niepoprawna wersja pliku.")
        return zapisz(p, wejscie.read(MAKS_TEKST_B + 1), zmieniono, kosz)
    if operacja == "katalog":
        return katalog(p, kosz)
    if operacja == "nazwa":
        return zmien_nazwe(p, parametry.get("nowa"), kosz)
    if operacja == "usun":
        return usun(p, kosz, parametry.get("trwale") is True)
    if operacja == "pobierz":
        pobierz(p, wyjscie, parametry.get("podglad") is True)
        return None
    if operacja == "szukaj":
        return szukaj(p, parametry.get("wzor"))
    raise BladPliku("operacja-nieznana", f"Nieznana operacja: {operacja}.")


def main(operacja: str, parametry_json: str, kosz: ZasadyKosza, wykonawca: Callable[..., dict[str, Any] | None] = wykonaj) -> int:
    """`wykonawca` ma sygnaturę `wykonaj`; moduł kosz_wpisy podstawia własny, który obsługuje operacje kosza i pilnuje, żeby
    kosz był tylko do odczytu."""
    try:
        try:
            parametry = json.loads(parametry_json)
        except ValueError as blad:
            raise BladPliku("dane-niepoprawne", "Dane żądania są uszkodzone. Odśwież stronę i spróbuj jeszcze raz.") from blad
        wynik = wykonawca(operacja, parametry, kosz, sys.stdin.buffer, sys.stdout.buffer)
    except BladPliku as odmowa:
        sys.stderr.buffer.write(zakoduj_json({"kod": odmowa.kod, "komunikat": odmowa.komunikat}))
        return KOD_ODMOWY
    if wynik is not None:
        sys.stdout.buffer.write(zakoduj_json(wynik))
    sys.stdout.buffer.flush()
    return 0
