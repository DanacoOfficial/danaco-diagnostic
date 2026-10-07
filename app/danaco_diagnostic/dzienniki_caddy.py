"""Dzienniki dostępu Caddy: lista witryn z konfiguracji, odnajdywanie plików, parsowanie wpisów i czytanie przyrostowe.

Plik dziennika rozpoznaje się po skrócie pierwszego wiersza (zawiera czas z mikrosekundami i port klienta), a nie po
nazwie ani numerze i-węzła: ten sam plik po rotacji zmienia nazwę, a po kompresji (`.log.gz`) nawet i-węzeł. Pozycja
odczytu to liczba bajtów treści po rozpakowaniu, więc działa dla pliku w trakcie zapisu, przemianowanego i spakowanego.
"""

import glob
import gzip
import hashlib
import json
import os
import re
import struct
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

MAKS_DLUGOSC_WIERSZA_B = 1024 * 1024
KAWALEK_ODCZYTU_B = 1024 * 1024
MAKS_GLEBOKOSC_KATALOGOW = 6
MAKS_GLEBOKOSC_IMPORTOW = 3
NAZWA_KATALOGU_DZIENNIKOW = "caddy"
CZAS_WIERSZA_KONSOLOWEGO = "%Y/%m/%d %H:%M:%S.%f"
HOST = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")
LICZBY_IP = re.compile(r"^[0-9.]+$")
ZNACZNIK_ZMIENNEJ = re.compile(r"\{[^{}\s]*\}")
CIAG_W_CUDZYSLOWIE = re.compile(r"\"(?:\\.|[^\"\\])*\"|`[^`]*`")


@dataclass(slots=True)
class Wpis:
    t: float
    ip: str
    host: str
    metoda: str
    uri: str
    status: int
    rozmiar: int
    agent: str
    odsylacz: str
    jezyk: str
    typ_tresci: str


def _pierwszy(naglowki: Any, nazwa: str) -> str:
    wartosc = naglowki.get(nazwa) if isinstance(naglowki, dict) else None
    if isinstance(wartosc, list) and wartosc and isinstance(wartosc[0], str):
        return wartosc[0]
    return wartosc if isinstance(wartosc, str) else ""


def normalizuj_host(host: str) -> str:
    host = host.strip().lower().rstrip(".")
    if host.startswith("["):
        return host
    return host.rsplit(":", 1)[0] if re.search(r":\d+$", host) else host


def parsuj_wiersz(wiersz: bytes) -> Wpis | None:
    """Wpis z jednego wiersza dziennika (JSON albo format konsolowy Caddy); None dla wiersza, który nie jest wpisem dostępu."""
    wiersz = wiersz.strip()
    czas_konsolowy: float | None = None
    if not wiersz.startswith(b"{"):
        czesci = wiersz.split(b"\t", 4)
        if len(czesci) != 5 or not czesci[4].startswith(b"{"):
            return None
        try:
            czas_konsolowy = datetime.strptime(czesci[0].decode("ascii"), CZAS_WIERSZA_KONSOLOWEGO).timestamp()
        except (ValueError, UnicodeDecodeError):
            return None
        wiersz = czesci[4]
    try:
        dane = json.loads(wiersz)
    except ValueError:
        return None
    zadanie = dane.get("request") if isinstance(dane, dict) else None
    if not isinstance(zadanie, dict):
        return None
    t = dane.get("ts", czas_konsolowy)
    status = dane.get("status")
    if isinstance(t, bool) or not isinstance(t, (int, float)) or isinstance(status, bool) or not isinstance(status, int):
        return None
    ip = zadanie.get("client_ip") or zadanie.get("remote_ip")
    host = zadanie.get("host")
    uri = zadanie.get("uri")
    if not (isinstance(ip, str) and ip and isinstance(host, str) and host and isinstance(uri, str)):
        return None
    naglowki = zadanie.get("headers")
    rozmiar = dane.get("size")
    return Wpis(
        t=float(t), ip=ip, host=normalizuj_host(host), metoda=str(zadanie.get("method") or "GET").upper(), uri=uri, status=status,
        rozmiar=rozmiar if isinstance(rozmiar, int) and not isinstance(rozmiar, bool) else 0,
        agent=_pierwszy(naglowki, "User-Agent"), odsylacz=_pierwszy(naglowki, "Referer"),
        jezyk=_pierwszy(naglowki, "Accept-Language"),
        typ_tresci=_pierwszy(dane.get("resp_headers"), "Content-Type").lower(),
    )


# --- witryny z konfiguracji Caddy ---------------------------------------------------------------


def _uproszczony_wiersz(wiersz: str) -> str:
    """Wiersz bez komentarza, ciągów w cudzysłowach i zmiennych `{…}`, żeby klamry zostały tylko strukturalne."""
    bez_ciagow = CIAG_W_CUDZYSLOWIE.sub('""', wiersz)
    bez_komentarza = bez_ciagow.split("#", 1)[0]
    return ZNACZNIK_ZMIENNEJ.sub("", bez_komentarza).strip()


def _adres_witryny(zapis: str) -> str | None:
    adres = re.sub(r"^https?://", "", zapis.strip().lower())
    adres = adres.split("/", 1)[0]
    if adres.startswith("*") or (":" in adres and not re.search(r":(80|443)$", adres)):
        return None
    adres = re.sub(r":(80|443)$", "", adres)
    if not HOST.match(adres) or LICZBY_IP.match(adres):
        return None
    return adres


