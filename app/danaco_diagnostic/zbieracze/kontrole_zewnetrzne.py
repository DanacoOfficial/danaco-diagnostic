"""Wyniki kontroli przysyłane przez monitory aplikacji (np. e-kancelaria.app) przez pliki JSON w `data/kontrole/`.

Monitor aplikacji sprawdza to, czego nie widać z zewnątrz (usługi na pętli zwrotnej, kolejkę zadań, próbny bieg), sam
potwierdza awarię kilkoma kolejnymi próbami i zapisuje atomowo plik `<źródło>.json`. Usługa czyta katalog przy każdej
próbce: kontrola w stanie `blad` daje alarm krytyczny (a więc e-mail i push z serwera naprawczego), `uwaga` ostrzeżenie,
a plik starszy niż jego `waznosc_s` — alarm krytyczny o braku wyniku. Pliki muszą należeć do roota (albo konta usługi)
i nie mogą być zapisywalne dla grupy i innych, bo treść trafia do powiadomień właściciela.

Format (wersja 1): `{"wersja": 1, "zrodlo", "nazwa", "zmierzono" (ISO UTC), "waznosc_s", "kontrole": [{"klucz", "nazwa",
"stan": "ok"|"uwaga"|"blad", "tekst", "rada", "od"}]}`. Wymagane są `klucz`, `nazwa`, `stan` i `tekst` dla stanu innego
niż `ok`. Pola nieobowiązkowe (`rada`, `tekst` w stanie `ok`) można pominąć albo dać `null` lub pusty tekst — to znaczy „brak”,
a nie błąd pliku. Kontrola `uwaga` albo `blad` bez opisu nadal czyni plik nieczytelnym (alarm krytyczny).
"""

import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from ..kontekst import Kontekst, iso, unix_z_iso
from ..ustawienia import Ustawienia

KATALOG = "kontrole"
WERSJA_FORMATU = 1
MAKS_ROZMIAR_B = 64 * 1024
MAKS_PLIKOW = 20
MAKS_KONTROLI = 50
MAKS_TEKST = 500
MAKS_NAZWA = 120
WAZNOSC_MIN_S = 60
WAZNOSC_MAKS_S = 86400
STANY = ("ok", "uwaga", "blad")
NAZWA_PLIKU = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\.json$")
KLUCZ = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")


class BladPliku(ValueError):
    pass


def katalog(ustawienia: Ustawienia) -> Path:
    return ustawienia.katalog_danych / KATALOG


def _tekst(wartosc: Any, pole: str, maks: int, wymagany: bool = True) -> str | None:
    """Tekst po złączeniu białych znaków; pole nieobowiązkowe pominięte, `null` albo puste daje `None`."""
    if not wymagany and (wartosc is None or (isinstance(wartosc, str) and not wartosc.strip())):
        return None
    if not isinstance(wartosc, str) or not wartosc.strip():
        raise BladPliku(f"pole {pole} musi być niepustym tekstem")
    wartosc = " ".join(wartosc.split())
    return wartosc if len(wartosc) <= maks else wartosc[: maks - 1].rstrip() + "…"


