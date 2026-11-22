# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przeglądarka: zrzut strony z przeglądarki bezgłowej na danaco-nexus (gdy osadzenie w ramce jest niemożliwe).

Na danaco-server nic się nie instaluje, więc Chrome for Testing uruchamia się na sąsiednim serwerze przez SSH (jak zapasowa mowa, `mowa_zdalna`):
polecenie zdalne jest stałe, a zmienia się w nim tylko szerokość z dwóch dozwolonych wartości (400 i 1366 px) i adres. Adres wskazuje
proxy Diagnostic z krótkotrwałym biletem (`/api/preview-browser/frame/<bilet>/…`), więc: (1) hasła basic-auth dokłada po stronie serwera proxy
i nigdy nie trafiają na nexus, (2) przekierowania i cele przechodzą tę samą kontrolę listy dozwolonych adresów i SSRF co ramka.
Zrzuty są serializowane blokadą `flock` na nexusie (jeden plik wynikowy na szerokość, bez narastania katalogów).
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

from .context import SRODOWISKO_POLECEN
from .neighbors import ssh_do
from .settings import Sasiad, Ustawienia

WIDTHS = {400: 800, 1366: 900}
REMOTE_CHROME = "/danaco-nexus/danaco-programs/bin/chrome"
REMOTE_WORK_DIR = "/dev/shm"
TOTAL_TIMEOUT_S = 60.0
CHROME_TIMEOUT_S = 35
LOCK_WAIT_S = 20
EXIT_LOCK_TIMEOUT = 99  # flock -E: inny zrzut trzymał blokadę dłużej niż LOCK_WAIT_S
EXIT_NO_FILE_CREATED = 97  # mktemp nie utworzył pliku wyniku
EXIT_CHROME_TIMEOUT = 96  # Chrome przerwany przez `timeout` (124) albo `-k` (137), brak pliku
EXIT_NO_OUTPUT = 95  # Chrome zakończył się bez pliku wynikowego
MAX_IMAGE_B = 8 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SCREENSHOT_URL = re.compile(r"^https?://[A-Za-z0-9.\[\]:-]{1,100}/api/preview-browser/frame/[A-Za-z0-9_-]{20,400}\.[A-Za-z0-9_-]{43}/[^\x00-\x20\x7f'\"`\\]{0,1900}$")
_concurrency = threading.BoundedSemaphore(2)


