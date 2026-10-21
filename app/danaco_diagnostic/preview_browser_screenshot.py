"""Przeglądarka: zrzut strony z przeglądarki bezgłowej na danaco-nexus (gdy osadzenie w ramce jest niemożliwe).

Na danaco-server nic się nie instaluje, więc Chrome for Testing uruchamia się na sąsiednim serwerze przez SSH (jak zapasowa mowa, `mowa_zdalna`):
polecenie zdalne jest stałe, a zmienia się w nim tylko szerokość z dwóch dozwolonych wartości (400 i 1366 px) i adres. Adres wskazuje
proxy Diagnostic z krótkotrwałym biletem (`/api/przegladarka/ramka/<bilet>/…`), więc: (1) hasła basic-auth dokłada po stronie serwera proxy
i nigdy nie trafiają na nexus, (2) przekierowania i cele przechodzą tę samą kontrolę listy dozwolonych adresów i SSRF co ramka.
Zrzuty są serializowane blokadą `flock` na nexusie (jeden profil Chrome, bez narastania katalogów).
"""

from __future__ import annotations

import base64
import re
import shlex
import struct
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .kontekst import SRODOWISKO_POLECEN
from .sasiedzi import ssh_do
from .ustawienia import Sasiad, Ustawienia

SZEROKOSCI = {400: 800, 1366: 900}
CHROME_ZDALNY = "/danaco-nexus/danaco-programs/bin/chrome"
KATALOG_ROBOCZY_ZDALNY = "/dev/shm"
LIMIT_ZRZUTU_S = 60.0
LIMIT_CHROME_S = 35
CZEKANIE_NA_BLOKADE_S = 20
MAKS_ZRZUT_B = 8 * 1024 * 1024
PODPIS_PNG = b"\x89PNG\r\n\x1a\n"
WZOR_ADRESU_ZRZUTU = re.compile(r"^https?://[A-Za-z0-9.\[\]:-]{1,100}/api/przegladarka/ramka/[A-Za-z0-9_-]{20,400}\.[A-Za-z0-9_-]{43}/[^\x00-\x20\x7f'\"`\\]{0,1900}$")
_wspolbieznosc = threading.BoundedSemaphore(2)


class BladZrzutu(Exception):
    """Zrzut się nie udał: `kod` jak w kontrakcie API, `komunikat` po polsku bez adresów z biletem."""

    def __init__(self, kod: str, komunikat: str) -> None:
        super().__init__(komunikat)
        self.kod = kod
        self.komunikat = komunikat


@dataclass(frozen=True)
class Zrzut:
    png: bytes
    szerokosc: int
    wysokosc: int
    czas_ms: int

    def jako_dane(self) -> dict[str, Any]:
        return {"obraz": "data:image/png;base64," + base64.b64encode(self.png).decode("ascii"), "szerokosc": self.szerokosc, "wysokosc": self.wysokosc, "czas_ms": self.czas_ms}


def adres_bazowy_diagnostic(ustawienia: Ustawienia) -> str | None:
    """Adres, pod którym sąsiad dotrze do tej usługi: adres tunelu (WireGuard) z `nasluch`, a gdy go nie ma — adres publiczny."""
    for adres in ustawienia.nasluch:
        if adres not in ("127.0.0.1", "::1", "0.0.0.0", "localhost"):  # noqa: S104 — porównanie, nie wiązanie
            return f"http://{adres}:{ustawienia.port}"
    return ustawienia.adres_publiczny.rstrip("/") if ustawienia.adres_publiczny else None


def sasiad_z_przegladarka(ustawienia: Ustawienia, nazwa: str = "danaco-nexus") -> Sasiad | None:
    sasiad = ustawienia.sasiad(nazwa)
    return sasiad if sasiad is not None and sasiad.ssh and not sasiad.wylaczony else None


