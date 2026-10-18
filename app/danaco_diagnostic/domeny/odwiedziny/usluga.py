"""Statystyki odwiedzin w usłudze: wątek zbierania z dzienników Caddy tego serwera oraz zapytania obejmujące wszystkie serwery.

Zbieranie i (na serwerze naprawczym) Search Console działają w wątku `odwiedziny`, a miesięczne pobieranie baz lokalizacji IP
w osobnym wątku `odwiedziny-geolokalizacja`, bo trwa minuty i nie może wstrzymywać zbierania. Zapytania do innych serwerów (sąsiadów)
idą tą samą drogą co operacje na plikach: SSH i `sudo danaco-diagnostic odwiedziny …` (bez nowego portu), a wynik jest
scalany z lokalnym. Brak odpowiedzi któregoś serwera nie psuje strony: pokazuje dane tych, które odpowiedziały.
"""

import json
import shlex
import subprocess
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ... import adresy_wlasciciela as modul_adresow
from . import zapytania
from ...dziennik import dziennik
from .geolokalizacja import AktualizacjaGeolokalizacji, Geolokalizacja
from ...kontekst import SRODOWISKO_POLECEN
from .baza import Baza, polaczenie_odczytu
from .baza import NAZWA_PLIKU as NAZWA_BAZY
from .zbieranie import Zbieracz
from ...sasiedzi import ssh_do
from .search_console import Pobieranie, sprawdz_parametry, zestawienie
from ...ustawienia import Ustawienia
from ...uwierzytelnianie import BladAkcji

NAKLADKA = "/usr/local/sbin/danaco-diagnostic"
LIMIT_ZDALNY_S = 45
WAZNOSC_PODRECZNA_S = 15.0
MAKS_PODRECZNYCH = 64
NAZWY_ZAPYTAN = ("witryny", "przeglad", "wizyty", "wizyta", "teraz", "google")
ZAPYTANIA_SERWEROW = ("witryny", "przeglad", "wizyty", "wizyta", "teraz")
LICENCJA_GEOLOKALIZACJI = "IP geolocation by DB-IP"


