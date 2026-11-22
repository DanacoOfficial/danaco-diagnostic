# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wpisy do dziennika systemowego (identyfikator danaco-diagnostic) i dziennik akcji w pliku logs/."""

import json
import os
import syslog
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import NAZWA_USLUGI

POZIOMY = {
    "info": syslog.LOG_INFO,
    "uwaga": syslog.LOG_NOTICE,
    "ostrzezenie": syslog.LOG_WARNING,
    "blad": syslog.LOG_ERR,
}
PRZERWA_POWTORZONEGO_BLEDU_S = 600
MAKS_WIEK_PLIKU_AKCJI_DNI = 400


def _wartosc_wpisu(wartosc: Any) -> str:
    if isinstance(wartosc, (dict, list)):
        return json.dumps(wartosc, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    tekst = str(wartosc)
    return tekst if tekst and not any(znak.isspace() or znak == '"' for znak in tekst) else json.dumps(tekst, ensure_ascii=False)


class Dziennik:
    def __init__(self, identyfikator: str = NAZWA_USLUGI, wyslij: Callable[[int, str], None] | None = None) -> None:
        self.identyfikator = identyfikator
        self._wyslij = wyslij
        self._katalog_akcji: Path | None = None
        self._blokada = threading.Lock()
        self._ostatnie_bledy: dict[str, float] = {}

    def otworz(self) -> Callable[[int, str], None]:
        if self._wyslij is None:
            syslog.openlog(self.identyfikator, syslog.LOG_PID, syslog.LOG_DAEMON)
            self._wyslij = syslog.syslog
        return self._wyslij

    def ustaw_odbiorce(self, wyslij: Callable[[int, str], None] | None) -> None:
        """Przekierowuje wpisy do podanej funkcji (testy); None przywraca dziennik systemowy przy następnym zapisie."""
        self._wyslij = wyslij

    def ustaw_katalog_akcji(self, katalog: Path | None) -> None:
        self._katalog_akcji = katalog

    def zapisz(self, poziom: str, tekst: str) -> None:
        self.otworz()(POZIOMY[poziom], tekst)

    def info(self, tekst: str) -> None:
        self.zapisz("info", tekst)

    def ostrzezenie(self, tekst: str) -> None:
        self.zapisz("ostrzezenie", tekst)

    def blad(self, tekst: str) -> None:
        self.zapisz("blad", tekst)

    def blad_zrodla(self, zrodlo: str, wyjatek: BaseException) -> None:
        """Błąd zbieracza z typem wyjątku; ten sam błąd z tego samego źródła najwyżej raz na 10 minut."""
        klucz = f"{zrodlo}:{type(wyjatek).__name__}"
        teraz = time.monotonic()
        with self._blokada:
            if teraz - self._ostatnie_bledy.get(klucz, -PRZERWA_POWTORZONEGO_BLEDU_S) < PRZERWA_POWTORZONEGO_BLEDU_S:
                return
            self._ostatnie_bledy[klucz] = teraz
        self.blad(f"zrodlo={zrodlo} blad={type(wyjatek).__name__} opis={_wartosc_wpisu(str(wyjatek)[:300])}")

    def akcja(self, poziom: str, **pola: Any) -> None:
        """Wpis o akcji naprawczej: wiersz w dzienniku systemowym i wiersz JSON w pliku miesięcznym."""
        self.zapisz(poziom, " ".join(f"{nazwa}={_wartosc_wpisu(wartosc)}" for nazwa, wartosc in pola.items() if wartosc is not None))
        self._dopisz_do_pliku(pola)

    def _dopisz_do_pliku(self, pola: dict[str, Any]) -> None:
        katalog = self._katalog_akcji
        if katalog is None:
            return
        teraz = datetime.now(timezone.utc)
        wpis = {"czas": teraz.strftime("%Y-%m-%dT%H:%M:%SZ"), **pola}
        linia = json.dumps(wpis, ensure_ascii=False, separators=(",", ":")) + "\n"
        sciezka = katalog / f"akcje-{teraz:%Y-%m}.jsonl"
        try:
            with self._blokada:
                katalog.mkdir(parents=True, exist_ok=True)
                deskryptor = os.open(sciezka, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
                with os.fdopen(deskryptor, "a", encoding="utf-8") as plik:
                    plik.write(linia)
        except OSError as blad:
            self.blad(f"zrodlo=dziennik-akcji blad={type(blad).__name__} opis={_wartosc_wpisu(blad.strerror or '')}")

    def usun_stare_pliki_akcji(self) -> None:
        katalog = self._katalog_akcji
        if katalog is None or not katalog.is_dir():
            return
        granica = time.time() - MAKS_WIEK_PLIKU_AKCJI_DNI * 86400
        for plik in katalog.glob("akcje-*.jsonl"):
            try:
                if plik.stat().st_mtime < granica:
                    plik.unlink()
            except OSError as blad:
                self.blad_zrodla("dziennik-akcji-sprzatanie", blad)

    def ostatnie_akcje(self, limit: int = 50) -> list[dict[str, Any]]:
        """Najnowsze wpisy z plików miesięcznych (od najnowszego); uszkodzone wiersze są pomijane."""
        katalog = self._katalog_akcji
        if katalog is None or not katalog.is_dir():
            return []
        wynik: list[dict[str, Any]] = []
        for plik in sorted(katalog.glob("akcje-*.jsonl"), reverse=True):
            try:
                wiersze = plik.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for wiersz in reversed(wiersze):
                try:
                    wpis = json.loads(wiersz)
                except json.JSONDecodeError:
                    continue
                if isinstance(wpis, dict):
                    wynik.append(wpis)
                if len(wynik) >= limit:
                    return wynik
        return wynik


dziennik = Dziennik()
