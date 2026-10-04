"""Kosz /danaco/kosz: rozmiar, liczba wpisów, najstarszy wpis i termin kolejnego opróżnienia.

Wpisem jest element wrzucony do kosza przez nakładkę `rm` (nazwa zaczyna się od znacznika czasu wrzucenia);
katalogi pośrednie odwzorowujące ścieżkę źródłową nie są wpisami. Rozmiar liczy osobny wątek co kilkanaście
minut, żeby próbka procesów nie czekała na przejście po dużym koszu.
"""

import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .dziennik import dziennik
from .kontekst import BladZrodla, Kontekst, iso

ZNACZNIK_WPISU = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2})-(\d{2})-(\d{2})-")
LIMIT_PRZEJSCIA_S = 60.0
MAKS_GLEBOKOSC = 12
NAZWA_CZASOMIERZA = "danaco-kosz-czysc.timer"


class StanKosza:
    def __init__(self) -> None:
        self.blokada = threading.Lock()
        self.wynik: dict[str, Any] | None = None
        self.zmierzono = 0.0
        self.watek: threading.Thread | None = None


def _czas_z_nazwy(nazwa: str) -> float | None:
    dopasowanie = ZNACZNIK_WPISU.match(nazwa)
    if not dopasowanie:
        return None
    data, godz, min_, sek = dopasowanie.groups()
    try:
        return datetime.strptime(f"{data} {godz}:{min_}:{sek}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def _rozmiar_pliku(stat: os.stat_result, widziane: set[tuple[int, int]]) -> int:
    """Rozmiar pliku; twarde dowiązania do tego samego pliku liczone raz (jak w `du`)."""
    if stat.st_nlink > 1:
        klucz = (stat.st_dev, stat.st_ino)
        if klucz in widziane:
            return 0
        widziane.add(klucz)
    return stat.st_size


def _rozmiar_drzewa(sciezka: str, termin: float, widziane: set[tuple[int, int]]) -> int:
    razem = 0
    stos = [sciezka]
    while stos:
        if time.monotonic() > termin:
            raise TimeoutError("przejście po koszu trwa zbyt długo")
        try:
            with os.scandir(stos.pop()) as wpisy:
                for wpis in wpisy:
                    if wpis.is_dir(follow_symlinks=False):
                        stos.append(wpis.path)
                    else:
                        try:
                            razem += _rozmiar_pliku(wpis.stat(follow_symlinks=False), widziane)
                        except OSError:
                            continue
        except OSError:
            continue
    return razem


def zmierz(kosz: Path) -> dict[str, Any]:
    termin = time.monotonic() + LIMIT_PRZEJSCIA_S
    widziane: set[tuple[int, int]] = set()
    rozmiar = 0
    wpisy = 0
    najstarszy: float | None = None
    stos: list[tuple[str, int]] = [(str(kosz), 0)]
    while stos:
        katalog, glebokosc = stos.pop()
        try:
            with os.scandir(katalog) as elementy:
                zawartosc = list(elementy)
        except OSError:
            continue
        for element in zawartosc:
            czas_wpisu = _czas_z_nazwy(element.name)
            jest_katalogiem = element.is_dir(follow_symlinks=False)
            if czas_wpisu is not None or not jest_katalogiem or glebokosc >= MAKS_GLEBOKOSC:
                try:
                    stat = element.stat(follow_symlinks=False)
                except OSError:
                    continue
                wpisy += 1
                czas = czas_wpisu if czas_wpisu is not None else stat.st_ctime
                najstarszy = czas if najstarszy is None else min(najstarszy, czas)
                rozmiar += _rozmiar_drzewa(element.path, termin, widziane) if jest_katalogiem else _rozmiar_pliku(stat, widziane)
            else:
                stos.append((element.path, glebokosc + 1))
    return {"rozmiar_b": rozmiar, "wpisy": wpisy, "najstarszy": iso(najstarszy)}


def _odswiez(stan: StanKosza, kosz: Path) -> None:
    try:
        wynik = zmierz(kosz)
        zmierzono = time.time()
    except (OSError, TimeoutError) as blad:
        dziennik.blad_zrodla("kosz", blad)
        with stan.blokada:
            stan.wynik = {"dostepne": False, "powod": "Nie udało się zmierzyć kosza w wyznaczonym czasie."}
            stan.zmierzono = time.monotonic()
        return
    with stan.blokada:
        stan.wynik = {"dostepne": True, **wynik, "zmierzono": iso(zmierzono)}
        stan.zmierzono = time.monotonic()


def _nastepne_czyszczenie(k: Kontekst) -> str | None:
    try:
        kod, tekst = k.uruchom(
            ["systemctl", "show", NAZWA_CZASOMIERZA, "--timestamp=unix", "-p", "NextElapseUSecRealtime"], 5.0,
        )
    except BladZrodla as blad:
        dziennik.blad_zrodla("kosz.czasomierz", blad)
        return None
    if kod != 0:
        return None
    wartosc = tekst.strip().partition("=")[2]
    return iso(int(wartosc[1:])) if wartosc.startswith("@") and wartosc[1:].isdigit() else None


def zbierz(k: Kontekst) -> dict[str, Any]:
    """Ostatni zmierzony wynik; pomiar odświeża się w tle co `co_ile_s.kosz` sekund (pierwszy trwa chwilę)."""
    stan = k.pamiec("kosz", StanKosza)
    co_ile = k.ustawienia.co_ile_s["kosz"]
    with stan.blokada:
        trzeba = stan.wynik is None or time.monotonic() - stan.zmierzono >= co_ile
        pracuje = stan.watek is not None and stan.watek.is_alive()
        if trzeba and not pracuje:
            stan.watek = threading.Thread(target=_odswiez, args=(stan, k.ustawienia.kosz), name="kosz", daemon=True)
            stan.watek.start()
        wynik = dict(stan.wynik) if stan.wynik is not None else None
    if wynik is None:
        return {"dostepne": True, "rozmiar_b": None, "wpisy": None, "najstarszy": None, "nastepne_czyszczenie": None, "zmierzono": None}
    if wynik.get("dostepne"):
        wynik["nastepne_czyszczenie"] = _nastepne_czyszczenie(k)
    return wynik