class ScreenshotError(Exception):
    """Zrzut się nie udał: `code` jak w kontrakcie API, `message` po polsku bez adresów z biletem."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Screenshot:
    png: bytes
    width: int
    height: int
    elapsed_ms: int

    def as_data(self) -> dict[str, Any]:
        return {"image": "data:image/png;base64," + base64.b64encode(self.png).decode("ascii"), "width": self.width, "height": self.height, "elapsed_ms": self.elapsed_ms}


def diagnostic_base_url(settings: Ustawienia) -> str | None:
    """Adres, pod którym sąsiad dotrze do tej usługi: adres tunelu (WireGuard) z `nasluch`, a gdy go nie ma — adres publiczny."""
    for address in settings.nasluch:
        if address not in ("127.0.0.1", "::1", "0.0.0.0", "localhost"):  # noqa: S104 — porównanie, nie wiązanie
            return f"http://{address}:{settings.port}"
    return settings.adres_publiczny.rstrip("/") if settings.adres_publiczny else None


def peer_with_browser(settings: Ustawienia, name: str = "danaco-nexus") -> Sasiad | None:
    peer = settings.sasiad(name)
    return peer if peer is not None and peer.ssh and not peer.wylaczony else None


def remote_command(url: str, width: int) -> str:
    """Stałe polecenie zdalne (powłoka nexusa): blokada, wyzerowanie pliku wyniku, Chrome z limitem czasu, wypisanie PNG na standardowe wyjście."""
    if width not in WIDTHS:
        raise ScreenshotError("dane-niepoprawne", "Szerokość zrzutu to 400 albo 1366 px.")
    if not SCREENSHOT_URL.match(url):
        raise ScreenshotError("adres-niepoprawny", "Adres zrzutu musi wskazywać proxy podglądu Diagnostic.")
    # Własny plik wyniku na każde uruchomienie (`mktemp`, usuwany po zrzucie): nie ma starego pliku do odczytania po nieudanym zrzucie ani konfliktu praw do pliku innego konta,
    # a katalog nie narasta. Chrome nie dostaje własnego katalogu profilu: zakłada tymczasowy w krótkim TMPDIR i sam go usuwa (stały profil w /dev/shm kończył zrzut bez pliku).
    before = shlex.join([
        "env", "-u", "DISPLAY", "TMPDIR=/tmp", "timeout", "-k", "3", str(CHROME_TIMEOUT_S), REMOTE_CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
        "--disk-cache-size=1", "--lang=pl-PL", f"--window-size={width},{WIDTHS[width]}", "--virtual-time-budget=6000",
    ])
    chrome = f'{before} "--screenshot=$f" {shlex.quote(url)}'
    # Kody wyjścia odróżniają przyczyny (flock: -E 99 przy przekroczeniu czasu oczekiwania na blokadę); kod Chrome idzie na stderr jako `chrome=<kod>` (bez adresu z biletem).
    script = (
        f'f=$(mktemp -p {REMOTE_WORK_DIR} danaco-diagnostic-preview-browser-XXXXXX.png) || exit {EXIT_NO_FILE_CREATED}; trap \'rm -f "$f"\' EXIT; '
        f'{chrome} >/dev/null 2>&1; rc=$?; '
        f'if [ ! -s "$f" ]; then echo "chrome=$rc" >&2; if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then exit {EXIT_CHROME_TIMEOUT}; fi; exit {EXIT_NO_OUTPUT}; fi; cat "$f"'
    )
    return shlex.join(["flock", "-w", str(LOCK_WAIT_S), "-E", str(EXIT_LOCK_TIMEOUT), f"{REMOTE_WORK_DIR}/danaco-diagnostic-preview-browser.lock", "sh", "-c", script])


def png_size(png: bytes) -> tuple[int, int]:
    if len(png) < 24 or not png.startswith(PNG_SIGNATURE) or png[12:16] != b"IHDR":
        raise ScreenshotError("blad-wykonania", "Przeglądarka na nexusie nie zwróciła obrazu PNG.")
    width, height = struct.unpack(">II", png[16:24])
    return width, height


def take_screenshot(peer: Sasiad, url: str, width: int, run: Callable[..., Any] = subprocess.run) -> Screenshot:
    """Zrzut strony pod `url` (proxy z biletem) w oknie 400×800 albo 1366×900 na sąsiedzie z przeglądarką; ograniczony do dwóch równoległych zleceń."""
    command = remote_command(url, width)
    if not _concurrency.acquire(blocking=False):
        raise ScreenshotError("terminal-limit", "Trwają już dwa zrzuty. Spróbuj za chwilę.")
    started = time.monotonic()
    try:
        try:
            result = run(ssh_do(peer, command), capture_output=True, timeout=TOTAL_TIMEOUT_S, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False)
        except subprocess.TimeoutExpired:
            raise ScreenshotError("limit-czasu", "Zrzut strony przekroczył limit czasu.") from None
        except OSError:
            raise ScreenshotError("serwer-niedostepny", f"Nie udało się połączyć z serwerem {peer.serwer} (SSH).") from None
    finally:
        _concurrency.release()
    if result.returncode == 255:
        raise ScreenshotError("serwer-niedostepny", f"Brak połączenia SSH z serwerem {peer.serwer}.")
    if result.returncode == 127:
        raise ScreenshotError("narzedzie-niedostepne", f"Na serwerze {peer.serwer} nie ma polecenia potrzebnego do zrzutu (flock albo chrome).")
    if result.returncode == EXIT_LOCK_TIMEOUT:
        raise ScreenshotError("terminal-limit", "Na nexusie trwają inne zrzuty. Spróbuj za chwilę.")
    if result.returncode == EXIT_CHROME_TIMEOUT:
        raise ScreenshotError("limit-czasu", "Zrzut strony przekroczył limit czasu.")
    if result.returncode == EXIT_NO_FILE_CREATED:
        raise ScreenshotError("blad-wykonania", "Na nexusie nie udało się utworzyć pliku wynikowego zrzutu.")
    if result.returncode == EXIT_NO_OUTPUT:
        match = re.search(rb"chrome=(\d{1,3})", bytes(result.stderr or b""))
        detail = f" (kod wyjścia przeglądarki: {match.group(1).decode()})" if match else ""
        raise ScreenshotError("blad-wykonania", f"Przeglądarka na nexusie nie wykonała zrzutu{detail}.")
    png = bytes(result.stdout[:MAX_IMAGE_B + 1])
    if len(png) > MAX_IMAGE_B:
        raise ScreenshotError("za-duzy", "Zrzut jest większy niż dozwolone 8 MiB.")
    if not png:
        raise ScreenshotError("blad-wykonania", "Przeglądarka na nexusie nie wykonała zrzutu (brak pliku wynikowego).")
    image_width, image_height = png_size(png)
    return Screenshot(png, image_width, image_height, int((time.monotonic() - started) * 1000))
