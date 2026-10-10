"""Dziennik uruchomień Claude zapisany niezależnie od rejestru miejsc i od tego, co wpiszą agenci.

Każde uruchomienie (także kilkusekundowe) to wiersz `start` w pliku dziennego dziennika `uruchomienia/RRRR-MM-DD.jsonl`
(tryb 0600, katalog 0700), a jego koniec dopisuje wiersz `koniec`. Odczyt scala oba wiersze w jeden rekord. Dziennik
starszy niż `retencja_dni` usuwa `sprzatnij`; klucze znanych uruchomień z ostatniej doby wracają do pamięci po
ponownym uruchomieniu usługi, więc ten sam proces nie liczy się dwa razy.
"""

import contextlib
import json
import os
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .dziennik import dziennik

PODKATALOG = "uruchomienia"
MAKS_WIERSZY_NA_DOBE = 10000
# Odczyt dla raportu trzyma rekordy w pamięci usługi (limit pamięci jednostki 768 MB), więc obejmuje najnowsze uruchomienia, a nie całą retencję.
MAKS_REKORDOW_ODCZYTU = 10000
MAKS_ROZMIAR_WIERSZA_B = 16 * 1024
ILE_DOB_KLUCZY = 2


def _doba(unix: float) -> str:
    return datetime.fromtimestamp(unix, timezone.utc).strftime("%Y-%m-%d")


class RejestrUruchomien:
    def __init__(self, katalog: Callable[[], Path], retencja_dni: Callable[[], int], zegar: Callable[[], float] = time.time) -> None:
        self._katalog = katalog
        self._retencja_dni = retencja_dni
        self._zegar = zegar
        self._blokada = threading.Lock()
        self._znane: set[str] = set()
        self._wczytane = False
        self._wiersze_doby: dict[str, int] = {}
        self._pamiec: dict[str, tuple[tuple[int, int], tuple[list[dict[str, Any]], list[dict[str, Any]]]]] = {}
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
            for wiersz in self._wiersze_pliku(self._plik(_doba(teraz - i * 86400))):
                if wiersz.get("t") == "start" and isinstance(wiersz.get("klucz"), str):
                    self._znane.add(wiersz["klucz"])

    @staticmethod
    def _wiersze_pliku(plik: Path) -> list[dict[str, Any]]:
        try:
            tekst = plik.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        wiersze = []
        for linia in tekst.splitlines():
            try:
                wiersz = json.loads(linia)
            except ValueError:
                continue
            if isinstance(wiersz, dict):
                wiersze.append(wiersz)
        return wiersze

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
        """Wiersze `start` (bez pola `t`) i `koniec` jednego pliku; wynik zapamiętany do zmiany pliku."""
        try:
            info = plik.stat()
        except OSError:
            return [], []
        podpis = (info.st_mtime_ns, info.st_size)
        zapamietane = self._pamiec.get(str(plik))
        if zapamietane is not None and zapamietane[0] == podpis:
            return zapamietane[1]
        starty: dict[str, dict[str, Any]] = {}
        konce: list[dict[str, Any]] = []
        for wiersz in self._wiersze_pliku(plik):
            klucz = wiersz.get("klucz")
            if not isinstance(klucz, str):
                continue
            if wiersz.get("t") == "start":
                starty.setdefault(klucz, {k: v for k, v in wiersz.items() if k != "t"})
            elif wiersz.get("t") == "koniec":
                konce.append(wiersz)
        wynik = (list(starty.values()), konce)
        self._pamiec[str(plik)] = (podpis, wynik)
        return wynik

    def rekordy(self, od_unix: float | None = None, maks: int = MAKS_REKORDOW_ODCZYTU) -> list[dict[str, Any]]:
        """Uruchomienia wykryte od podanej chwili (domyślnie z całej retencji), od najstarszego; koniec procesu z innej doby też jest scalony.
        Przy więcej niż `maks` uruchomieniach zostają najnowsze, a `odczyt_ograniczony` mówi, że starsze pominięto."""
        teraz = self._zegar()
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
