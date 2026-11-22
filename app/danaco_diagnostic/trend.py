# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trend z ostatniej godziny: 60 punktów co minutę, zapisywane do pliku, żeby przetrwać restart usługi."""

import json
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

from .log import dziennik
from .context import iso, unix_z_iso, zaokraglij
from .files import zapisz_atomowo

KROK_S = 60
LICZBA_PUNKTOW = 60
NAZWA_PLIKU = "trend.json"


class Trend:
    def __init__(self, katalog_stanu: Path | None = None) -> None:
        self._punkty: deque[dict[str, Any]] = deque(maxlen=LICZBA_PUNKTOW)
        self._blokada = threading.Lock()
        self._ostatni_monotoniczny: float | None = None
        self._plik = katalog_stanu / NAZWA_PLIKU if katalog_stanu else None
        self._wczytaj()

    def _wczytaj(self) -> None:
        if self._plik is None:
            return
        try:
            dane = json.loads(self._plik.read_text(encoding="utf-8"))
            punkty = [p for p in dane["punkty"] if isinstance(p, dict) and isinstance(p.get("t"), str)]
        except (OSError, ValueError, KeyError, TypeError):
            return
        granica = time.time() - KROK_S * LICZBA_PUNKTOW
        for punkt in punkty[-LICZBA_PUNKTOW:]:
            czas = unix_z_iso(punkt["t"])
            if czas is not None and czas >= granica:
                self._punkty.append(punkt)

    def dodaj_jesli_czas(self, stan: dict[str, Any]) -> bool:
        """Dopisuje punkt ze stanu serwera, gdy od poprzedniego minęło `KROK_S`; zwraca, czy dopisano."""
        teraz = time.monotonic()
        if self._ostatni_monotoniczny is not None and teraz - self._ostatni_monotoniczny < KROK_S - 1:
            return False
        procesor, pamiec = stan.get("procesor"), stan.get("pamiec")
        if not isinstance(procesor, dict) or not isinstance(pamiec, dict) or "psi" not in procesor or "razem_b" not in pamiec:
            return False
        psi = procesor["psi"]
        razem = pamiec["razem_b"] or 0
        punkt = {
            "t": iso(time.time()),
            "cpu_proc": procesor.get("uzycie_proc"),
            "pamiec_uzyta_proc": zaokraglij(100.0 * pamiec["uzyte_b"] / razem) if razem else None,
            "swap_uzyte_b": pamiec.get("swap_uzyte_b"),
            "obciazenie": procesor["obciazenie"][0] if procesor.get("obciazenie") else None,
            "psi_cpu": psi.get("cpu_some10"),
            "psi_pamiec": psi.get("pamiec_full10"),
            "psi_io": psi.get("io_full10"),
        }
        with self._blokada:
            self._punkty.append(punkt)
            self._ostatni_monotoniczny = teraz
        self._zapisz()
        return True

    def do_slownika(self) -> dict[str, Any]:
        with self._blokada:
            return {"krok_s": KROK_S, "punkty": list(self._punkty)}

    def _zapisz(self) -> None:
        if self._plik is None:
            return
        try:
            zapisz_atomowo(self._plik, json.dumps(self.do_slownika(), ensure_ascii=False, separators=(",", ":")))
        except OSError as blad:
            dziennik.blad_zrodla("trend", blad)
