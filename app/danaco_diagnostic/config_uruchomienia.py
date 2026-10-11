"""Dziennik uruchomień Claude zapisany niezależnie od rejestru miejsc i od tego, co wpiszą agenci.

Każde uruchomienie (także kilkusekundowe) to wiersz `start` w pliku dziennego dziennika `uruchomienia/RRRR-MM-DD.jsonl`
(tryb 0600, katalog 0700), a jego koniec dopisuje wiersz `koniec`. Odczyt scala oba wiersze w jeden rekord. Dziennik
starszy niż `retencja_dni` usuwa `sprzatnij`; klucze znanych uruchomień z ostatniej doby wracają do pamięci po
ponownym uruchomieniu usługi, więc ten sam proces nie liczy się dwa razy.
"""

import contextlib
import json
import os
import re
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from .config_rozpoznanie import NARZEDZIA_WBUDOWANE
from .dziennik import dziennik

PODKATALOG = "uruchomienia"
# Początek wiersza `start` zapisanego przez `_dopisz` (`t` pierwsze, zaraz po nim `klucz`).
POLA_WSPOLNE = ("zmienne", "flagi", "binarka", "miejsce")
WZOR_STARTU = re.compile(rb'^\{"t":"start","klucz":"([^"\\]+)"')
MAKS_WIERSZY_NA_DOBE = 10000
# Odczyt dla raportu trzyma rekordy w pamięci usługi (limit pamięci jednostki 768 MB), więc obejmuje najnowsze uruchomienia, a nie całą retencję.
MAKS_REKORDOW_ODCZYTU = 10000
MAKS_ROZMIAR_WIERSZA_B = 16 * 1024
ILE_DOB_KLUCZY = 2


def _doba(unix: float) -> str:
    return datetime.fromtimestamp(unix, timezone.utc).strftime("%Y-%m-%d")


@dataclass
class StanPliku:
    """Odczytana część pliku doby: rekordy `start` (bez `t`), wiersze `koniec` i pozycja, od której czytać dalej (plik tylko rośnie)."""

    numer_pliku: int = 0
    pozycja: int = 0
    starty: dict[str, dict[str, Any]] = field(default_factory=dict)
    konce: list[dict[str, Any]] = field(default_factory=list)
    pominiete: set[str] = field(default_factory=set)
    # Zagnieżdżone obiekty rekordu (środowisko, flagi, binarka, miejsce) powtarzają się w tysiącach uruchomień jednej sesji: trzymany jest jeden egzemplarz.
    wspolne: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)

    def zdeduplikuj(self, rekord: dict[str, Any]) -> dict[str, Any]:
        for pole in POLA_WSPOLNE:
            wartosc = rekord.get(pole)
            if isinstance(wartosc, dict):
                rekord[pole] = self.wspolne.setdefault((pole, json.dumps(wartosc, sort_keys=True, ensure_ascii=False)), wartosc)
        return rekord


def _narzedzie_w_starym_wpisie(wiersz: dict[str, Any]) -> bool:
    """Wpisy sprzed rozpoznawania narzędzi wbudowanych (`rg`, `ugrep`, `bfs` jako rzekome uruchomienia Claude) są pomijane przy odczycie."""
    polecenie = wiersz.get("polecenie")
    return isinstance(polecenie, str) and PurePosixPath(polecenie.split(" ", 1)[0]).name in NARZEDZIA_WBUDOWANE


