"""Pliki aplikacji instalowanej na telefonie i komputerze: manifest, skrypt service workera i ikony.

Pliki leżą w katalogu szablonu i są jawne (nie zawierają danych właściciela), więc przeglądarka pobiera je bez logowania.
Skrypt service workera dostaje wersję programu w pierwszym wierszu, żeby każde wydanie zmieniało jego treść i przeglądarka
instalowała go na nowo.
"""

import hashlib
from pathlib import Path

from . import skladanie_interfejsu, wersja_programu

KATALOG = Path("szablon") / "aplikacja"
PLIK_EDYTORA = Path("szablon") / "edytor" / "edytor.js"
ADRES_EDYTORA = "/edytor.js"
TYP_EDYTORA = "text/javascript; charset=utf-8"
PLIK_LICENCJI_EDYTORA = Path("szablon") / "edytor" / "licencje.txt"
ADRES_LICENCJI_EDYTORA = "/edytor-licencje.txt"
TYP_LICENCJI_EDYTORA = "text/plain; charset=utf-8"
PLIK_TERMINALA = Path("szablon") / "terminal" / "terminal.js"
ADRES_TERMINALA = "/terminal.js"
PLIK_LICENCJI_TERMINALA = Path("szablon") / "terminal" / "licencje.txt"
ADRES_LICENCJI_TERMINALA = "/terminal-licencje.txt"
ADRES_HOOKOW = skladanie_interfejsu.PAKIET_HOOKOW.adres
ZNACZNIK_WERSJI = "{{WERSJA}}"
_pamiec_hookow: dict[Path, tuple[tuple[tuple[str, int, int], ...], str]] = {}


def pakiet_hookow(katalog_szablonu: Path) -> str:
    """Tekst pakietu karty „Hooki” złożony z modułów i arkusza szablonu; pamiętany do zmiany któregoś z plików (strona liczy z niego skrót polityki treści)."""
    pakiet = skladanie_interfejsu.PAKIET_HOOKOW
    pliki = [katalog_szablonu / p for p in (*pakiet.moduly, *pakiet.arkusze)]
    odcisk = tuple((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in pliki)
    wpis = _pamiec_hookow.get(katalog_szablonu)
    if wpis is None or wpis[0] != odcisk:
        wpis = (odcisk, skladanie_interfejsu.zloz_pakiet_na_zadanie(katalog_szablonu.resolve(), pakiet))
        _pamiec_hookow[katalog_szablonu] = wpis
    return wpis[1]


PLIKI = {
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
    "/service-worker.js": ("service-worker.js", "text/javascript; charset=utf-8"),
    "/ikony/ikona-192.png": ("ikony/ikona-192.png", "image/png"),
    "/ikony/ikona-512.png": ("ikony/ikona-512.png", "image/png"),
    "/ikony/ikona-maskowalna-512.png": ("ikony/ikona-maskowalna-512.png", "image/png"),
    "/ikony/apple-touch-ikona.png": ("ikony/apple-touch-ikona.png", "image/png"),
    "/ikony/znaczek-96.png": ("ikony/znaczek-96.png", "image/png"),
}


class Aplikacja:
    def __init__(self, katalog_aplikacji: Path) -> None:
        self.katalog = katalog_aplikacji / KATALOG
        self.plik_edytora = katalog_aplikacji / PLIK_EDYTORA
        self.plik_licencji = katalog_aplikacji / PLIK_LICENCJI_EDYTORA
        self.plik_terminala = katalog_aplikacji / PLIK_TERMINALA
        self.plik_licencji_terminala = katalog_aplikacji / PLIK_LICENCJI_TERMINALA
        self.katalog_szablonu = katalog_aplikacji / "szablon"

    def edytor(self, licencje: bool = False) -> tuple[bytes, str]:
        """Pakiet edytora kodu (albo teksty licencji bibliotek w nim zawartych), ładowany przez stronę dopiero przy otwarciu pliku;
        treść i skrót SHA-256 do nagłówka ETag."""
        tresc = (self.plik_licencji if licencje else self.plik_edytora).read_bytes()
        return tresc, hashlib.sha256(tresc).hexdigest()

    def terminal(self, licencje: bool = False) -> tuple[bytes, str]:
        """Pakiet terminala (xterm.js) albo teksty licencji jego bibliotek; ładowany przez stronę dopiero przy otwarciu terminala."""
        tresc = (self.plik_licencji_terminala if licencje else self.plik_terminala).read_bytes()
        return tresc, hashlib.sha256(tresc).hexdigest()

    def hooki(self, licencje: bool = False) -> tuple[bytes, str]:
        """Pakiet karty „Hooki” (moduły i arkusz złożone z szablonu), ładowany przez stronę dopiero po wejściu na tę kartę; treść i skrót SHA-256 do nagłówka ETag."""
        del licencje
        tresc = pakiet_hookow(self.katalog_szablonu).encode("utf-8")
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