def witryny_z_tekstu(tekst: str, katalog_bazowy: Path | None = None, glebokosc: int = 0) -> set[str]:
    """Adresy witryn (hosty) zadeklarowane w Caddyfile, razem z plikami wczytanymi przez `import <ścieżka z gwiazdką>`."""
    witryny: set[str] = set()
    poziom = 0
    for surowy in tekst.splitlines():
        wiersz = _uproszczony_wiersz(surowy)
        if not wiersz:
            continue
        otwarte = wiersz.count("{")
        zamkniete = wiersz.count("}")
        if poziom == 0:
            if wiersz.startswith("import ") and glebokosc < MAKS_GLEBOKOSC_IMPORTOW:
                wzorzec = wiersz.split(None, 1)[1].strip()
                if "/" in wzorzec:
                    for plik in sorted(glob.glob(wzorzec if wzorzec.startswith("/") else str((katalog_bazowy or Path()) / wzorzec))):
                        try:
                            witryny |= witryny_z_tekstu(Path(plik).read_text(encoding="utf-8", errors="replace"), Path(plik).parent, glebokosc + 1)
                        except OSError:
                            continue
            elif otwarte and not wiersz.startswith(("(", "{")):
                for zapis in re.split(r"[,\s]+", wiersz.split("{", 1)[0]):
                    if zapis and (adres := _adres_witryny(zapis)):
                        witryny.add(adres)
        poziom = max(0, poziom + otwarte - zamkniete)
    return witryny


def witryny_z_konfiguracji(pliki: Iterable[Path]) -> set[str]:
    witryny: set[str] = set()
    for plik in pliki:
        try:
            tekst = plik.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        witryny |= witryny_z_tekstu(tekst, plik.parent)
    return witryny


# --- pliki dzienników ---------------------------------------------------------------------------


def znajdz_pliki(korzenie: Iterable[Path]) -> list[Path]:
    """Pliki dzienników dostępu (`*.access*.log` i `*.log.gz`) w katalogach `caddy/` pod podanymi korzeniami."""
    wynik: list[Path] = []
    for korzen in korzenie:
        glebokosc_korzenia = len(korzen.parts)
        for katalog, podkatalogi, pliki in os.walk(korzen, followlinks=False):
            if len(Path(katalog).parts) - glebokosc_korzenia >= MAKS_GLEBOKOSC_KATALOGOW:
                podkatalogi.clear()
            if Path(katalog).name != NAZWA_KATALOGU_DZIENNIKOW:
                continue
            for nazwa in pliki:
                if ".access" in nazwa and nazwa.endswith((".log", ".log.gz")):
                    wynik.append(Path(katalog) / nazwa)
    return sorted(wynik)


def _otworz(sciezka: Path) -> Any:
    return gzip.open(sciezka, "rb") if sciezka.name.endswith(".gz") else sciezka.open("rb")


def odcisk_pliku(sciezka: Path) -> tuple[str, float | None] | None:
    """(odcisk, czas pierwszego wpisu) albo None, gdy plik nie ma jeszcze pełnego pierwszego wiersza."""
    try:
        with _otworz(sciezka) as plik:
            wiersz = plik.readline(MAKS_DLUGOSC_WIERSZA_B)
    except (OSError, EOFError, gzip.BadGzipFile):
        return None
    if not wiersz.endswith(b"\n"):
        return None
    wpis = parsuj_wiersz(wiersz)
    return hashlib.sha1(wiersz).hexdigest(), wpis.t if wpis is not None else None


def rozmiar_tresci(sciezka: Path) -> int:
    """Liczba bajtów treści po rozpakowaniu: rozmiar pliku albo, dla `.gz`, pole ISIZE z końca archiwum."""
    rozmiar = sciezka.stat().st_size
    if not sciezka.name.endswith(".gz"):
        return rozmiar
    if rozmiar < 4:
        return 0
    with sciezka.open("rb") as plik:
        plik.seek(-4, os.SEEK_END)
        return struct.unpack("<I", plik.read(4))[0]


def czytaj_wiersze(sciezka: Path, pozycja: int, maks_bajtow: int) -> tuple[list[bytes], int]:
    """Pełne wiersze od `pozycja` (najwyżej około `maks_bajtow`) i nowa pozycja; niepełny ostatni wiersz zostaje na później."""
    kawalki: list[bytes] = []
    wczytano = 0
    with _otworz(sciezka) as plik:
        plik.seek(pozycja)
        while wczytano < maks_bajtow:
            try:
                kawalek = plik.read1(min(KAWALEK_ODCZYTU_B, maks_bajtow - wczytano))
            except EOFError:
                # Archiwum w trakcie pakowania: wiersze z jego początku są poprawne, resztę odczyta następny przebieg.
                break
            if not kawalek:
                break
            kawalki.append(kawalek)
            wczytano += len(kawalek)
    dane = b"".join(kawalki)
    koniec = dane.rfind(b"\n")
    if koniec < 0:
        # Wiersz dłuższy niż dopuszczalny nie ma szans się zmieścić, więc go pomijamy zamiast zatrzymać odczyt na zawsze.
        return [], pozycja + len(dane) if len(dane) >= MAKS_DLUGOSC_WIERSZA_B else pozycja
    return dane[:koniec].split(b"\n"), pozycja + koniec + 1