class Odwiedziny:
    def __init__(self, ustawienia: Callable[[], Ustawienia], zegar: Callable[[], float] = time.time) -> None:
        self._ustawienia = ustawienia
        self._zegar = zegar
        self._zatrzymaj = threading.Event()
        self._watek: threading.Thread | None = None
        self._watek_geolokalizacji: threading.Thread | None = None
        self._baza: Baza | None = None
        self._zbieracz: Zbieracz | None = None
        self._geo: Geolokalizacja | None = None
        self._pobieranie_gsc: Pobieranie | None = None
        self._blokada = threading.Lock()
        self._podreczne: dict[str, tuple[float, dict[str, Any]]] = {}
        # Program wykonujący zapytania na innym serwerze; staging podstawia tu testowaną wersję zamiast zainstalowanej.
        self.program_zdalny: list[str] = [NAKLADKA]

    # --- wątek zbierania -----------------------------------------------------------------------

    def uruchom(self) -> None:
        ustawienia = self._ustawienia()
        if not ustawienia.odwiedziny.wlaczone or self._watek is not None:
            return
        self._baza = Baza(ustawienia.katalog_odwiedzin)
        self._geo = Geolokalizacja(ustawienia.katalog_odwiedzin / "geo") if ustawienia.odwiedziny.geolokalizacja else None
        self._zbieracz = Zbieracz(self._baza, ustawienia.odwiedziny, self._geo, self._zegar, katalog_logow=ustawienia.katalog_logow)
        if ustawienia.odwiedziny.search_console is not None:
            self._pobieranie_gsc = Pobieranie(self._baza, ustawienia.odwiedziny.search_console, zegar=self._zegar)
        self._watek = threading.Thread(target=self._petla, name="odwiedziny", daemon=True)
        self._watek.start()
        if self._geo is not None:
            # Pobieranie baz trwa minuty; w osobnym wątku nie wstrzymuje zbierania odwiedzin.
            self._watek_geolokalizacji = threading.Thread(target=self._petla_geolokalizacji, name="odwiedziny-geolokalizacja", daemon=True)
            self._watek_geolokalizacji.start()

    def zatrzymaj(self) -> None:
        self._zatrzymaj.set()
        if self._watek is not None:
            self._watek.join(10)
            self._watek = None
        if self._watek_geolokalizacji is not None:
            self._watek_geolokalizacji.join(10)
            self._watek_geolokalizacji = None
        if self._geo is not None:
            self._geo.zamknij()
        if self._baza is not None:
            self._baza.zamknij()
            self._baza = None

    def _co_ile_s(self) -> float:
        """Odstęp obiegu czytany z żywych ustawień przy każdym obiegu, żeby przeładowanie ustawień działało bez restartu wątku."""
        return self._ustawienia().odwiedziny.co_ile_s

    def _petla(self) -> None:
        while not self._zatrzymaj.is_set():
            poczatek = time.monotonic()
            self._krok("zbieranie", lambda: self._zbieracz.cykl() if self._zbieracz is not None else None)
            if self._pobieranie_gsc is not None:
                self._krok("search-console", self._krok_gsc)
            self._zatrzymaj.wait(max(1.0, self._co_ile_s() - (time.monotonic() - poczatek)))

    def _petla_geolokalizacji(self) -> None:
        aktualizacja = AktualizacjaGeolokalizacji(self._ustawienia().katalog_odwiedzin / "geo", zegar=self._zegar)
        while not self._zatrzymaj.is_set():
            self._krok("geolokalizacja", aktualizacja.aktualizuj)
            self._zatrzymaj.wait(max(1.0, self._co_ile_s()))

    def _krok_gsc(self) -> None:
        if self._pobieranie_gsc is not None and self._pobieranie_gsc.potrzebne():
            self._pobieranie_gsc.odswiez()

    @staticmethod
    def _krok(nazwa: str, funkcja: Callable[[], Any]) -> None:
        try:
            funkcja()
        except Exception as blad:  # noqa: BLE001 — błąd jednego kroku nie zatrzymuje zbierania odwiedzin
            dziennik.blad_zrodla(f"odwiedziny-{nazwa}", blad)

    # --- zapytania lokalne ---------------------------------------------------------------------

    def lokalnie(self, nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
        """Wynik z bazy tego serwera; to samo wykonuje polecenie `danaco-diagnostic odwiedziny` na innym serwerze."""
        return wykonaj_na_bazie(self._ustawienia(), nazwa, parametry, self._zegar())

    # --- zapytania wszystkich serwerów ---------------------------------------------------------

    def _zdalnie(self, serwer: str, nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
        ustawienia = self._ustawienia()
        sasiad = ustawienia.sasiad(serwer)
        if sasiad is None or not sasiad.ssh:
            raise BladAkcji("serwer-nieznany", f"Serwera {serwer} nie ma na liście.")
        if ustawienia.odwiedziny.pomijaj_adresy_logowania:
            # Inny serwer nie ma logowań we własnym dzienniku, więc dostaje adresy właściciela przy zapytaniu i dopisuje je do swojego pliku.
            parametry = {**parametry, "adresy_wlasciciela": modul_adresow.wczytaj(ustawienia.katalog_odwiedzin)}
        # Parametry idą pierwszym wierszem standardowego wejścia: argumenty widać w dzienniku sudo i na liście procesów, a zawierają adresy właściciela i frazy z filtrów.
        polecenie = ssh_do(sasiad, "sudo -n " + shlex.join([*self.program_zdalny, "odwiedziny", nazwa, "-"]))
        wejscie = (json.dumps(parametry, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            wynik = subprocess.run(polecenie, input=wejscie, capture_output=True, timeout=LIMIT_ZDALNY_S, env=SRODOWISKO_POLECEN, check=False)
        except (OSError, subprocess.TimeoutExpired) as blad:
            raise BladAkcji("serwer-niedostepny", f"Serwer {serwer} nie odpowiedział na czas.") from blad
        try:
            dane = json.loads(wynik.stdout)
        except ValueError as blad:
            raise BladAkcji("serwer-niedostepny", f"Serwer {serwer} nie zwrócił danych o odwiedzinach.") from blad
        if not isinstance(dane, dict) or dane.get("ok") is not True:
            komunikat = dane.get("komunikat") if isinstance(dane, dict) else None
            raise BladAkcji("serwer-niedostepny", komunikat if isinstance(komunikat, str) else f"Serwer {serwer} nie zwrócił danych o odwiedzinach.")
        return dane

    def _sasiedzi(self) -> list[str]:
        return [s.serwer for s in self._ustawienia().sasiedzi if s.ssh and not s.wylaczony]

    def _zbierz(self, nazwa: str, parametry: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        """Wynik lokalny i wyniki innych serwerów (równolegle); serwery, które nie odpowiedziały, trafiają na listę błędów."""
        ustawienia = self._ustawienia()
        serwery = self._sasiedzi() if nazwa in ZAPYTANIA_SERWEROW else []
        wyniki = [self.lokalnie(nazwa, parametry)]
        bledy: list[dict[str, str]] = []
        if serwery:
            with ThreadPoolExecutor(max_workers=len(serwery), thread_name_prefix="odwiedziny-zdalne") as pula:
                zadania = {serwer: pula.submit(self._zdalnie, serwer, nazwa, parametry) for serwer in serwery}
                for serwer, zadanie in zadania.items():
                    try:
                        wyniki.append(zadanie.result())
                    except BladAkcji as blad:
                        dziennik.info(f"odwiedziny: brak danych z serwera {serwer}: {blad.komunikat}")
                        bledy.append({"serwer": serwer, "powod": blad.komunikat})
        for wynik in wyniki:
            wynik.setdefault("serwer", ustawienia.serwer)
        return wyniki, bledy

    def wykonaj(self, nazwa: str, surowe: dict[str, Any]) -> dict[str, Any]:
        if nazwa not in NAZWY_ZAPYTAN:
            raise BladAkcji("nie-ma", "Nie ma takiego zestawienia.")
        klucz = nazwa + json.dumps(surowe, sort_keys=True, ensure_ascii=False)
        teraz = time.monotonic()
        with self._blokada:
            trafienie = self._podreczne.get(klucz)
            if trafienie is not None and teraz - trafienie[0] < WAZNOSC_PODRECZNA_S:
                return trafienie[1]
        wynik = self._wykonaj(nazwa, surowe)
        with self._blokada:
            if len(self._podreczne) >= MAKS_PODRECZNYCH:
                self._podreczne.clear()
            self._podreczne[klucz] = (teraz, wynik)
        return wynik

    def _wykonaj(self, nazwa: str, surowe: dict[str, Any]) -> dict[str, Any]:
        ustawienia = self._ustawienia()
        if nazwa == "google":
            parametry = zapytania.normalizuj(sprawdz_parametry(surowe), self._zegar())
            parametry["wlasciwosc"] = surowe.get("wlasciwosc") or None
            return {**self.lokalnie("google", parametry), "serwer": ustawienia.serwer}
        parametry = zapytania.normalizuj(surowe, self._zegar())
        zdalne = {**parametry, "okres": "wlasny"}
        if nazwa == "wizyta":
            return self._wizyta(parametry)
        wyniki, bledy = self._zbierz(nazwa, zdalne)
        if nazwa == "przeglad":
            wynik = zapytania.scal_przeglad(wyniki)
        elif nazwa == "wizyty":
            wynik = zapytania.scal_wizyty(wyniki, parametry["strona"], parametry["na_stronie"])
        elif nazwa == "teraz":
            wynik = zapytania.scal_teraz(wyniki)
        else:
            wynik = zapytania.scal_witryny(wyniki)
            wynik["geolokalizacja"] = self._stan_geolokalizacji()
            wynik["google"] = {"dostepne": ustawienia.odwiedziny.search_console is not None}
        wynik["serwery_bez_danych"] = bledy
        wynik["licencja_geolokalizacji"] = LICENCJA_GEOLOKALIZACJI
        return wynik

    def _wizyta(self, parametry: dict[str, Any]) -> dict[str, Any]:
        identyfikator = parametry.get("id") or ""
        serwer, _, numer = identyfikator.rpartition(":")
        if not serwer or not (numer.isascii() and numer.isdigit()):
            raise BladAkcji("dane-niepoprawne", "Niepoprawny identyfikator wizyty.")
        if serwer == self._ustawienia().serwer:
            return {**self.lokalnie("wizyta", {"id": numer}), "serwer": serwer}
        return {**self._zdalnie(serwer, "wizyta", {"id": numer}), "serwer": serwer}

    def _stan_geolokalizacji(self) -> dict[str, Any]:
        ustawienia = self._ustawienia()
        if not ustawienia.odwiedziny.geolokalizacja:
            return {"dostepna": False}
        stan = AktualizacjaGeolokalizacji(ustawienia.katalog_odwiedzin / "geo").stan()
        return {"dostepna": self._geo is not None and self._geo.dostepna, "miesiac": stan.get("miesiac"), "blad": stan.get("blad")}


def wykonaj_na_bazie(ustawienia: Ustawienia, nazwa: str, parametry: dict[str, Any], teraz: float) -> dict[str, Any]:
    """Zapytanie do bazy odwiedzin tego serwera w osobnym połączeniu tylko do odczytu."""
    if not ustawienia.odwiedziny.wlaczone:
        return pusty_wynik_dla(ustawienia, nazwa, parametry, "Zbieranie odwiedzin jest wyłączone na tym serwerze.", teraz)
    try:
        polaczenie = polaczenie_odczytu(ustawienia.katalog_odwiedzin / NAZWA_BAZY)
    except FileNotFoundError:
        return pusty_wynik_dla(ustawienia, nazwa, parametry, "Baza odwiedzin dopiero powstaje.", teraz)
    try:
        if nazwa == "przeglad":
            return zapytania.przeglad(
                polaczenie, zapytania.normalizuj(parametry, teraz), teraz, ustawienia.odwiedziny.retencja_dni, ustawienia.odwiedziny.zmiany_zrodla,
            )
        if nazwa == "wizyty":
            return zapytania.wizyty(polaczenie, zapytania.normalizuj(parametry, teraz), ustawienia.serwer)
        if nazwa == "teraz":
            return zapytania.teraz_na_stronach(polaczenie, zapytania.normalizuj(parametry, teraz), teraz, ustawienia.serwer)
        if nazwa == "wizyta":
            numer = parametry.get("id")
            if isinstance(numer, bool) or not isinstance(numer, (int, str)) or not (str(numer).isascii() and str(numer).isdigit()):
                raise BladAkcji("dane-niepoprawne", "Niepoprawny identyfikator wizyty.")
            return zapytania.wizyta(polaczenie, int(numer), ustawienia.serwer)
        if nazwa == "witryny":
            return zapytania.witryny(polaczenie, ustawienia.serwer)
        if nazwa == "google":
            return zestawienie(polaczenie, parametry)
    finally:
        polaczenie.close()
    raise BladAkcji("nie-ma", "Nie ma takiego zestawienia.")


def pusty_wynik_dla(ustawienia: Ustawienia, nazwa: str, parametry: dict[str, Any], powod: str, teraz: float) -> dict[str, Any]:
    """Pusty wynik zestawienia w kształcie zwykłej odpowiedzi; okres liczony od `teraz` (zegar usługi), nie od zegara ściennego."""
    if nazwa == "google":
        return {"ok": True, "wlasciwosci": [], "blad": None, "od": parametry.get("od"), "do": parametry.get("do"), "razem": None, "szereg": [], "listy": {}, "powod": powod}
    if nazwa == "wizyta":
        raise BladAkcji("nie-ma", "Tej wizyty nie ma w bazie.")
    if nazwa == "witryny":
        return zapytania.puste_witryny(ustawienia.serwer, powod)
    normalne = zapytania.normalizuj(parametry, teraz)
    if nazwa == "teraz":
        return zapytania.puste_teraz(powod)
    return zapytania.pusty_przeglad(normalne["od"], normalne["do"], powod) if nazwa == "przeglad" else zapytania.puste_wizyty(powod)
