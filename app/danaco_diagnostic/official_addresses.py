# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Adresy, z których właściciel zalogował się do diagnostyki: ich wizyty na witrynach to ruch własny, a nie odwiedziny.

Adresy trzymane są w osobnym pliku obok bazy odwiedzin, bo drugi serwer nie ma logowań we własnym dzienniku akcji: serwer
naprawczy przekazuje mu listę przy zapytaniach o odwiedziny. Plik ma prawa 0600, najwyżej 500 adresów, przy każdym
najwyżej 30 czasów logowań, a wpisy do 180 dni. Stary format (jeden czas przy adresie) jest odczytywany jako lista
z jednym czasem.
"""

import json
import math
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

NAZWA_PLIKU = "official-addresses.json"
PREFIKS_DZIENNIKA = "akcje-"
MAKS_WPISOW = 500
MAKS_WIEK_DNI = 180
MAKS_LOGOWAN_ADRESU = 30
# Logowania bliższe niż godzina tworzą jeden wpis: liczy się rozpiętość czasu, w której adres był używany, a nie liczba logowań.
SCALANIE_LOGOWAN_S = 3600
MAKS_ROZMIAR_DZIENNIKA_B = 64 * 1024 * 1024
_BLOKADA = threading.Lock()


def _teraz() -> float:
    return datetime.now(timezone.utc).timestamp()


def _poprawny_adres(tekst: object) -> str | None:
    from .visits_classification import adres
    wynik = adres(tekst) if isinstance(tekst, str) else None
    return str(wynik) if wynik is not None else None


Logowania = dict[str, list[float]]


def _czas_liczbowy(czas: object) -> float | None:
    if isinstance(czas, bool) or not isinstance(czas, (int, float)) or not math.isfinite(czas):
        return None
    return float(czas)


def czasy_logowan(wartosc: object) -> list[float]:
    """Posortowana lista czasów z pojedynczej liczby (stary format) albo z listy; niepoprawne wartości są pomijane."""
    surowe = wartosc if isinstance(wartosc, (list, tuple)) else [wartosc]
    return sorted(c for c in (_czas_liczbowy(x) for x in surowe) if c is not None)


def _dodaj_czas(czasy: list[float], czas: float) -> list[float]:
    for i, istniejacy in enumerate(czasy):
        if abs(istniejacy - czas) < SCALANIE_LOGOWAN_S:
            czasy[i] = max(istniejacy, czas)
            return sorted(czasy)
    return sorted([*czasy, czas])[-MAKS_LOGOWAN_ADRESU:]


def _polacz(czasy: list[float], dodatkowe: list[float]) -> list[float]:
    for czas in dodatkowe:
        czasy = _dodaj_czas(czasy, czas)
    return czasy


def _odczytaj(katalog: Path) -> tuple[Logowania, bool]:
    try:
        dane = json.loads((katalog / NAZWA_PLIKU).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, False
    adresy = dane.get("adresy") if isinstance(dane, dict) else None
    wynik: Logowania = {}
    for tekst, wartosc in (adresy.items() if isinstance(adresy, dict) else ()):
        ip = _poprawny_adres(tekst)
        czasy = czasy_logowan(wartosc)
        if ip is not None and czasy:
            wynik[ip] = _polacz(wynik.get(ip, []), czasy)
    return wynik, bool(dane.get("historia_zaimportowana")) if isinstance(dane, dict) else False


def _zapisz(katalog: Path, adresy: Logowania, historia: bool, teraz: float) -> None:
    granica = teraz - MAKS_WIEK_DNI * 86400
    aktualne = {a: [c for c in czasy if c >= granica] for a, czasy in adresy.items()}
    zachowane = sorted(((a, c) for a, c in aktualne.items() if c), key=lambda x: x[1][-1], reverse=True)[:MAKS_WPISOW]
    katalog.mkdir(mode=0o700, parents=True, exist_ok=True)
    cel = katalog / NAZWA_PLIKU
    tymczasowy = katalog / (NAZWA_PLIKU + ".nowy")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(deskryptor, "w", encoding="utf-8") as plik:
        json.dump({"adresy": dict(zachowane), "historia_zaimportowana": historia}, plik)
    os.replace(tymczasowy, cel)


def wczytaj(katalog: Path) -> Logowania:
    """Adres → rosnąca lista czasów udanych logowań (sekundy Unix)."""
    with _BLOKADA:
        return _odczytaj(katalog)[0]


def dopisz(katalog: Path, ip: str, czas: float | None = None) -> None:
    """Zapamiętuje adres udanego logowania (pełnego, z drugim krokiem)."""
    adres = _poprawny_adres(ip)
    if adres is None:
        return
    teraz = _teraz() if czas is None else czas
    with _BLOKADA:
        adresy, historia = _odczytaj(katalog)
        adresy[adres] = _dodaj_czas(adresy.get(adres, []), teraz)
        _zapisz(katalog, adresy, historia, _teraz())


def scal(katalog: Path, nadeslane: object) -> None:
    """Dopisuje adresy nadesłane przez serwer naprawczy (adres → czas albo lista czasów); niepoprawne wpisy są pomijane."""
    if not isinstance(nadeslane, dict):
        return
    with _BLOKADA:
        adresy, historia = _odczytaj(katalog)
        zmieniono = False
        for tekst, wartosc in nadeslane.items():
            ip = _poprawny_adres(tekst)
            czasy = czasy_logowan(wartosc)
            if ip is None or not czasy:
                continue
            obecne = adresy.get(ip, [])
            polaczone = _polacz(list(obecne), czasy)
            if polaczone != obecne:
                adresy[ip] = polaczone
                zmieniono = True
        if zmieniono:
            _zapisz(katalog, adresy, historia, _teraz())


def _czas_wpisu(tekst: object) -> float | None:
    if not isinstance(tekst, str):
        return None
    try:
        return datetime.strptime(tekst, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def importuj_historie(katalog: Path, katalog_logow: Path | None) -> None:
    """Jednorazowo wczytuje udane logowania ze wszystkich dzienników akcji, które są jeszcze na dysku."""
    with _BLOKADA:
        adresy, historia = _odczytaj(katalog)
        if historia or katalog_logow is None or not katalog_logow.is_dir():
            return
        for plik in sorted(katalog_logow.glob(PREFIKS_DZIENNIKA + "*.jsonl")):
            try:
                if plik.stat().st_size > MAKS_ROZMIAR_DZIENNIKA_B:
                    continue
                wiersze = plik.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for wiersz in wiersze:
                try:
                    wpis = json.loads(wiersz)
                except ValueError:
                    continue
                if not isinstance(wpis, dict) or wpis.get("zdarzenie") != "logowanie" or wpis.get("wynik") != "ok":
                    continue
                ip, czas = _poprawny_adres(wpis.get("zrodlo")), _czas_wpisu(wpis.get("czas"))
                if ip is not None and czas is not None:
                    adresy[ip] = _dodaj_czas(adresy.get(ip, []), czas)
        _zapisz(katalog, adresy, True, _teraz())
