"""Adresy, z których właściciel zalogował się do diagnostyki: ich wizyty na witrynach to ruch własny, a nie odwiedziny.

Adresy trzymane są w osobnym pliku obok bazy odwiedzin, bo drugi serwer nie ma logowań we własnym dzienniku akcji: serwer
naprawczy przekazuje mu listę przy zapytaniach o odwiedziny. Plik ma prawa 0600, najwyżej 500 adresów i wpisy do 180 dni.
"""

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

NAZWA_PLIKU = "adresy-wlasciciela.json"
PREFIKS_DZIENNIKA = "akcje-"
MAKS_WPISOW = 500
MAKS_WIEK_DNI = 180
MAKS_ROZMIAR_DZIENNIKA_B = 64 * 1024 * 1024
_BLOKADA = threading.Lock()


def _teraz() -> float:
    return datetime.now(timezone.utc).timestamp()


def _poprawny_adres(tekst: object) -> str | None:
    from .odwiedziny_klasyfikacja import adres
    wynik = adres(tekst) if isinstance(tekst, str) else None
    return str(wynik) if wynik is not None else None


def _odczytaj(katalog: Path) -> tuple[dict[str, float], bool]:
    try:
        dane = json.loads((katalog / NAZWA_PLIKU).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, False
    adresy = dane.get("adresy") if isinstance(dane, dict) else None
    wynik: dict[str, float] = {}
    for tekst, czas in (adresy.items() if isinstance(adresy, dict) else ()):
        ip = _poprawny_adres(tekst)
        if ip is not None and isinstance(czas, (int, float)) and not isinstance(czas, bool):
            wynik[ip] = float(czas)
    return wynik, bool(dane.get("historia_zaimportowana")) if isinstance(dane, dict) else False


def _zapisz(katalog: Path, adresy: dict[str, float], historia: bool, teraz: float) -> None:
    granica = teraz - MAKS_WIEK_DNI * 86400
    zachowane = sorted(((a, c) for a, c in adresy.items() if c >= granica), key=lambda x: x[1], reverse=True)[:MAKS_WPISOW]
    katalog.mkdir(mode=0o700, parents=True, exist_ok=True)
    cel = katalog / NAZWA_PLIKU
    tymczasowy = katalog / (NAZWA_PLIKU + ".nowy")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(deskryptor, "w", encoding="utf-8") as plik:
        json.dump({"adresy": dict(zachowane), "historia_zaimportowana": historia}, plik)
    os.replace(tymczasowy, cel)


def wczytaj(katalog: Path) -> dict[str, float]:
    """Adres → czas ostatniego udanego logowania (sekundy Unix)."""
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
        adresy[adres] = max(teraz, adresy.get(adres, 0.0))
        _zapisz(katalog, adresy, historia, _teraz())


def scal(katalog: Path, nadeslane: object) -> None:
    """Dopisuje adresy nadesłane przez serwer naprawczy (adres → czas); niepoprawne wpisy są pomijane."""
    if not isinstance(nadeslane, dict):
        return
    with _BLOKADA:
        adresy, historia = _odczytaj(katalog)
        zmieniono = False
        for tekst, czas in nadeslane.items():
            ip = _poprawny_adres(tekst)
            if ip is None or not isinstance(czas, (int, float)) or isinstance(czas, bool) or czas <= adresy.get(ip, 0.0):
                continue
            adresy[ip] = float(czas)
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
                    adresy[ip] = max(czas, adresy.get(ip, 0.0))
        _zapisz(katalog, adresy, True, _teraz())