def polecenie_zdalne(adres: str, szerokosc: int) -> str:
    """Stałe polecenie zdalne (powłoka nexusa): blokada, wyzerowanie pliku wyniku, Chrome z limitem czasu, wypisanie PNG na standardowe wyjście."""
    if szerokosc not in SZEROKOSCI:
        raise BladZrzutu("dane-niepoprawne", "Szerokość zrzutu to 400 albo 1366 px.")
    if not WZOR_ADRESU_ZRZUTU.match(adres):
        raise BladZrzutu("adres-niepoprawny", "Adres zrzutu musi wskazywać proxy podglądu Diagnostic.")
    plik = f"{KATALOG_ROBOCZY_ZDALNY}/danaco-diagnostic-przegladarka-{szerokosc}.png"
    chrome = shlex.join([
        "env", "-u", "DISPLAY", "timeout", "-k", "3", str(LIMIT_CHROME_S), CHROME_ZDALNY, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
        "--disk-cache-size=1", "--lang=pl-PL", f"--user-data-dir={KATALOG_ROBOCZY_ZDALNY}/danaco-diagnostic-przegladarka-profil",
        f"--window-size={szerokosc},{SZEROKOSCI[szerokosc]}", "--virtual-time-budget=6000", f"--screenshot={plik}", adres,
    ])
    skrypt = f": > {shlex.quote(plik)}; {chrome} >/dev/null 2>&1; cat {shlex.quote(plik)}"
    return shlex.join(["flock", "-w", str(CZEKANIE_NA_BLOKADE_S), f"{KATALOG_ROBOCZY_ZDALNY}/danaco-diagnostic-przegladarka.lock", "sh", "-c", skrypt])


def wymiary_png(png: bytes) -> tuple[int, int]:
    if len(png) < 24 or not png.startswith(PODPIS_PNG) or png[12:16] != b"IHDR":
        raise BladZrzutu("blad-wykonania", "Przeglądarka na nexusie nie zwróciła obrazu PNG.")
    szerokosc, wysokosc = struct.unpack(">II", png[16:24])
    return szerokosc, wysokosc


def zrob_zrzut(sasiad: Sasiad, adres: str, szerokosc: int, uruchom: Callable[..., Any] = subprocess.run) -> Zrzut:
    """Zrzut strony pod `adres` (proxy z biletem) w oknie 400×800 albo 1366×900 na sąsiedzie z przeglądarką; ograniczony do dwóch równoległych zleceń."""
    polecenie = polecenie_zdalne(adres, szerokosc)
    if not _wspolbieznosc.acquire(blocking=False):
        raise BladZrzutu("terminal-limit", "Trwają już dwa zrzuty. Spróbuj za chwilę.")
    poczatek = time.monotonic()
    try:
        try:
            wynik = uruchom(ssh_do(sasiad, polecenie), capture_output=True, timeout=LIMIT_ZRZUTU_S, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False)
        except subprocess.TimeoutExpired:
            raise BladZrzutu("limit-czasu", "Zrzut strony przekroczył limit czasu.") from None
        except OSError:
            raise BladZrzutu("serwer-niedostepny", f"Nie udało się połączyć z serwerem {sasiad.serwer} (SSH).") from None
    finally:
        _wspolbieznosc.release()
    if wynik.returncode == 255:
        raise BladZrzutu("serwer-niedostepny", f"Brak połączenia SSH z serwerem {sasiad.serwer}.")
    if wynik.returncode == 127:
        raise BladZrzutu("narzedzie-niedostepne", f"Na serwerze {sasiad.serwer} nie ma polecenia potrzebnego do zrzutu (flock albo chrome).")
    png = bytes(wynik.stdout[:MAKS_ZRZUT_B + 1])
    if len(png) > MAKS_ZRZUT_B:
        raise BladZrzutu("za-duzy", "Zrzut jest większy niż dozwolone 8 MiB.")
    if not png:
        raise BladZrzutu("blad-wykonania", "Przeglądarka na nexusie nie wykonała zrzutu (brak pliku wynikowego).")
    szer, wys = wymiary_png(png)
    return Zrzut(png, szer, wys, int((time.monotonic() - poczatek) * 1000))
