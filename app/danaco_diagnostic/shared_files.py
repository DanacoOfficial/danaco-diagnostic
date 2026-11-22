# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Repozytorium plików (`#/pliki-wspolne`): wspólny magazyn plików Danaco z katalogów skonfigurowanych w ustawieniach (`pliki_wspolne.katalogi`).

Przeglądanie, pobieranie i usuwanie idą przez eksplorator plików; ten moduł dokłada to, czego eksplorator nie ma:
- stan katalogów magazynu (czy istnieją, ile w nich plików i jak duże) z odczytu `lista` na serwerze, na którym leżą;
- wyszukiwanie po nazwie i po treści (operacja `wspolne-szukaj` na serwerze docelowym, jako odczyt, z limitami wyników i czasu);
- ulubione (plik JSON w danych usługi, do `maks_ulubionych` wpisów, tylko ścieżki w katalogach magazynu);
- zasady wysyłania: tylko do katalogu magazynu, bez nadpisywania istniejącego pliku, do `limit_wysylania_mb` (sprawdza je usługa przed przekazaniem
  strumienia serwerowi docelowemu).

Serwer docelowy nic nie wie o konfiguracji magazynu: o tym, które katalogi wolno przeszukiwać, decyduje usługa.
"""

import contextlib
import json
import os
import stat
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from . import explorer as eksplorator
from .explorer import BladPliku, ZasadyKosza
from .files import zapisz_atomowo
from .server_files import PlikiSerwerow
from .settings import KatalogWspolny, Ustawienia
from .authentication import BladAkcji

OPERACJE = ("wspolne-szukaj",)
MAKS_ZAPYTANIA = 200
MAKS_WYNIKOW = 200
MAKS_FRAGMENTOW = 3
MAKS_FRAGMENTU_ZNAKOW = 200
MAKS_TRESCI_B = 1024 * 1024
MAKS_PLIKOW_TRESCI = 5000
LIMIT_SZUKANIA_S = 20.0
LIMIT_USLUGI_SZUKANIA_S = 60
LIMIT_LISTY_S = 30
MAKS_KATALOGOW_ULUBIONYCH = 20
TRYBY = ("nazwa", "tresc", "oba")


# --- operacja na serwerze docelowym -------------------------------------------------------------------------------------

def _iso(czas: float) -> str:
    return datetime.fromtimestamp(czas, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fragmenty(sciezka: str, szukane: str) -> list[dict[str, Any]]:
    """Pierwsze wiersze pliku tekstowego (do 1 MiB, bez dowiązań), które zawierają szukany tekst; plik binarny albo nieczytelny nic nie daje."""
    try:
        deskryptor = os.open(sciezka, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)
    except OSError:
        return []
    try:
        with os.fdopen(deskryptor, "rb") as plik:
            dane = plik.read(MAKS_TRESCI_B + 1)
    except OSError:
        return []
    if len(dane) > MAKS_TRESCI_B or b"\x00" in dane[:8192]:
        return []
    wynik = []
    for numer, wiersz in enumerate(dane.decode("utf-8", errors="replace").splitlines(), 1):
        if szukane in wiersz.casefold():
            wynik.append({"wiersz": numer, "tekst": eksplorator.czytelny_tekst(wiersz.strip())[:MAKS_FRAGMENTU_ZNAKOW]})
            if len(wynik) >= MAKS_FRAGMENTOW:
                break
    return wynik


def szukaj(parametry: dict[str, Any]) -> dict[str, Any]:
    """Pliki i katalogi pod `sciezka`, których nazwa (`nazwa`) albo treść (`tresc`) zawiera `wzor` (bez rozróżniania wielkości liter)."""
    p = eksplorator.sciezka(parametry.get("sciezka"))
    wzor = parametry.get("wzor")
    if not isinstance(wzor, str) or not wzor.strip() or len(wzor) > MAKS_ZAPYTANIA:
        raise BladPliku("dane-niepoprawne", "Wpisz, czego szukać.")
    po_nazwie, po_tresci = parametry.get("nazwa") is True, parametry.get("tresc") is True
    if not po_nazwie and not po_tresci:
        raise BladPliku("dane-niepoprawne", "Wybierz, czy szukać w nazwach, w treści, czy w obu.")
    if not os.path.isdir(p):
        raise BladPliku("nie-katalog" if os.path.exists(p) else "nie-ma", f"{p} nie jest katalogiem." if os.path.exists(p) else f"Nie ma {p}.")
    szukane = wzor.strip().casefold()
    termin = time.monotonic() + LIMIT_SZUKANIA_S
    wyniki: list[dict[str, Any]] = []
    przerwane = None
    przejrzane = 0
    for katalog, podkatalogi, pliki in os.walk(p, onerror=lambda _blad: None, followlinks=False):
        podkatalogi[:] = sorted(d for d in podkatalogi if not d.startswith(eksplorator.PRZEDROSTEK_PROBKI_KOSZA))
        for nazwa, jest_katalogiem in [(d, True) for d in podkatalogi] + [(f, False) for f in sorted(pliki)]:
            sciezka = os.path.join(katalog, nazwa)
            try:
                st = os.lstat(sciezka)
            except OSError:
                continue
            dopasowanie, fragmenty = [], []
            if po_nazwie and szukane in nazwa.casefold():
                dopasowanie.append("nazwa")
            if po_tresci and not jest_katalogiem and stat.S_ISREG(st.st_mode) and przejrzane < MAKS_PLIKOW_TRESCI:
                przejrzane += 1
                fragmenty = _fragmenty(sciezka, szukane)
                if fragmenty:
                    dopasowanie.append("tresc")
            if dopasowanie:
                wyniki.append({
                    "sciezka": eksplorator.czytelny_tekst(sciezka), "nazwa": eksplorator.czytelny_tekst(nazwa), "typ": "katalog" if jest_katalogiem else "plik",
                    "rozmiar": None if jest_katalogiem else st.st_size, "zmieniono": _iso(st.st_mtime), "dopasowanie": dopasowanie, "fragmenty": fragmenty,
                })
            if len(wyniki) >= MAKS_WYNIKOW:
                przerwane = "limit-wynikow"
                break
        if przerwane is None and time.monotonic() > termin:
            przerwane = "limit-czasu"
        if przerwane is None and po_tresci and przejrzane >= MAKS_PLIKOW_TRESCI:
            przerwane = "limit-plikow"
        if przerwane is not None:
            break
    return {"sciezka": p, "wzor": wzor.strip(), "wyniki": wyniki, "przerwane": przerwane, "przejrzane_pliki": przejrzane}


def wykonawca(dalej: Callable[..., dict[str, Any] | None]) -> Callable[..., dict[str, Any] | None]:
    """Obsługa operacji `wspolne-szukaj`; pozostałe operacje eksploratora idą do `dalej`."""

    def wykonaj(operacja: str, parametry: Any, zasady: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
        if operacja not in OPERACJE:
            return dalej(operacja, parametry, zasady, wejscie, wyjscie)
        if not isinstance(parametry, dict):
            raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
        return szukaj(parametry)

    return wykonaj


# --- po stronie usługi ------------------------------------------------------------------------------------------------

def _wewnatrz(katalog: str, sciezka: str) -> bool:
    return sciezka == katalog or sciezka.startswith(katalog.rstrip("/") + "/")


def _blad_katalogu(blad: BladAkcji) -> dict[str, str]:
    return {"kod": blad.kod, "komunikat": blad.komunikat}


class UslugaPlikowWspolnych:
    def __init__(self, ustawienia: Callable[[], Ustawienia], pliki: PlikiSerwerow, zegar: Callable[[], float] = time.time) -> None:
        self._ustawienia = ustawienia
        self._pliki = pliki
        self._zegar = zegar
        self._blokada = threading.Lock()

    @property
    def _konfiguracja(self):
        return self._ustawienia().pliki_wspolne

    @property
    def plik_ulubionych(self) -> Path:
        return self._ustawienia().wyjscie / "data" / "pliki-wspolne" / "ulubione.json"

    def katalog(self, id_katalogu: Any) -> KatalogWspolny:
        for katalog in self._konfiguracja.katalogi:
            if katalog.id == id_katalogu:
                return katalog
        raise BladAkcji("nie-ma", "Nie ma takiego katalogu w repozytorium plików.")

    def katalog_dla(self, serwer: str, sciezka: str) -> KatalogWspolny | None:
        """Katalog magazynu, w którym leży ścieżka (po normalizacji), albo None."""
        try:
            normalna = eksplorator.sciezka(sciezka)
        except BladPliku:
            return None
        return next((k for k in self._konfiguracja.katalogi if k.serwer == serwer and _wewnatrz(k.sciezka, normalna)), None)

    # --- stan katalogów ---------------------------------------------------------------------------

    def _opis_katalogu(self, katalog: KatalogWspolny) -> dict[str, Any]:
        opis: dict[str, Any] = {"id": katalog.id, "nazwa": katalog.nazwa, "serwer": katalog.serwer, "sciezka": katalog.sciezka,
                                "istnieje": False, "plikow": None, "katalogow": None, "rozmiar": None, "zmieniono": None, "blad": None}
        try:
            wynik = self._pliki.json(katalog.serwer, "lista", {"sciezka": katalog.sciezka}, czas_s=LIMIT_LISTY_S)
        except BladAkcji as blad:
            opis["blad"] = _blad_katalogu(blad)
            return opis
        wpisy = [w for w in wynik.get("wpisy", []) if isinstance(w, dict)]
        pliki = [w for w in wpisy if w.get("typ") == "plik"]
        opis.update({
            "istnieje": True, "plikow": len(pliki), "katalogow": sum(1 for w in wpisy if w.get("typ") == "katalog"),
            "rozmiar": sum(w["rozmiar"] for w in pliki if isinstance(w.get("rozmiar"), int)),
            "zmieniono": max((w["zmieniono"] for w in wpisy if isinstance(w.get("zmieniono"), str)), default=None),
        })
        return opis

    def przeglad(self) -> dict[str, Any]:
        konfiguracja = self._konfiguracja
        return {
            "katalogi": [self._opis_katalogu(k) for k in konfiguracja.katalogi],
            "limit_wysylania_b": konfiguracja.limit_wysylania_mb * 1024 * 1024,
            "ulubione": self.ulubione(),
        }

    # --- wyszukiwanie ------------------------------------------------------------------------------

    def wyszukaj(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        zapytanie, tryb = zadanie.get("zapytanie"), zadanie.get("tryb", "oba")
        if not isinstance(zapytanie, str) or not zapytanie.strip() or len(zapytanie) > MAKS_ZAPYTANIA:
            raise BladAkcji("dane-niepoprawne", "Wpisz, czego szukać (do 200 znaków).")
        if tryb not in TRYBY:
            raise BladAkcji("dane-niepoprawne", "Niepoprawny sposób szukania.")
        id_katalogu = zadanie.get("katalog")
        katalogi = [self.katalog(id_katalogu)] if id_katalogu not in (None, "") else list(self._konfiguracja.katalogi)
        wyniki: list[dict[str, Any]] = []
        bledy: list[dict[str, Any]] = []
        przerwane = False
        for katalog in katalogi:
            try:
                wynik = self._pliki.json(katalog.serwer, "wspolne-szukaj", {"sciezka": katalog.sciezka, "wzor": zapytanie, "nazwa": tryb in ("nazwa", "oba"),
                                                                           "tresc": tryb in ("tresc", "oba")}, czas_s=LIMIT_USLUGI_SZUKANIA_S)
            except BladAkcji as blad:
                bledy.append({"katalog": katalog.id, **_blad_katalogu(blad)})
                continue
            przerwane = przerwane or bool(wynik.get("przerwane"))
            for wpis in wynik.get("wyniki", []):
                wyniki.append({**wpis, "katalog": katalog.id, "serwer": katalog.serwer})
        wyniki = wyniki[:MAKS_WYNIKOW]
        return {"zapytanie": zapytanie.strip(), "tryb": tryb, "wyniki": wyniki, "przerwane": przerwane, "bledy": bledy}

    # --- ulubione ----------------------------------------------------------------------------------

    def _wczytaj_ulubione(self) -> list[dict[str, Any]]:
        try:
            dane = json.loads(self.plik_ulubionych.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        wpisy = dane.get("ulubione") if isinstance(dane, dict) else None
        wynik = []
        for wpis in wpisy if isinstance(wpisy, list) else []:
            if isinstance(wpis, dict) and isinstance(wpis.get("serwer"), str) and isinstance(wpis.get("sciezka"), str) and isinstance(wpis.get("dodano"), str):
                wynik.append({"serwer": wpis["serwer"], "sciezka": wpis["sciezka"], "dodano": wpis["dodano"]})
        return wynik

    def ulubione(self) -> list[dict[str, Any]]:
        """Ulubione z aktualnym stanem pliku (rozmiar, data, czy jeszcze istnieje); odczyt katalogu raz na katalog, błąd odczytu nie psuje listy."""
        with self._blokada:
            wpisy = self._wczytaj_ulubione()
        katalogi: dict[tuple[str, str], dict[str, dict[str, Any]] | None] = {}
        wynik = []
        for wpis in wpisy:
            klucz = (wpis["serwer"], os.path.dirname(wpis["sciezka"]) or "/")
            if klucz not in katalogi:
                katalogi[klucz] = None
                if len(katalogi) <= MAKS_KATALOGOW_ULUBIONYCH:
                    with contextlib.suppress(BladAkcji):
                        lista = self._pliki.json(klucz[0], "lista", {"sciezka": klucz[1]}, czas_s=LIMIT_LISTY_S)
                        katalogi[klucz] = {w["nazwa"]: w for w in lista.get("wpisy", []) if isinstance(w, dict) and isinstance(w.get("nazwa"), str)}
            wpisy_katalogu = katalogi[klucz]
            nazwa = os.path.basename(wpis["sciezka"])
            szczegoly = wpisy_katalogu.get(nazwa) if wpisy_katalogu is not None else None
            wspolny = self.katalog_dla(wpis["serwer"], wpis["sciezka"])
            wynik.append({**wpis, "nazwa": nazwa, "katalog": wspolny.id if wspolny else None,
                          "istnieje": None if wpisy_katalogu is None else szczegoly is not None,
                          "rozmiar": szczegoly.get("rozmiar") if szczegoly else None, "zmieniono": szczegoly.get("zmieniono") if szczegoly else None,
                          "typ": szczegoly.get("typ") if szczegoly else None})
        return wynik

    def ustaw_ulubiony(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        serwer, sciezka, ulubiony = zadanie.get("serwer"), zadanie.get("sciezka"), zadanie.get("ulubiony")
        if not isinstance(serwer, str) or not isinstance(sciezka, str) or not isinstance(ulubiony, bool):
            raise BladAkcji("dane-niepoprawne", "Wskaż serwer, ścieżkę i czy ma być ulubionym.")
        try:
            normalna = eksplorator.sciezka(sciezka)
        except BladPliku as blad:
            raise BladAkcji(blad.kod, blad.komunikat) from blad
        wspolny = self.katalog_dla(serwer, normalna)
        if wspolny is None or normalna == wspolny.sciezka:
            raise BladAkcji("sciezka-chroniona", "Do ulubionych można dodać tylko plik albo katalog wewnątrz katalogu repozytorium plików.")
        with self._blokada:
            wpisy = [w for w in self._wczytaj_ulubione() if not (w["serwer"] == serwer and w["sciezka"] == normalna)]
            if ulubiony:
                if len(wpisy) >= self._konfiguracja.maks_ulubionych:
                    raise BladAkcji("limit-wpisow", f"Można mieć najwyżej {self._konfiguracja.maks_ulubionych} ulubionych.")
                wpisy.append({"serwer": serwer, "sciezka": normalna, "dodano": datetime.fromtimestamp(self._zegar(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
            zapisz_atomowo(self.plik_ulubionych, json.dumps({"ulubione": wpisy}, ensure_ascii=False, indent=2) + "\n", 0o600)
        return {"serwer": serwer, "sciezka": normalna, "ulubiony": ulubiony, "liczba": len(wpisy)}

    # --- wysyłanie ----------------------------------------------------------------------------------

    def sprawdz_wysylanie(self, id_katalogu: str, serwer: str, katalog: str, rozmiar: int) -> None:
        """Wysłanie do magazynu: katalog docelowy leży w wybranym katalogu magazynu na jego serwerze, a plik mieści się w limicie."""
        wybrany = self.katalog(id_katalogu)
        try:
            docelowy = eksplorator.sciezka(katalog)
        except BladPliku as blad:
            raise BladAkcji(blad.kod, blad.komunikat) from blad
        if wybrany.serwer != serwer or not _wewnatrz(wybrany.sciezka, docelowy):
            raise BladAkcji("sciezka-chroniona", "Pliki do repozytorium plików można wysyłać tylko do jego katalogów.")
        limit = self._konfiguracja.limit_wysylania_mb * 1024 * 1024
        if rozmiar > limit:
            raise BladAkcji("za-duzy", f"Plik jest za duży do repozytorium plików (limit {self._konfiguracja.limit_wysylania_mb} MiB).")
