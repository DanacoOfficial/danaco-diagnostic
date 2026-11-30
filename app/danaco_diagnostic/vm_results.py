# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pobranie wyników z maszyny wirtualnej uruchomionej z tej strony.

Broker stref oddaje wyniki jako archiwum tar.gz, a zbieranie ich z maszyny trwa, więc strona robi to w dwóch krokach: najpierw usługa
zapisuje archiwum na chwilę w katalogu danych i wydaje jednorazowy link, potem przeglądarka pobiera plik tym linkiem (jak w eksploratorze).
Archiwum znika po pobraniu albo po upływie ważności linku.
"""

import contextlib
import secrets
import tempfile
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import vms as maszyny
from .context import BladZrodla, Kontekst
from .settings import Ustawienia
from .authentication import BladAkcji

KATALOG_WYNIKOW = "wyniki-maszyn"
WAZNOSC_LINKU_S = 120
MAKS_LINKOW = 4
WIEK_OSIEROCONEGO_PLIKU_S = 600


@dataclass
class Wynik:
    plik: Path
    nazwa: str
    rozmiar: int
    zrodlo: str
    wygasa: float


class WynikiMaszyn:
    def __init__(self, ustawienia: Callable[[], Ustawienia], zegar: Callable[[], float] = time.monotonic, zegar_unix: Callable[[], float] = time.time) -> None:
        self._ustawienia = ustawienia
        self._zegar = zegar
        self._zegar_unix = zegar_unix
        self._blokada = threading.Lock()
        self._pobieranie = threading.Lock()
        self._wyniki: OrderedDict[str, Wynik] = OrderedDict()

    def _katalog(self) -> Path:
        return self._ustawienia().katalog_danych / KATALOG_WYNIKOW

    def sprzatnij(self) -> None:
        """Sprzątanie co próbkę stanu, żeby niepobrane archiwum (do kilku GB) nie czekało na następne pobranie. Gdy pobieranie
        trwa, zostają pliki bez linku: jednym z nich jest właśnie zapisywane archiwum."""
        if not self._pobieranie.acquire(blocking=False):
            self._usun_wygasle()
            return
        try:
            self._sprzatnij()
        finally:
            self._pobieranie.release()

    def _usun_wygasle(self) -> set[Path]:
        teraz = self._zegar()
        with self._blokada:
            wygasle = [t for t, w in self._wyniki.items() if w.wygasa <= teraz]
            usuwane = [self._wyniki.pop(t) for t in wygasle]
            znane = {w.plik for w in self._wyniki.values()}
        for wynik in usuwane:
            wynik.plik.unlink(missing_ok=True)
        return znane

    def _sprzatnij(self) -> None:
        """Usuwa wygasłe linki z plikami oraz pliki po przerwanym pobieraniu (starsze niż `WIEK_OSIEROCONEGO_PLIKU_S`)."""
        znane = self._usun_wygasle()
        katalog = self._katalog()
        if not katalog.is_dir():
            return
        granica = self._zegar_unix() - WIEK_OSIEROCONEGO_PLIKU_S
        for plik in katalog.glob("wyniki-*.tar.gz"):
            with contextlib.suppress(OSError):
                if plik not in znane and plik.stat().st_mtime < granica:
                    plik.unlink()

    def _sprawdz_maszyne(self, k: Kontekst, strefa: str, gniazdo: int) -> None:
        if self._ustawienia().srodowiska_kod is None:
            raise BladAkcji("cel-niedozwolony", maszyny.BRAK_STREF)
        opis = maszyny.odczytaj_strefy(k).get(strefa)
        if opis is None:
            raise BladAkcji("cel-niedozwolony", f"Nie ma strefy maszyn o nazwie {strefa}.")
        wpisy = maszyny.opisz_strefe(self._ustawienia(), k.teraz_unix(), opis)["maszyny"]
        if not 1 <= gniazdo <= len(wpisy):
            raise BladAkcji("cel-niedozwolony", f"Strefa {strefa} nie ma gniazda numer {gniazdo}.")
        wpis = wpisy[gniazdo - 1]
        if wpis["mozna_pobrac_wyniki"]:
            return
        if wpis["sesja"] is None:
            raise BladAkcji("cel-zmienil-sie", "Ta maszyna nie ma już sesji, więc nie ma z czego pobrać wyników. Odśwież stronę.")
        if not wpis["uruchomiona_stad"]:
            raise BladAkcji(
                "cel-niedozwolony",
                f"Ta maszyna należy do sesji {wpis['sesja']} konta {wpis['wlasciciel']}. Wyniki pobierze jej właściciel poleceniem: danaco-srodowisko {strefa} pobierz <ścieżki> --do <katalog>.",
            )
        raise BladAkcji("cel-niedozwolony", "Maszyna jeszcze się uruchamia albo przestała działać, więc nie da się z niej pobrać wyników.")

    def przygotuj(self, strefa: str, gniazdo: int, surowe_sciezki: Any, zrodlo: str) -> dict[str, Any]:
        """Zbiera wyniki z maszyny do archiwum i wydaje jednorazowy link do jego pobrania."""
        if not self._pobieranie.acquire(blocking=False):
            raise BladAkcji("cel-niedozwolony", "Pobieranie wyników już trwa. Poczekaj, aż się skończy.")
        try:
            self._sprzatnij()
            with self._blokada:
                if len(self._wyniki) >= MAKS_LINKOW:
                    raise BladAkcji("cel-niedozwolony", "Czeka za dużo niepobranych archiwów. Pobierz poprzednie albo poczekaj, aż wygasną.")
            try:
                sciezki = maszyny.sciezki_wynikow(surowe_sciezki)
            except BladZrodla as blad:
                raise BladAkcji("zle-zadanie", str(blad)) from blad
            k = Kontekst(self._ustawienia())
            try:
                self._sprawdz_maszyne(k, strefa, gniazdo)
                katalog = self._katalog()
                katalog.mkdir(parents=True, exist_ok=True, mode=0o700)
                with tempfile.NamedTemporaryFile(dir=katalog, prefix="wyniki-", suffix=".tar.gz", delete=False) as plik:
                    sciezka_pliku = Path(plik.name)
                    pobrano = False
                    try:
                        opis = maszyny.pobierz_wyniki(k, strefa, sciezki, plik)
                        pobrano = True
                    finally:
                        if not pobrano:
                            sciezka_pliku.unlink(missing_ok=True)
            except BladZrodla as blad:
                raise BladAkcji("blad-wykonania", str(blad)) from blad
            except OSError as blad:
                raise BladAkcji("blad-wykonania", "Nie udało się zapisać pobranych wyników na serwerze.") from blad
            return self._wydaj(sciezka_pliku, f"{strefa}-gniazdo-{gniazdo}-wyniki.tar.gz", opis, zrodlo)
        finally:
            self._pobieranie.release()

    def _wydaj(self, sciezka: Path, nazwa: str, opis: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        token = secrets.token_urlsafe(24)
        rozmiar = sciezka.stat().st_size
        with self._blokada:
            self._wyniki[token] = Wynik(sciezka, nazwa, rozmiar, zrodlo, self._zegar() + WAZNOSC_LINKU_S)
        return {
            "token": token, "nazwa": nazwa, "rozmiar": rozmiar, "wazny_s": WAZNOSC_LINKU_S,
            "plikow": opis.get("plikow"), "bajtow": opis.get("bajtow"), "pominiete": list(opis.get("pominiete") or [])[:20],
        }

    def odbierz(self, token: str, zrodlo: str) -> Wynik:
        """Wynik do pobrania; link jest jednorazowy i działa tylko z adresu, z którego wydano go stronie."""
        with self._blokada:
            wynik = self._wyniki.pop(token, None)
        if wynik is None or wynik.wygasa <= self._zegar() or wynik.zrodlo != zrodlo:
            if wynik is not None:
                wynik.plik.unlink(missing_ok=True)
            raise BladAkcji("token-niewazny", "Link do pobrania wygasł. Pobierz wyniki jeszcze raz.")
        return wynik
