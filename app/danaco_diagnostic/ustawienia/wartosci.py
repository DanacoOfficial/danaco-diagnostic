"""Odczyt pojedynczych wartości z danych pliku ustawień: tekst, liczba, liczba całkowita, ścieżka, lista tekstów, adres URL i IP.

Każda funkcja zwraca wartość domyślną przy braku pola i zgłasza `BladUstawien` z nazwą pola, gdy wartość ma zły typ albo zakres."""

import ipaddress
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..rdzen.bledy import BladUstawien
from .domyslne import WZORCE_ZAPOMNIANYCH_DOMYSLNE


def _blad(pole: str, opis: str) -> BladUstawien:
    return BladUstawien(f"Ustawienia: pole „{pole}” {opis}.")


def _tekst(dane: dict[str, Any], pole: str, domyslna: str | None = None) -> str:
    wartosc = dane.get(pole, domyslna)
    if not isinstance(wartosc, str) or not wartosc.strip():
        raise _blad(pole, "musi być niepustym tekstem")
    return wartosc.strip()


def _tekst_lub_nic(dane: dict[str, Any], pole: str, domyslna: str | None) -> str | None:
    wartosc = dane.get(pole, domyslna)
    if wartosc is None:
        return None
    if not isinstance(wartosc, str) or not wartosc.strip():
        raise _blad(pole, "musi być tekstem albo null")
    return wartosc.strip()


def _sciezka(dane: dict[str, Any], pole: str, domyslna: Path | None = None) -> Path:
    wartosc = dane.get(pole, str(domyslna) if domyslna is not None else None)
    if not isinstance(wartosc, str) or not wartosc.startswith("/"):
        raise _blad(pole, "musi być ścieżką bezwzględną")
    return Path(wartosc)


def _sciezka_lub_nic(dane: dict[str, Any], pole: str, domyslna: Path | None) -> Path | None:
    wartosc = dane.get(pole, str(domyslna) if domyslna is not None else None)
    if wartosc is None:
        return None
    if not isinstance(wartosc, str) or not wartosc.startswith("/"):
        raise _blad(pole, "musi być ścieżką bezwzględną albo null")
    return Path(wartosc)


def _sciezki(dane: dict[str, Any], pole: str, domyslne: tuple[Path, ...], nazwa: str) -> tuple[Path, ...]:
    wartosc = dane.get(pole, [str(s) for s in domyslne])
    if not isinstance(wartosc, list) or not all(isinstance(x, str) and x.startswith("/") for x in wartosc):
        raise _blad(f"{nazwa}.{pole}", "musi być listą ścieżek bezwzględnych")
    return tuple(Path(x) for x in wartosc)


def _lista_tekstow(dane: dict[str, Any], pole: str, domyslna: tuple[str, ...], sciezka: str | None = None) -> tuple[str, ...]:
    wartosc = dane.get(pole, list(domyslna))
    if not isinstance(wartosc, list) or not all(isinstance(x, str) and x.strip() for x in wartosc):
        raise _blad(sciezka or pole, "musi być listą niepustych tekstów")
    return tuple(x.strip() for x in wartosc)


def _wzorce_sciezek(dane: dict[str, Any], pole: str, domyslna: tuple[str, ...]) -> tuple[str, ...]:
    wartosci = _lista_tekstow(dane, pole, domyslna)
    if not all(w.startswith("/") for w in wartosci):
        raise _blad(pole, "musi być listą ścieżek bezwzględnych (wzorców glob)")
    return wartosci


def _liczba(dane: dict[str, Any], pole: str, domyslna: float, minimum: float, maksimum: float) -> float:
    wartosc = dane.get(pole, domyslna)
    if isinstance(wartosc, bool) or not isinstance(wartosc, (int, float)) or not minimum <= wartosc <= maksimum:
        raise _blad(pole, f"musi być liczbą od {minimum:g} do {maksimum:g}")
    return wartosc


def _calkowita(dane: dict[str, Any], pole: str, domyslna: int, minimum: int, maksimum: int) -> int:
    """Liczba całkowita z zakresu (liczba zmiennoprzecinkowa o całkowitej wartości też przechodzi, np. `587.0`)."""
    wartosc = dane.get(pole, domyslna)
    poprawna = not isinstance(wartosc, bool) and isinstance(wartosc, (int, float)) and float(wartosc).is_integer() and minimum <= wartosc <= maksimum
    if not poprawna:
        raise _blad(pole, f"musi być liczbą całkowitą od {minimum} do {maksimum}")
    return int(wartosc)


def _przelacznik(dane: dict[str, Any], pole: str, domyslna: bool, nazwa: str | None = None) -> bool:
    wartosc = dane.get(pole, domyslna)
    if not isinstance(wartosc, bool):
        raise _blad(nazwa or pole, "musi być wartością true albo false")
    return wartosc


def _adres_url(pole: str, adres: Any) -> str:
    if not isinstance(adres, str):
        raise _blad(pole, "musi zawierać adresy w formacie http://adres:port")
    czesci = urlsplit(adres)
    if czesci.scheme not in ("http", "https") or not czesci.hostname or czesci.path not in ("", "/") or czesci.query:
        raise _blad(pole, f"zawiera niepoprawny adres „{adres}” (oczekiwano http://adres:port)")
    return f"{czesci.scheme}://{czesci.netloc}"


def _adres_ip(pole: str, adres: Any) -> str:
    try:
        return str(ipaddress.IPv4Address(adres))
    except (ValueError, TypeError) as blad:
        raise _blad(pole, f"zawiera niepoprawny adres IPv4 „{adres}”") from blad


def _wzorce(dane: dict[str, Any]) -> tuple[str, ...]:
    wzorce = _lista_tekstow(dane, "wzorce", WZORCE_ZAPOMNIANYCH_DOMYSLNE)
    for wzorzec in wzorce:
        try:
            re.compile(wzorzec)
        except re.error as blad:
            raise _blad("zapomniane.wzorce", f"zawiera niepoprawne wyrażenie „{wzorzec}” ({blad})") from blad
    return wzorce
