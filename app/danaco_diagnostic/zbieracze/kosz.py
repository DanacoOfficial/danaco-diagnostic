"""Kosz serwera (ustawienie `kosz`, np. /danaco-nexus/danaco-trash): rozmiar, liczba wpisów, najstarszy wpis i termin kolejnego opróżnienia.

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
from stat import S_ISDIR
from typing import Any

from ..dziennik import dziennik
from ..kontekst import BladZrodla, Kontekst, iso, unix_z_iso

ZNACZNIK_WPISU = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2})-(\d{2})-(\d{2})-")
ROZMIAR_BLOKU_STAT = 512
LIMIT_PRZEJSCIA_S = 60.0
MAKS_GLEBOKOSC = 12
MIN_PRZERWA_PO_ZMIANIE_S = 15.0
# Zadanie zaplanowane czyszczące kosz: jednostka o nowej nazwie (po zmianie nazw jednostek Danaco) i o dawnej; odczyt terminu próbuje
# obu po kolei, bo serwery mogą mieć różne nazwy. Tych samych nazw używa `akcje_zadan` do rozpoznania zadania czyszczenia (A03-13).
NAZWY_TIMERA_CZYSZCZENIA = ("danaco-trash-cleanup.timer", "danaco-kosz-czysc.timer")
NAZWY_CZASOMIERZA = NAZWY_TIMERA_CZYSZCZENIA  # alias do fali 3 (dawna nazwa; używa jej `kosz_wpisy` i `akcje_zadan`)
WAZNOSC_TERMINU_S = 300.0
PONOWIENIE_TERMINU_S = 30.0


class StanKosza:
    def __init__(self) -> None:
        self.blokada = threading.Lock()
        self.wynik: dict[str, Any] | None = None
        self.zmierzono = 0.0
        self.watek: threading.Thread | None = None
        # Termin następnego czyszczenia: odczyt z systemd co kilka minut zamiast przy każdej próbce (zmienia się raz na dobę).
        self.termin: tuple[float, str | None] | None = None
        # Ktoś zmienił kosz (przywrócił, usunął, opróżnił) po rozpoczęciu ostatniego pomiaru: kolejna próbka mierzy od nowa bez czekania na okres.
        self.nieaktualny = False


def czas_z_nazwy(nazwa: str) -> float | None:
    dopasowanie = ZNACZNIK_WPISU.match(nazwa)
    if not dopasowanie:
        return None
    data, godz, min_, sek = dopasowanie.groups()
    try:
        return datetime.strptime(f"{data} {godz}:{min_}:{sek}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def zajetosc(stat: os.stat_result, widziane: set[tuple[int, int]]) -> int:
    """Miejsce zajęte na dysku (przydzielone bloki, jak w `du`): plik rzadki liczy się tym, co faktycznie zajmuje,
    a twarde dowiązania do tego samego pliku liczą się raz."""
    if stat.st_nlink > 1 and not S_ISDIR(stat.st_mode):
        klucz = (stat.st_dev, stat.st_ino)
        if klucz in widziane:
            return 0
        widziane.add(klucz)
    return stat.st_blocks * ROZMIAR_BLOKU_STAT


def rozmiar_drzewa(sciezka: str, termin: float, widziane: set[tuple[int, int]]) -> int:
    """Miejsce zajęte przez zawartość katalogu: pliki, dowiązania i podkatalogi (bez samego katalogu)."""
    razem = 0
    stos = [sciezka]
    while stos:
        if time.monotonic() > termin:
            raise TimeoutError("przejście po koszu trwa zbyt długo")
        try:
            with os.scandir(stos.pop()) as wpisy:
                for wpis in wpisy:
                    try:
                        razem += zajetosc(wpis.stat(follow_symlinks=False), widziane)
                    except OSError:
                        continue
                    if wpis.is_dir(follow_symlinks=False):
                        stos.append(wpis.path)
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
            # Katalog kosza bywa płaski i ma setki tysięcy wpisów (571 tys. na danaco-nexus): wpisy są przetwarzane po jednym, bez listy
            # całego katalogu (lista obiektów DirEntry zajmowała ponad 150 MB w usłudze z limitem 768 MB).
            with os.scandir(katalog) as elementy:
                for element in elementy:
                    czas_wpisu = czas_z_nazwy(element.name)
                    jest_katalogiem = element.is_dir(follow_symlinks=False)
                    if czas_wpisu is not None or not jest_katalogiem or glebokosc >= MAKS_GLEBOKOSC:
                        try:
                            stat = element.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        wpisy += 1
                        czas = czas_wpisu if czas_wpisu is not None else stat.st_ctime
                        najstarszy = czas if najstarszy is None else min(najstarszy, czas)
                        rozmiar += zajetosc(stat, widziane)
                        if jest_katalogiem:
                            rozmiar += rozmiar_drzewa(element.path, termin, widziane)
                    else:
                        stos.append((element.path, glebokosc + 1))
        except OSError:
            continue
    return {"rozmiar_b": rozmiar, "wpisy": wpisy, "najstarszy": iso(najstarszy)}


def _odswiez(stan: StanKosza, kosz: Path) -> None:
    with stan.blokada:
        stan.nieaktualny = False
    try:
        wynik = zmierz(kosz)
        zmierzono = time.time()
    except (OSError, TimeoutError) as blad:
        dziennik.blad_zrodla("kosz", blad)
        with stan.blokada:
            # Poprzedni udany pomiar (z własnym czasem „zmierzono”) mówi więcej niż „niedostępne”: pomiar nie powiódł się, bo serwer jest przeciążony.
            if not (stan.wynik or {}).get("dostepne"):
                stan.wynik = {"dostepne": False, "powod": "Nie udało się zmierzyć kosza w wyznaczonym czasie."}
            stan.zmierzono = time.monotonic()
        return
    with stan.blokada:
        stan.wynik = {"dostepne": True, **wynik, "zmierzono": iso(zmierzono)}
        stan.zmierzono = time.monotonic()


def termin_z_timera(tekst: str) -> int | None:
    """Znacznik uniksowy z wyjścia `systemctl show --timestamp=unix -p NextElapseUSecRealtime` (`…=@1791409500`)."""
    wartosc = tekst.strip().partition("=")[2]
    return int(wartosc[1:]) if wartosc.startswith("@") and wartosc[1:].isdigit() else None


termin_z_czasomierza = termin_z_timera  # alias do fali 3 (dawna nazwa; używa jej `kosz_wpisy`)


def _nastepne_czyszczenie_z_pamieci(k: Kontekst, stan: StanKosza) -> str | None:
    """Termin z pamięci podręcznej; przy błędzie odczytu (przeciążony systemd) zostaje ostatni znany termin, o ile jeszcze nie minął."""
    teraz = time.monotonic()
    with stan.blokada:
        zapamietany = stan.termin
    if zapamietany is not None and teraz - zapamietany[0] < WAZNOSC_TERMINU_S:
        return zapamietany[1]
    odczytany = _nastepne_czyszczenie(k)
    if odczytany is None and zapamietany is not None and zapamietany[1] is not None and (unix_z_iso(zapamietany[1]) or 0) > k.teraz_unix():
        odczytany = zapamietany[1]
    with stan.blokada:
        # Brak terminu sprawdza się ponownie po krótkiej chwili, a nie dopiero po pełnym okresie ważności.
        stan.termin = (teraz if odczytany else teraz - WAZNOSC_TERMINU_S + PONOWIENIE_TERMINU_S, odczytany)
    return odczytany


def _nastepne_czyszczenie(k: Kontekst) -> str | None:
    for nazwa in NAZWY_TIMERA_CZYSZCZENIA:
        try:
            kod, tekst = k.uruchom(["systemctl", "show", nazwa, "--timestamp=unix", "-p", "NextElapseUSecRealtime"], 5.0)
        except BladZrodla as blad:
            dziennik.blad_zrodla("kosz.termin-czyszczenia", blad)
            return None
        if kod != 0:
            continue
        termin = termin_z_timera(tekst)
        if termin is not None:
            return iso(termin)
    return None


def oznacz_nieaktualny(k: Kontekst) -> None:
    """Zmiana kosza bez czekania: kolejna próbka zmierzy go od nowa, ale nie częściej niż co `MIN_PRZERWA_PO_ZMIANIE_S` (zmiany seriami nie zapętlą pomiarów)."""
    stan = k.pamiec("kosz", StanKosza)
    with stan.blokada:
        stan.nieaktualny = True


def odswiez_teraz(k: Kontekst, limit_s: float = 3.0) -> None:
    """Mierzy kosz po jego zmianie, nie czekając na okres pomiaru w tle: kończy trwający (mógł ruszyć przed zmianą) i uruchamia nowy, a czeka na
    nie łącznie najwyżej `limit_s`. Duży kosz mierzy się dłużej: wtedy pomiar kończy się w tle, a kolejna próbka widzi `nieaktualny` i mierzy ponownie."""
    stan = k.pamiec("kosz", StanKosza)
    koniec = time.monotonic() + limit_s
    with stan.blokada:
        stan.nieaktualny = True
        trwajacy = stan.watek if stan.watek is not None and stan.watek.is_alive() else None
    if trwajacy is not None:
        trwajacy.join(max(0.0, koniec - time.monotonic()))
    with stan.blokada:
        if stan.watek is not None and stan.watek.is_alive():
            return
        stan.watek = threading.Thread(target=_odswiez, args=(stan, k.ustawienia.kosz), name="kosz", daemon=True)
        stan.watek.start()
        nowy = stan.watek
    nowy.join(max(0.0, koniec - time.monotonic()))


def zbierz(k: Kontekst) -> dict[str, Any]:
    """Ostatni zmierzony wynik; pomiar odświeża się w tle co `co_ile_s.kosz` sekund (pierwszy trwa chwilę) i po każdej zmianie kosza."""
    stan = k.pamiec("kosz", StanKosza)
    co_ile = k.ustawienia.co_ile_s["kosz"]
    with stan.blokada:
        wiek = time.monotonic() - stan.zmierzono
        trzeba = stan.wynik is None or (stan.nieaktualny and wiek >= MIN_PRZERWA_PO_ZMIANIE_S) or wiek >= co_ile
        pracuje = stan.watek is not None and stan.watek.is_alive()
        if trzeba and not pracuje:
            stan.watek = threading.Thread(target=_odswiez, args=(stan, k.ustawienia.kosz), name="kosz", daemon=True)
            stan.watek.start()
        wynik = dict(stan.wynik) if stan.wynik is not None else None
    sciezka = str(k.ustawienia.kosz)
    if wynik is None:
        return {"dostepne": True, "sciezka": sciezka, "rozmiar_b": None, "wpisy": None, "najstarszy": None, "nastepne_czyszczenie": None, "zmierzono": None}
    wynik["sciezka"] = sciezka
    if wynik.get("dostepne"):
        wynik["nastepne_czyszczenie"] = _nastepne_czyszczenie_z_pamieci(k, stan)
    return wynik
