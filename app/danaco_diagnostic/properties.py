# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Właściwości pliku lub katalogu na tym serwerze: dane z `lstat`, rozmiar katalogu liczony na żądanie i suma SHA-256 pliku.

Operacje `wlasciwosci-odczyt`, `wlasciwosci-rozmiar` i `wlasciwosci-suma` tylko czytają. Działają jak reszta eksploratora
(`danaco-diagnostic pliki <operacja> -`, jako root) i nie podążają za dowiązaniami: opis dotyczy samego wpisu, a dla
dowiązania dodatkowo jego celu. Rozmiar katalogu i suma mają limity czasu i wielkości; przerwane liczenie zwraca wynik
częściowy z oznaczeniem powodu. Moduł składa też operacje przenoszenia, kopiowania i pakowania w jeden wykonawca
(`wykonawca`), który pilnuje, żeby kosz był tylko do odczytu.
"""

import hashlib
import mimetypes
import os
import stat
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

from . import zip_archive as archiwum_zip, explorer as eksplorator, copying as kopiowanie
from .explorer import BladPliku, ZasadyKosza
from .trash import zajetosc
from .trash_entries import Korzen, _odkoduj_montowanie, w_koszu, znajdz_korzenie

OPERACJE = ("wlasciwosci-odczyt", "wlasciwosci-rozmiar", "wlasciwosci-suma", *kopiowanie.OPERACJE, archiwum_zip.OPERACJA)
MAKS_WPISOW_BEZPOSREDNICH = 100_000
LIMIT_ZLICZANIA_S = 5.0
LIMIT_ROZMIARU_S = 30.0
MAKS_WPISOW_ROZMIARU = 2_000_000
CO_ILE_SPRAWDZAC_CZAS = 512
MAKS_SUMA_B = 4 * 1024 ** 3
LIMIT_SUMY_S = 240.0
ROZMIAR_PROBKI_B = 8192
NAZWY_RODZAJOW = {
    stat.S_IFBLK: "urządzenie blokowe", stat.S_IFCHR: "urządzenie znakowe", stat.S_IFIFO: "potok FIFO", stat.S_IFSOCK: "gniazdo",
}
# Początki plików: (przesunięcie, bajty, typ MIME, opis). Kolejność ma znaczenie tylko tam, gdzie początki się pokrywają.
PODPISY: tuple[tuple[int, bytes, str, str], ...] = (
    (0, b"\x89PNG\r\n\x1a\n", "image/png", "Obraz PNG"),
    (0, b"\xff\xd8\xff", "image/jpeg", "Obraz JPEG"),
    (0, b"GIF87a", "image/gif", "Obraz GIF"),
    (0, b"GIF89a", "image/gif", "Obraz GIF"),
    (0, b"%PDF-", "application/pdf", "Dokument PDF"),
    (0, b"PK\x03\x04", "application/zip", "Archiwum ZIP lub pakiet oparty na ZIP"),
    (0, b"\x1f\x8b", "application/gzip", "Archiwum gzip"),
    (0, b"BZh", "application/x-bzip2", "Archiwum bzip2"),
    (0, b"\xfd7zXZ\x00", "application/x-xz", "Archiwum xz"),
    (0, b"\x28\xb5\x2f\xfd", "application/zstd", "Archiwum zstd"),
    (0, b"7z\xbc\xaf\x27\x1c", "application/x-7z-compressed", "Archiwum 7z"),
    (0, b"Rar!\x1a\x07", "application/vnd.rar", "Archiwum RAR"),
    (257, b"ustar", "application/x-tar", "Archiwum tar"),
    (0, b"\x7fELF", "application/x-executable", "Program lub biblioteka ELF"),
    (0, b"SQLite format 3\x00", "application/vnd.sqlite3", "Baza SQLite"),
    (0, b"\x00asm", "application/wasm", "Moduł WebAssembly"),
    (0, b"wOF2", "font/woff2", "Czcionka WOFF2"),
    (0, b"OggS", "audio/ogg", "Strumień Ogg"),
    (0, b"fLaC", "audio/flac", "Dźwięk FLAC"),
    (0, b"ID3", "audio/mpeg", "Dźwięk MP3"),
    (4, b"ftyp", "video/mp4", "Kontener MP4"),
    (0, b"\x1aE\xdf\xa3", "video/x-matroska", "Kontener Matroska lub WebM"),
)
PODPISY_TEKSTOWE: tuple[tuple[bytes, str, str], ...] = (
    (b"<?xml", "application/xml", "Dokument XML"),
    (b"<!doctype html", "text/html", "Dokument HTML"),
    (b"<html", "text/html", "Dokument HTML"),
    (b"<svg", "image/svg+xml", "Obraz SVG"),
)


def rozpoznaj_zawartosc(probka: bytes) -> tuple[str, str]:
    """Typ MIME i opis po początku pliku (nie po rozszerzeniu nazwy)."""
    for przesuniecie, bajty, mime, opis in PODPISY:
        if probka[przesuniecie:przesuniecie + len(bajty)] == bajty:
            return mime, opis
    if probka[:4] == b"RIFF" and probka[8:12] == b"WEBP":
        return "image/webp", "Obraz WebP"
    if probka.startswith(b"#!"):
        pierwszy = probka.split(b"\n", 1)[0][:120].decode("utf-8", "replace").strip()
        return "text/x-script", f"Skrypt ({pierwszy})"
    if not probka:
        return "inode/x-empty", "Pusty plik"
    if b"\x00" not in probka:
        try:
            tekst = probka.decode("utf-8")
        except UnicodeDecodeError as blad:
            # Próbka mogła uciąć znak wielobajtowy na końcu.
            if blad.start < len(probka) - 3:
                return "application/octet-stream", "Dane binarne"
            tekst = probka[:blad.start].decode("utf-8")
        poczatek = tekst.lstrip("\ufeff \t\r\n").lower()
        for wzorzec, mime, opis in PODPISY_TEKSTOWE:
            if poczatek.startswith(wzorzec.decode()):
                return mime, opis
        if poczatek[:1] in "{[" and poczatek.rstrip().endswith(("}", "]")):
            return "application/json", "Tekst JSON"
        return "text/plain", "Tekst UTF-8"
    return "application/octet-stream", "Dane binarne"


def _lstat(p: str) -> os.stat_result:
    try:
        return os.lstat(p)
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, p) from blad


def _rodzaj(st: os.stat_result) -> tuple[str, str | None]:
    if stat.S_ISDIR(st.st_mode):
        return "katalog", None
    if stat.S_ISREG(st.st_mode):
        return "plik", None
    if stat.S_ISLNK(st.st_mode):
        return "dowiazanie", None
    return "inny", NAZWY_RODZAJOW.get(stat.S_IFMT(st.st_mode))


def _zlicz_bezposrednie(p: str) -> dict[str, Any] | None:
    termin = time.monotonic() + LIMIT_ZLICZANIA_S
    liczby = {"katalogi": 0, "pliki": 0, "inne": 0}
    razem = 0
    try:
        with os.scandir(p) as wpisy:
            for wpis in wpisy:
                razem += 1
                try:
                    if wpis.is_dir(follow_symlinks=False):
                        liczby["katalogi"] += 1
                    elif wpis.is_file(follow_symlinks=False):
                        liczby["pliki"] += 1
                    else:
                        liczby["inne"] += 1
                except OSError:
                    liczby["inne"] += 1
                if razem >= MAKS_WPISOW_BEZPOSREDNICH or (razem % CO_ILE_SPRAWDZAC_CZAS == 0 and time.monotonic() > termin):
                    return {"wpisy": razem, **liczby, "obcieto": True}
    except OSError:
        return None
    return {"wpisy": razem, **liczby, "obcieto": False}


def _montowania() -> list[tuple[int, str, str, str]]:
    """(urządzenie, punkt montowania, system plików, źródło) z /proc/self/mountinfo."""
    wynik = []
    try:
        with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as plik:
            for wiersz in plik:
                przed, _, po = wiersz.partition(" - ")
                pola, dalej = przed.split(), po.split()
                if len(pola) >= 5 and len(dalej) >= 2:
                    glowne, _, poboczne = pola[2].partition(":")
                    wynik.append((os.makedev(int(glowne), int(poboczne)), _odkoduj_montowanie(pola[4]), dalej[0], _odkoduj_montowanie(dalej[1])))
    except (OSError, ValueError):
        return []
    return wynik


def _system_plikow(p: str, st: os.stat_result) -> dict[str, Any] | None:
    gdzie = os.path.dirname(p) if stat.S_ISLNK(st.st_mode) else p
    rzeczywista = os.path.realpath(gdzie)
    try:
        urzadzenie = os.lstat(rzeczywista).st_dev
    except OSError:
        return None
    wybrane: tuple[int, str, str, str] | None = None
    for montowanie in _montowania():
        dev, punkt = montowanie[0], montowanie[1]
        if dev != urzadzenie:
            continue
        if (rzeczywista == punkt or rzeczywista.startswith(punkt.rstrip("/") + "/")) and (wybrane is None or len(punkt) >= len(wybrane[1])):
            wybrane = montowanie
    if wybrane is None:
        return None
    wynik: dict[str, Any] = {"typ": wybrane[2], "zrodlo": wybrane[3], "punkt": wybrane[1], "calkowity_b": None, "wolne_b": None}
    try:
        statvfs = os.statvfs(wybrane[1])
        wynik["calkowity_b"] = statvfs.f_blocks * statvfs.f_frsize
        wynik["wolne_b"] = statvfs.f_bavail * statvfs.f_frsize
    except OSError:
        pass
    return wynik


def _probka_zawartosci(p: str) -> bytes | None:
    """Początek zwykłego pliku (po rozwinięciu dowiązania); `None` dla plików specjalnych i systemów pseudoplików."""
    if kopiowanie.jest_pseudosystemem(p) or kopiowanie.jest_pseudosystemem(os.path.realpath(p)):
        return None
    try:
        deskryptor = os.open(p, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(deskryptor).st_mode):
            return None
        return os.read(deskryptor, ROZMIAR_PROBKI_B)
    except OSError:
        return None
    finally:
        os.close(deskryptor)


def _czy_krytyczny(p: str) -> bool:
    return eksplorator.sciezka_krytyczna(p)


def odczyt(parametry: dict[str, Any], korzenie: list[Korzen]) -> dict[str, Any]:
    p = eksplorator.sciezka(parametry.get("sciezka"))
    st = _lstat(p)
    typ, rodzaj_inny = _rodzaj(st)
    wynik: dict[str, Any] = {
        "sciezka": p, "nazwa": os.path.basename(p) or "/", "typ": typ, "rodzaj_specjalny": rodzaj_inny,
        "rozmiar_b": st.st_size if typ in ("plik", "dowiazanie") else None, "na_dysku_b": st.st_blocks * 512,
        "zmieniono": eksplorator._iso(st.st_mtime), "dostep": eksplorator._iso(st.st_atime), "zmieniono_wezel": eksplorator._iso(st.st_ctime),
        "wlasciciel": eksplorator._konto(st.st_uid), "uid": st.st_uid, "grupa": eksplorator._grupa(st.st_gid), "gid": st.st_gid,
        "prawa_tekst": stat.filemode(st.st_mode), "prawa_oktalnie": format(stat.S_IMODE(st.st_mode), "04o"),
        "dowiazania_twarde": st.st_nlink, "wezel": st.st_ino, "urzadzenie": str(st.st_dev),
        "krytyczny": _czy_krytyczny(p), "kosz": w_koszu(p, korzenie) or w_koszu(os.path.realpath(p), korzenie),
        "system_plikow": _system_plikow(p, st),
    }
    if typ == "katalog":
        wynik["zawartosc"] = _zlicz_bezposrednie(p)
    elif typ == "dowiazanie":
        try:
            wynik["cel"] = os.readlink(p)
        except OSError:
            wynik["cel"] = None
        try:
            cel_st = os.stat(p)
            wynik["cel_istnieje"] = True
            wynik["cel_katalog"] = stat.S_ISDIR(cel_st.st_mode)
            wynik["cel_sciezka"] = os.path.realpath(p)
        except OSError:
            wynik["cel_istnieje"] = False
            wynik["cel_katalog"] = False
    if typ == "plik" or (typ == "dowiazanie" and wynik.get("cel_istnieje") and not wynik.get("cel_katalog")):
        wynik["mime_z_nazwy"] = mimetypes.guess_type(p)[0]
        probka = _probka_zawartosci(p)
        if probka is not None:
            wynik["mime"], wynik["rozpoznanie"] = rozpoznaj_zawartosc(probka)
    return wynik


def rozmiar(parametry: dict[str, Any]) -> dict[str, Any]:
    """Rozmiar wpisu; dla katalogu suma po całym drzewie bez dowiązań i bez wchodzenia na inne systemy plików. Po przekroczeniu
    limitu czasu albo liczby wpisów wynik jest częściowy (`przerwane` i `powod`)."""
    p = eksplorator.sciezka(parametry.get("sciezka"))
    st = _lstat(p)
    widziane: set[tuple[int, int]] = set()
    wynik: dict[str, Any] = {
        "sciezka": p, "rozmiar_b": 0, "na_dysku_b": zajetosc(st, widziane), "pliki": 0, "katalogi": 0, "dowiazania": 0, "inne": 0,
        "pominiete_montowania": 0, "bledy": 0, "przerwane": False, "powod": None, "czas_s": 0.0,
    }
    poczatek = time.monotonic()
    termin = poczatek + LIMIT_ROZMIARU_S
    if not stat.S_ISDIR(st.st_mode):
        wynik["rozmiar_b"] = st.st_size if stat.S_ISREG(st.st_mode) else 0
        wynik["pliki" if stat.S_ISREG(st.st_mode) else "dowiazania" if stat.S_ISLNK(st.st_mode) else "inne"] = 1
        return wynik
    urzadzenie = st.st_dev
    stos = [p]
    wpisow = 0
    while stos and not wynik["przerwane"]:
        katalog = stos.pop()
        if time.monotonic() > termin:
            wynik["przerwane"], wynik["powod"] = True, "limit-czasu"
            break
        try:
            with os.scandir(katalog) as elementy:
                for element in elementy:
                    wpisow += 1
                    if wpisow > MAKS_WPISOW_ROZMIARU:
                        wynik["przerwane"], wynik["powod"] = True, "limit-wpisow"
                        break
                    if wpisow % CO_ILE_SPRAWDZAC_CZAS == 0 and time.monotonic() > termin:
                        wynik["przerwane"], wynik["powod"] = True, "limit-czasu"
                        break
                    try:
                        st_elementu = element.stat(follow_symlinks=False)
                    except OSError:
                        wynik["bledy"] += 1
                        continue
                    wynik["na_dysku_b"] += zajetosc(st_elementu, widziane)
                    if stat.S_ISDIR(st_elementu.st_mode):
                        wynik["katalogi"] += 1
                        if st_elementu.st_dev != urzadzenie:
                            wynik["pominiete_montowania"] += 1
                        else:
                            stos.append(element.path)
                    elif stat.S_ISREG(st_elementu.st_mode):
                        wynik["pliki"] += 1
                        wynik["rozmiar_b"] += st_elementu.st_size
                    elif stat.S_ISLNK(st_elementu.st_mode):
                        wynik["dowiazania"] += 1
                    else:
                        wynik["inne"] += 1
        except OSError:
            wynik["bledy"] += 1
    wynik["czas_s"] = round(time.monotonic() - poczatek, 1)
    return wynik


def suma(parametry: dict[str, Any]) -> dict[str, Any]:
    """SHA-256 zwykłego pliku (nie dowiązania i nie pliku specjalnego), do `MAKS_SUMA_B` bajtów i `LIMIT_SUMY_S` sekund."""
    p = eksplorator.sciezka(parametry.get("sciezka"))
    if stat.S_ISLNK(_lstat(p).st_mode):
        raise BladPliku("nie-plik", f"{p} jest dowiązaniem. Sumę liczy się dla pliku, na który wskazuje.")
    if kopiowanie.jest_pseudosystemem(p):
        raise BladPliku("nie-plik", f"{p} leży w systemie pseudoplików, więc nie ma stałej zawartości.")
    try:
        deskryptor = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY)
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, p) from blad
    try:
        przed = os.fstat(deskryptor)
        if not stat.S_ISREG(przed.st_mode):
            raise BladPliku("nie-plik", f"{p} nie jest zwykłym plikiem.")
        if przed.st_size > MAKS_SUMA_B:
            raise BladPliku("za-duzy", "Plik jest za duży, żeby policzyć sumę na stronie (limit 4 GiB).")
        skrot = hashlib.sha256()
        poczatek = time.monotonic()
        pozostalo = przed.st_size
        while pozostalo > 0:
            if time.monotonic() - poczatek > LIMIT_SUMY_S:
                raise BladPliku("limit-czasu", "Liczenie sumy trwa zbyt długo.")
            kawalek = os.read(deskryptor, min(eksplorator.KAWALEK_B, pozostalo))
            if not kawalek:
                break
            skrot.update(kawalek)
            pozostalo -= len(kawalek)
        po = os.fstat(deskryptor)
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, p) from blad
    finally:
        os.close(deskryptor)
    return {"sciezka": p, "sha256": skrot.hexdigest(), "rozmiar_b": przed.st_size - pozostalo, "czas_s": round(time.monotonic() - poczatek, 1),
            "zmienil_sie": (po.st_mtime_ns, po.st_size) != (przed.st_mtime_ns, przed.st_size) or pozostalo > 0}


def _wykonaj_operacje(operacja: str, parametry: dict[str, Any], zasady: ZasadyKosza, korzenie: list[Korzen]) -> dict[str, Any]:
    if operacja == "wlasciwosci-odczyt":
        return odczyt(parametry, korzenie)
    if operacja == "wlasciwosci-rozmiar":
        return rozmiar(parametry)
    if operacja == "wlasciwosci-suma":
        return suma(parametry)
    if operacja == archiwum_zip.OPERACJA:
        return archiwum_zip.spakuj(parametry, zasady, korzenie)
    return kopiowanie.wykonaj(operacja, parametry, zasady, korzenie)


def wykonawca(dalej: Callable[..., dict[str, Any] | None], glowny_kosz: Path | None) -> Callable[..., dict[str, Any] | None]:
    """Obsługa operacji właściwości i operacji na wpisie; pozostałe operacje eksploratora idą do `dalej`."""

    def wykonaj(operacja: str, parametry: Any, zasady: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
        if operacja not in OPERACJE:
            return dalej(operacja, parametry, zasady, wejscie, wyjscie)
        if not isinstance(parametry, dict):
            raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
        try:
            return _wykonaj_operacje(operacja, parametry, zasady, znajdz_korzenie(glowny_kosz))
        except TimeoutError as blad:
            raise BladPliku("limit-czasu", "Operacja trwa zbyt długo.") from blad
        except OSError as blad:
            raise eksplorator._odmowa_systemu(blad, str(parametry.get("sciezka") or "")) from blad

    return wykonaj
