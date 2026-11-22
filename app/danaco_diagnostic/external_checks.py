# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wyniki kontroli przysyłane przez monitory aplikacji (np. e-kancelaria.app) przez pliki JSON w `data/checks/`.

Monitor aplikacji sprawdza to, czego nie widać z zewnątrz (usługi na pętli zwrotnej, kolejkę zadań, próbny bieg), sam
potwierdza awarię kilkoma kolejnymi próbami i zapisuje atomowo plik `<źródło>.json`. Usługa czyta katalog przy każdej
próbce: kontrola w stanie `error` daje alarm krytyczny (a więc e-mail i push z serwera naprawczego), `warning` ostrzeżenie,
a plik starszy niż jego `valid_s` — alarm krytyczny o braku wyniku. Pliki muszą należeć do roota (albo konta usługi)
i nie mogą być zapisywalne dla grupy i innych, bo treść trafia do powiadomień właściciela.

Format (wersja 2, klucze angielskie): `{"version": 2, "source", "name", "measured_at" (ISO UTC), "valid_s", "checks": [{"key", "name",
"state": "ok"|"warning"|"error", "text", "advice", "since"}]}`. Wymagane są `key`, `name`, `state` i `text` dla stanu innego
niż `ok`. Pola nieobowiązkowe (`advice`, `text` w stanie `ok`) można pominąć albo dać `null` lub pusty tekst — to znaczy „brak”,
a nie błąd pliku. Kontrola `warning` albo `error` bez opisu nadal czyni plik nieczytelnym (alarm krytyczny). Wersja 1 (klucze polskie) nie jest
czytana: plik w starej wersji daje alarm o nieczytelnym wyniku do czasu, aż monitor zapisze go w wersji 2. Stan wewnętrzny panelu (sekcja `kontrole`
stanu serwera i alarmy) zachowuje swoje klucze; `jako_plik` zamienia je na klucze pliku dla monitorów zapisywanych w tej aplikacji.
"""

import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from .context import Kontekst, iso, unix_z_iso
from .settings import Ustawienia

KATALOG = "checks"
WERSJA_FORMATU = 2
MAKS_ROZMIAR_B = 64 * 1024
MAKS_PLIKOW = 20
MAKS_KONTROLI = 50
MAKS_TEKST = 500
MAKS_NAZWA = 120
WAZNOSC_MIN_S = 60
WAZNOSC_MAKS_S = 86400
STANY = ("ok", "uwaga", "blad")
# Stany w pliku (wersja 2) i ich odpowiedniki w stanie panelu.
STAN_PLIKU = {"ok": "ok", "warning": "uwaga", "error": "blad"}
STAN_DO_PLIKU = {wewnetrzny: plik for plik, wewnetrzny in STAN_PLIKU.items()}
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
    klucz = wpis.get("key")
    if not isinstance(klucz, str) or not KLUCZ.match(klucz):
        raise BladPliku("key kontroli musi mieć małe litery, cyfry, kropki i myślniki (do 63 znaków)")
    stan = STAN_PLIKU.get(wpis.get("state"))
    if stan is None:
        raise BladPliku(f"state kontroli {klucz} musi być jednym z: {', '.join(STAN_PLIKU)}")
    od = wpis.get("since")
    return {
        "klucz": klucz, "nazwa": _tekst(wpis.get("name"), "name", MAKS_NAZWA), "stan": stan,
        "tekst": _tekst(wpis.get("text"), "text", MAKS_TEKST, wymagany=stan != "ok"),
        "rada": _tekst(wpis.get("advice"), "advice", MAKS_TEKST, wymagany=False),
        "od": iso(unix_z_iso(od)) if isinstance(od, str) else None,
    }


def jako_plik(zrodlo: str, nazwa: str, zmierzono: str | None, waznosc_s: int, kontrole: list[dict[str, Any]]) -> dict[str, Any]:
    """Dokument pliku kontroli (wersja 2) z kontroli o kluczach panelu (`klucz`, `nazwa`, `stan` ok/uwaga/blad, `tekst`, `rada`, `od`)."""
    return {"version": WERSJA_FORMATU, "source": zrodlo, "name": nazwa, "measured_at": zmierzono, "valid_s": waznosc_s,
            "checks": [{"key": k["klucz"], "name": k["nazwa"], "state": STAN_DO_PLIKU[k["stan"]], "text": k.get("tekst"), "advice": k.get("rada"), "since": k.get("od")}
                       for k in kontrole]}


def wczytaj(plik: Path, teraz: float) -> dict[str, Any]:
    """Wpis źródła kontroli; błąd pliku nie przerywa odczytu pozostałych źródeł, tylko trafia do pola `blad`."""
    zrodlo = plik.stem
    wynik: dict[str, Any] = {"zrodlo": zrodlo, "nazwa": zrodlo, "plik": str(plik), "zmierzono": None, "waznosc_s": None,
                             "nieswieze": False, "kontrole": [], "blad": None}
    try:
        dane = _czytaj(plik)
        if not isinstance(dane, dict) or dane.get("version") != WERSJA_FORMATU:
            raise BladPliku(f"plik musi być obiektem w wersji {WERSJA_FORMATU} (pole version)")
        if dane.get("source") != zrodlo:
            raise BladPliku("pole source musi być równe nazwie pliku")
        zmierzono = unix_z_iso(dane.get("measured_at")) if isinstance(dane.get("measured_at"), str) else None
        waznosc = dane.get("valid_s")
        if zmierzono is None:
            raise BladPliku("pole measured_at musi być czasem ISO UTC")
        if isinstance(waznosc, bool) or not isinstance(waznosc, int) or not WAZNOSC_MIN_S <= waznosc <= WAZNOSC_MAKS_S:
            raise BladPliku(f"pole valid_s musi być liczbą sekund {WAZNOSC_MIN_S}–{WAZNOSC_MAKS_S}")
        kontrole = dane.get("checks")
        if not isinstance(kontrole, list) or len(kontrole) > MAKS_KONTROLI:
            raise BladPliku(f"pole checks musi być listą do {MAKS_KONTROLI} wpisów")
        lista = [_kontrola(k) for k in kontrole]
        if len({k["klucz"] for k in lista}) != len(lista):
            raise BladPliku("klucze kontroli muszą być różne")
        wynik.update(nazwa=_tekst(dane.get("name"), "name", MAKS_NAZWA), zmierzono=iso(zmierzono), waznosc_s=waznosc,
                     nieswieze=teraz - zmierzono > waznosc, kontrole=lista)
    except (OSError, BladPliku) as blad:
        wynik["blad"] = str(blad)
    return wynik


def zbierz(k: Kontekst) -> dict[str, Any]:
    """Sekcja `kontrole` stanu serwera: źródła z katalogu `data/checks` (brak katalogu = brak źródeł)."""
    sciezka = katalog(k.ustawienia)
    try:
        pliki = sorted(p for p in sciezka.iterdir() if NAZWA_PLIKU.match(p.name))[:MAKS_PLIKOW]
    except FileNotFoundError:
        pliki = []
    except OSError as blad:
        return {"dostepne": False, "powod": f"Nie udało się odczytać katalogu {sciezka}: {blad.strerror or blad}.", "zrodla": []}
    return {"dostepne": True, "katalog": str(sciezka), "zrodla": [wczytaj(p, k.teraz_unix()) for p in pliki]}
