# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Pliki aplikacji instalowanej na telefonie i komputerze: manifest, skrypt service workera i ikony.

Pliki leżą w katalogu szablonu i są jawne (nie zawierają danych właściciela), więc przeglądarka pobiera je bez logowania.
Skrypt service workera dostaje wersję programu w pierwszym wierszu, żeby każde wydanie zmieniało jego treść i przeglądarka
instalowała go na nowo.
"""

import hashlib
from pathlib import Path

from . import wersja_programu

KATALOG = Path("template") / "app"
PLIK_EDYTORA = Path("template") / "editor" / "editor.js"
ADRES_EDYTORA = "/edytor.js"
TYP_EDYTORA = "text/javascript; charset=utf-8"
PLIK_LICENCJI_EDYTORA = Path("template") / "editor" / "licenses.txt"
ADRES_LICENCJI_EDYTORA = "/edytor-licencje.txt"
TYP_LICENCJI_EDYTORA = "text/plain; charset=utf-8"
PLIK_TERMINALA = Path("template") / "terminal" / "terminal.js"
ADRES_TERMINALA = "/terminal.js"
PLIK_LICENCJI_TERMINALA = Path("template") / "terminal" / "licenses.txt"
ADRES_LICENCJI_TERMINALA = "/terminal-licencje.txt"
ZNACZNIK_WERSJI = "{{VERSION}}"


PLIKI = {
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
    "/service-worker.js": ("service-worker.js", "text/javascript; charset=utf-8"),
    "/ikony/ikona-192.png": ("icons/icon-192.png", "image/png"),
    "/ikony/ikona-512.png": ("icons/icon-512.png", "image/png"),
    "/ikony/ikona-maskowalna-512.png": ("icons/icon-maskable-512.png", "image/png"),
    "/ikony/apple-touch-ikona.png": ("icons/apple-touch-icon.png", "image/png"),
    "/ikony/znaczek-96.png": ("icons/badge-96.png", "image/png"),
}


class Aplikacja:
    def __init__(self, katalog_aplikacji: Path) -> None:
        self.katalog = katalog_aplikacji / KATALOG
        self.plik_edytora = katalog_aplikacji / PLIK_EDYTORA
        self.plik_licencji = katalog_aplikacji / PLIK_LICENCJI_EDYTORA
        self.plik_terminala = katalog_aplikacji / PLIK_TERMINALA
        self.plik_licencji_terminala = katalog_aplikacji / PLIK_LICENCJI_TERMINALA
        self.katalog_szablonu = katalog_aplikacji / "template"

    def edytor(self, licencje: bool = False) -> tuple[bytes, str]:
        """Pakiet edytora kodu (albo teksty licencji bibliotek w nim zawartych), ładowany przez stronę dopiero przy otwarciu pliku;
        treść i skrót SHA-256 do nagłówka ETag."""
        tresc = (self.plik_licencji if licencje else self.plik_edytora).read_bytes()
        return tresc, hashlib.sha256(tresc).hexdigest()

    def terminal(self, licencje: bool = False) -> tuple[bytes, str]:
        """Pakiet terminala (xterm.js) albo teksty licencji jego bibliotek; ładowany przez stronę dopiero przy otwarciu terminala."""
        tresc = (self.plik_licencji_terminala if licencje else self.plik_terminala).read_bytes()
        return tresc, hashlib.sha256(tresc).hexdigest()

    def odczytaj(self, sciezka: str) -> tuple[bytes, str] | None:
        """Treść i typ pliku dla adresu z listy `PLIKI`; None dla każdego innego adresu. Brak pliku to błąd instalacji."""
        wpis = PLIKI.get(sciezka)
        if wpis is None:
            return None
        nazwa, typ = wpis
        tresc = (self.katalog / nazwa).read_bytes()
        if sciezka == "/service-worker.js":
            tresc = tresc.replace(ZNACZNIK_WERSJI.encode("ascii"), wersja_programu().encode("ascii", "replace"))
        return tresc, typ
