# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pamięć podręczna sprzedaży: zbiór z Stripe (już bez danych osobowych) i kursy NBP, w pamięci procesu oraz w pliku `data/sprzedaz/pamiec.json` (0600).

Plik pozwala pokazać ostatni odczyt po restarcie usługi albo przy chwilowym braku Stripe; każdy zapis niesie czas odczytu (`pobrano`), z którego strona liczy świeżość.
Zapis jest atomowy (plik tymczasowy + `os.replace`); błąd zapisu nie przerywa pracy (pamięć procesu działa dalej).
"""

import json
import os
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .log import dziennik

NAZWA_PLIKU = "pamiec.json"
WERSJA_FORMATU = 1
MAKS_ROZMIAR_B = 24 * 1024 * 1024


class SalesCache:
    """Jeden zapisany odczyt: `dane` (zbiór), `pobrano` (Unix), `tryb` (live/test), `kursy` (NBP) i `okno_od` (od kiedy sięga zbiór)."""

    def __init__(self, katalog: Path | None, zegar: Callable[[], float]) -> None:
        self._katalog = katalog
        self._zegar = zegar
        self._blokada = threading.Lock()
        self._wpis: dict[str, Any] | None = None
        self._wczytano = False

    def _sciezka(self) -> Path | None:
        return self._katalog / NAZWA_PLIKU if self._katalog is not None else None

    def odczytaj(self) -> dict[str, Any] | None:
        with self._blokada:
            if not self._wczytano:
                self._wczytano = True
                self._wpis = self._z_pliku()
            return self._wpis

    def _z_pliku(self) -> dict[str, Any] | None:
        sciezka = self._sciezka()
        if sciezka is None:
            return None
        try:
            if sciezka.stat().st_size > MAKS_ROZMIAR_B:
                return None
            wpis = json.loads(sciezka.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(wpis, dict) or wpis.get("wersja") != WERSJA_FORMATU or not isinstance(wpis.get("dane"), dict) or not isinstance(wpis.get("pobrano"), (int, float)):
            return None
        return wpis

    def zapisz(self, dane: dict[str, Any], tryb: str, kursy: dict[str, Any], okno_od: int) -> dict[str, Any]:
        wpis = {"wersja": WERSJA_FORMATU, "pobrano": self._zegar(), "tryb": tryb, "okno_od": okno_od, "kursy": kursy, "dane": dane}
        with self._blokada:
            self._wpis = wpis
            self._wczytano = True
            self._na_dysk(wpis)
        return wpis

    def zapisz_kursy(self, kursy: dict[str, Any]) -> None:
        """Dopisuje do ostatniego odczytu świeżo pobrane kursy (bez zmiany czasu odczytu danych)."""
        with self._blokada:
            if self._wpis is not None and self._wpis.get("kursy") != kursy:
                self._wpis = {**self._wpis, "kursy": kursy}
                self._na_dysk(self._wpis)

    def _na_dysk(self, wpis: dict[str, Any]) -> None:
        sciezka = self._sciezka()
        if sciezka is None:
            return
        try:
            sciezka.parent.mkdir(parents=True, exist_ok=True)
            os.chmod(sciezka.parent, 0o700)
            uchwyt, tymczasowy = tempfile.mkstemp(prefix=".memory-", suffix=".tmp", dir=sciezka.parent)
            try:
                with os.fdopen(uchwyt, "w", encoding="utf-8") as plik:
                    json.dump(wpis, plik, ensure_ascii=False, separators=(",", ":"))
                os.chmod(tymczasowy, 0o600)
                os.replace(tymczasowy, sciezka)
            except BaseException:
                try:
                    os.unlink(tymczasowy)
                except OSError:
                    pass
                raise
        except OSError as blad:
            dziennik.ostrzezenie(f"sales: nie udało się zapisać pamięci podręcznej ({blad.strerror}); dane zostają tylko w pamięci procesu")