def _czytaj(plik: Path) -> dict[str, Any]:
    """Treść pliku po kontroli właściciela, praw i rozmiaru; bez podążania za dowiązaniem."""
    deskryptor = os.open(plik, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(deskryptor, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise BladPliku("to nie jest zwykły plik")
        if info.st_uid not in (0, os.geteuid()) or info.st_mode & 0o022:
            raise BladPliku("plik musi należeć do roota i nie może być zapisywalny dla grupy ani innych")
        if info.st_size > MAKS_ROZMIAR_B:
            raise BladPliku(f"plik ma ponad {MAKS_ROZMIAR_B // 1024} KiB")
        try:
            return json.loads(f.read(MAKS_ROZMIAR_B + 1))
        except ValueError as blad:
            raise BladPliku("plik nie jest poprawnym JSON") from blad


def _kontrola(wpis: Any) -> dict[str, Any]:
    if not isinstance(wpis, dict):
        raise BladPliku("wpis kontroli musi być obiektem")
    klucz = wpis.get("klucz")
    if not isinstance(klucz, str) or not KLUCZ.match(klucz):
        raise BladPliku("klucz kontroli musi mieć małe litery, cyfry, kropki i myślniki (do 63 znaków)")
    if wpis.get("stan") not in STANY:
        raise BladPliku(f"stan kontroli {klucz} musi być jednym z: {', '.join(STANY)}")
    od = wpis.get("od")
    return {
        "klucz": klucz, "nazwa": _tekst(wpis.get("nazwa"), "nazwa", MAKS_NAZWA), "stan": wpis["stan"],
        "tekst": _tekst(wpis.get("tekst"), "tekst", MAKS_TEKST, wymagany=wpis["stan"] != "ok"),
        "rada": _tekst(wpis.get("rada"), "rada", MAKS_TEKST, wymagany=False),
        "od": iso(unix_z_iso(od)) if isinstance(od, str) else None,
    }


def wczytaj(plik: Path, teraz: float) -> dict[str, Any]:
    """Wpis źródła kontroli; błąd pliku nie przerywa odczytu pozostałych źródeł, tylko trafia do pola `blad`."""
    zrodlo = plik.stem
    wynik: dict[str, Any] = {"zrodlo": zrodlo, "nazwa": zrodlo, "plik": str(plik), "zmierzono": None, "waznosc_s": None,
                             "nieswieze": False, "kontrole": [], "blad": None}
    try:
        dane = _czytaj(plik)
        if not isinstance(dane, dict) or dane.get("wersja") != WERSJA_FORMATU:
            raise BladPliku(f"plik musi być obiektem w wersji {WERSJA_FORMATU}")
        if dane.get("zrodlo") != zrodlo:
            raise BladPliku("pole zrodlo musi być równe nazwie pliku")
        zmierzono = unix_z_iso(dane.get("zmierzono")) if isinstance(dane.get("zmierzono"), str) else None
        waznosc = dane.get("waznosc_s")
        if zmierzono is None:
            raise BladPliku("pole zmierzono musi być czasem ISO UTC")
        if isinstance(waznosc, bool) or not isinstance(waznosc, int) or not WAZNOSC_MIN_S <= waznosc <= WAZNOSC_MAKS_S:
            raise BladPliku(f"pole waznosc_s musi być liczbą sekund {WAZNOSC_MIN_S}–{WAZNOSC_MAKS_S}")
        kontrole = dane.get("kontrole")
        if not isinstance(kontrole, list) or len(kontrole) > MAKS_KONTROLI:
            raise BladPliku(f"pole kontrole musi być listą do {MAKS_KONTROLI} wpisów")
        lista = [_kontrola(k) for k in kontrole]
        if len({k["klucz"] for k in lista}) != len(lista):
            raise BladPliku("klucze kontroli muszą być różne")
        wynik.update(nazwa=_tekst(dane.get("nazwa"), "nazwa", MAKS_NAZWA), zmierzono=iso(zmierzono), waznosc_s=waznosc,
                     nieswieze=teraz - zmierzono > waznosc, kontrole=lista)
    except (OSError, BladPliku) as blad:
        wynik["blad"] = str(blad)
    return wynik


def zbierz(k: Kontekst) -> dict[str, Any]:
    """Sekcja `kontrole` stanu serwera: źródła z katalogu `data/kontrole` (brak katalogu = brak źródeł)."""
    sciezka = katalog(k.ustawienia)
    try:
        pliki = sorted(p for p in sciezka.iterdir() if NAZWA_PLIKU.match(p.name))[:MAKS_PLIKOW]
    except FileNotFoundError:
        pliki = []
    except OSError as blad:
        return {"dostepne": False, "powod": f"Nie udało się odczytać katalogu {sciezka}: {blad.strerror or blad}.", "zrodla": []}
    return {"dostepne": True, "katalog": str(sciezka), "zrodla": [wczytaj(p, k.teraz_unix()) for p in pliki]}