class RejestrUruchomien:
    def __init__(self, katalog: Callable[[], Path], retencja_dni: Callable[[], int], zegar: Callable[[], float] = time.time) -> None:
        self._katalog = katalog
        self._retencja_dni = retencja_dni
        self._zegar = zegar
        self._blokada = threading.Lock()
        self._znane: set[str] = set()
        self._wczytane = False
        self._wiersze_doby: dict[str, int] = {}
        self._pamiec: dict[str, StanPliku] = {}
        self.odrzucone_przez_limit = 0
        self.odczyt_ograniczony = False

    def _podkatalog(self) -> Path:
        return self._katalog() / PODKATALOG

    def _plik(self, doba: str) -> Path:
        return self._podkatalog() / f"{doba}.jsonl"

    def _przygotuj_katalog(self) -> None:
        katalog = self._podkatalog()
        katalog.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(katalog.parent, 0o700)
        os.chmod(katalog, 0o700)

    def _wczytaj_klucze(self) -> None:
        """Klucze uruchomień z ostatnich dób; wołać pod blokadą."""
        if self._wczytane:
            return
        self._wczytane = True
        teraz = self._zegar()
        for i in range(ILE_DOB_KLUCZY):
            # Tylko klucz z początku wiersza `start`, bez parsowania całego JSON (wiersz ma ok. 2 KB, plik doby do kilkudziesięciu MB).
            for linia, _ in self._linie_pliku(self._plik(_doba(teraz - i * 86400)), 0):
                dopasowanie = WZOR_STARTU.match(linia)
                if dopasowanie:
                    self._znane.add(dopasowanie.group(1).decode("utf-8", errors="replace"))

    @staticmethod
    def _linie_pliku(plik: Path, od: int) -> Iterator[tuple[bytes, int]]:
        """Pełne wiersze (z końcem wiersza) od pozycji `od` po jednym, każdy z pozycją za nim; niepełny wiersz na końcu (zapis w toku) zostaje na później.
        Plik nie jest czytany w całości do pamięci."""
        try:
            with open(plik, "rb") as strumien:
                strumien.seek(od)
                pozycja = od
                for linia in strumien:
                    if not linia.endswith(b"\n"):
                        return
                    pozycja += len(linia)
                    yield linia, pozycja
        except OSError:
            return

    @staticmethod
    def _wiersz(linia: bytes) -> dict[str, Any] | None:
        try:
            wiersz = json.loads(linia)
        except ValueError:
            return None
        return wiersz if isinstance(wiersz, dict) else None

    def _dopisz(self, doba: str, wiersz: dict[str, Any]) -> bool:
        tresc = (json.dumps(wiersz, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        if len(tresc) > MAKS_ROZMIAR_WIERSZA_B:
            return False
        if self._wiersze_doby.get(doba, 0) >= MAKS_WIERSZY_NA_DOBE:
            self.odrzucone_przez_limit += 1
            return False
        self._przygotuj_katalog()
        deskryptor = os.open(self._plik(doba), os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        try:
            os.write(deskryptor, tresc)
        finally:
            os.close(deskryptor)
        self._wiersze_doby[doba] = self._wiersze_doby.get(doba, 0) + 1
        return True

    def znany(self, klucz: str) -> bool:
        with self._blokada:
            self._wczytaj_klucze()
            return klucz in self._znane

    def dodaj(self, rekord: dict[str, Any], zrodlo: str) -> bool:
        """Zapisuje uruchomienie; `False`, gdy klucz jest już znany (zdarzenie i próbka tego samego procesu) albo zapis się nie udał."""
        with self._blokada:
            self._wczytaj_klucze()
            if rekord["klucz"] in self._znane:
                return False
            teraz = self._zegar()
            try:
                zapisano = self._dopisz(_doba(teraz), {"t": "start", **rekord, "zrodlo": zrodlo, "wykryto": teraz})
            except OSError as blad:
                dziennik.blad_zrodla("config-uruchomienia", blad)
                return False
            if zapisano:
                self._znane.add(rekord["klucz"])
            return zapisano

    def zakoncz(self, klucz: str, kod: int | None, sygnal: int | None) -> None:
        with self._blokada:
            teraz = self._zegar()
            try:
                self._dopisz(_doba(teraz), {"t": "koniec", "klucz": klucz, "koniec": teraz, "kod": kod, "sygnal": sygnal})
            except OSError as blad:
                dziennik.blad_zrodla("config-uruchomienia", blad)

    def _zawartosc_pliku(self, plik: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Wiersze `start` (bez pola `t`) i `koniec` jednego pliku. Plik doby tylko rośnie (zapis dopisuje), więc zapamiętany stan jest
        uzupełniany od ostatnio przeczytanej pozycji, a nie czytany od nowa: dotąd każdy odczyt raportu (co minutę) parsował wszystkie
        dzienniki w całości, czyli kilkadziesiąt MB JSON i setki MB obiektów w usłudze z limitem pamięci 768 MB."""
        try:
            info = plik.stat()
        except OSError:
            return [], []
        stan = self._pamiec.get(str(plik))
        if stan is None or info.st_ino != stan.numer_pliku or info.st_size < stan.pozycja:
            stan = StanPliku(numer_pliku=info.st_ino)
            self._pamiec[str(plik)] = stan
        if info.st_size > stan.pozycja:
            for linia, pozycja in self._linie_pliku(plik, stan.pozycja):
                stan.pozycja = pozycja
                wiersz = self._wiersz(linia)
                klucz = wiersz.get("klucz") if wiersz else None
                if wiersz is None or not isinstance(klucz, str):
                    continue
                if wiersz.get("t") == "start":
                    if _narzedzie_w_starym_wpisie(wiersz):
                        stan.pominiete.add(klucz)
                    else:
                        if klucz not in stan.starty:
                            stan.starty[klucz] = stan.zdeduplikuj({k: v for k, v in wiersz.items() if k != "t"})
                elif wiersz.get("t") == "koniec" and klucz not in stan.pominiete:
                    stan.konce.append(wiersz)
        return list(stan.starty.values()), stan.konce

    def rekordy(self, od_unix: float | None = None, maks: int = MAKS_REKORDOW_ODCZYTU, teraz: float | None = None) -> list[dict[str, Any]]:
        """Uruchomienia wykryte od podanej chwili (domyślnie z całej retencji), od najstarszego; koniec procesu z innej doby też jest scalony.
        Przy więcej niż `maks` uruchomieniach zostają najnowsze, a `odczyt_ograniczony` mówi, że starsze pominięto."""
        teraz = teraz if teraz is not None else self._zegar()
        od = od_unix if od_unix is not None else teraz - self._retencja_dni() * 86400
        pliki = sorted(self._podkatalog().glob("*.jsonl")) if self._podkatalog().is_dir() else []
        wynik: dict[str, dict[str, Any]] = {}
        konce: list[dict[str, Any]] = []
        self.odczyt_ograniczony = False
        with self._blokada:
            for plik in reversed(pliki):
                if plik.stem < _doba(od - 86400):
                    continue
                if len(wynik) >= maks:
                    self.odczyt_ograniczony = True
                    break
                starty, konce_pliku = self._zawartosc_pliku(plik)
                nowe = [r for r in starty if (r.get("wykryto") or 0) >= od and r["klucz"] not in wynik]
                miejsce = maks - len(wynik)
                if len(nowe) > miejsce:
                    self.odczyt_ograniczony = True
                    nowe = nowe[-miejsce:]
                for rekord in nowe:
                    wynik[rekord["klucz"]] = dict(rekord)
                konce += konce_pliku
            aktywne = {str(p) for p in pliki}
            self._pamiec = {k: v for k, v in self._pamiec.items() if k in aktywne}
        for koniec in konce:
            rekord = wynik.get(koniec["klucz"])
            if rekord is not None:
                rekord.update(koniec=koniec.get("koniec"), kod=koniec.get("kod"), sygnal=koniec.get("sygnal"))
        return sorted(wynik.values(), key=lambda r: r.get("wykryto") or 0)

    def sprzatnij(self) -> int:
        """Usuwa dzienniki starsze niż retencja; zwraca liczbę usuniętych plików."""
        katalog = self._podkatalog()
        if not katalog.is_dir():
            return 0
        granica = _doba(self._zegar() - self._retencja_dni() * 86400)
        usuniete = 0
        for plik in katalog.glob("*.jsonl"):
            if plik.stem < granica:
                with contextlib.suppress(OSError):
                    plik.unlink()
                    usuniete += 1
        return usuniete
