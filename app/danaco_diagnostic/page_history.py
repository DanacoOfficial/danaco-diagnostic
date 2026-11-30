# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Historia dostępności sprawdzanych stron i usług: godzinowe liczniki prób z ostatnich 30 dni, przerwy i ostatnie czasy odpowiedzi.

Plik JSON w katalogu danych usługi przetrwa restart i wydanie programu. Dla każdego klucza (droga sprawdzania i identyfikator
celu) zapisuje liczbę prób i prób udanych w każdej godzinie (z tego liczy się dostępność), listę przerw z czasem trwania,
krótki szereg ostatnich czasów odpowiedzi do wykresu oraz stan potwierdzania awarii, żeby restart nie zaczynał liczenia od zera.
"""

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .log import dziennik

GODZINA_S = 3600
DNI_HISTORII = 30
MAKS_PRZERW_NA_CEL = 50
DLUGOSC_SZEREGU = 90
OKNA_DOSTEPNOSCI = {"h24": 1, "d7": 7, "d30": DNI_HISTORII}
WERSJA_PLIKU = 1
INTERWAL_ZAPISU_S = 600


class Historia:
    def __init__(self, plik: Path, zegar: Callable[[], float] = time.time) -> None:
        self.plik = plik
        self._zegar = zegar
        self._cele: dict[str, dict[str, Any]] = {}
        self._zmieniona = False
        self._zmiana_stanu = False
        self._ostatni_zapis = zegar()

    def wczytaj(self) -> None:
        try:
            dane = json.loads(self.plik.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as blad:
            dziennik.blad_zrodla("strony-historia", blad)
            return
        cele = dane.get("cele") if isinstance(dane, dict) and dane.get("wersja") == WERSJA_PLIKU else None
        if isinstance(cele, dict):
            self._cele = {k: v for k, v in cele.items() if isinstance(k, str) and isinstance(v, dict)}

    def zapisz(self, wymus: bool = False) -> None:
        """Zapis atomowy, ale nie częściej niż co `INTERWAL_ZAPISU_S`; od razu po zmianie stanu celu (wtedy zmieniają się przerwy) albo z `wymus`.

        Plik ma kilka MB, więc zapis przy każdym cyklu to gigabajty dziennie. Restart między zapisami gubi tylko liczniki prób
        z ostatnich minut, a otwarcie i zamknięcie przerwy zawsze trafiają na dysk."""
        if not self._zmieniona:
            return
        teraz = self._zegar()
        if not (wymus or self._zmiana_stanu or teraz - self._ostatni_zapis >= INTERWAL_ZAPISU_S):
            return
        self.plik.parent.mkdir(parents=True, exist_ok=True)
        tymczasowy = self.plik.with_name(f".{self.plik.name}.{os.getpid()}.tmp")
        tymczasowy.write_text(json.dumps({"wersja": WERSJA_PLIKU, "cele": self._cele}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tymczasowy, self.plik)
        self._zmieniona = self._zmiana_stanu = False
        self._ostatni_zapis = teraz

    def wpis(self, klucz: str) -> dict[str, Any]:
        """Zapisy jednego celu (godziny, przerwy, szereg, stan potwierdzania); zmiany wprowadza wołający przez metody poniżej."""
        return self._cele.setdefault(klucz, {"godziny": [], "przerwy": [], "szereg": [], "stan": {}})

    def zapamietaj_stan(self, klucz: str, stan: dict[str, Any]) -> None:
        wpis = self.wpis(klucz)
        if wpis["stan"].get("stan") != stan.get("stan"):
            self._zmiana_stanu = True
        wpis["stan"] = stan
        self._zmieniona = True

    def dodaj_probe(self, klucz: str, udana: bool, czas_ms: int | None) -> None:
        wpis = self.wpis(klucz)
        teraz = self._zegar()
        godzina = int(teraz // GODZINA_S * GODZINA_S)
        godziny = wpis["godziny"]
        if not godziny or godziny[-1][0] != godzina:
            godziny.append([godzina, 0, 0, 0, 0])
        ostatnia = godziny[-1]
        ostatnia[1] += 1
        ostatnia[2] += 1 if udana else 0
        if udana and czas_ms is not None:
            ostatnia[3] += czas_ms
            ostatnia[4] += 1
        wpis["szereg"] = (wpis["szereg"] + [czas_ms if udana else None])[-DLUGOSC_SZEREGU:]
        granica = godzina - DNI_HISTORII * 24 * GODZINA_S
        wpis["godziny"] = [g for g in godziny if g[0] >= granica]
        self._zmieniona = True

    def otworz_przerwe(self, klucz: str, od: float, powod: str | None) -> None:
        przerwy = self.wpis(klucz)["przerwy"]
        if przerwy and przerwy[-1]["do"] is None:
            przerwy[-1]["powod"] = powod
        else:
            przerwy.append({"od": od, "do": None, "powod": powod})
            del przerwy[:-MAKS_PRZERW_NA_CEL]
        self._zmieniona = True

    def zamknij_przerwe(self, klucz: str, do: float) -> None:
        przerwy = self.wpis(klucz)["przerwy"]
        if przerwy and przerwy[-1]["do"] is None:
            przerwy[-1]["do"] = do
            self._zmieniona = True

    def dostepnosc(self, klucz: str) -> dict[str, float | None]:
        """Procent udanych prób z ostatniej doby, 7 dni i 30 dni (None, gdy w oknie nie było prób)."""
        godziny = self.wpis(klucz)["godziny"]
        teraz = self._zegar()
        wynik: dict[str, float | None] = {}
        for nazwa, dni in OKNA_DOSTEPNOSCI.items():
            granica = teraz - dni * 24 * GODZINA_S
            razem = sum(g[1] for g in godziny if g[0] + GODZINA_S > granica)
            udane = sum(g[2] for g in godziny if g[0] + GODZINA_S > granica)
            wynik[nazwa] = round(100.0 * udane / razem, 2) if razem else None
        return wynik

    def przerwy(self, klucz: str, ile: int) -> list[dict[str, Any]]:
        """Najnowsze przerwy z ostatnich 30 dni, od najnowszej; trwająca ma `do` równe None."""
        granica = self._zegar() - DNI_HISTORII * 24 * GODZINA_S
        biezace = [p for p in self.wpis(klucz)["przerwy"] if p["do"] is None or p["do"] >= granica]
        return list(reversed(biezace))[:ile]

    def szereg(self, klucz: str) -> list[int | None]:
        return list(self.wpis(klucz)["szereg"])

    def usun_nieznane(self, znane: set[str]) -> None:
        """Usuwa zapisy celów, które zniknęły z konfiguracji, ale dopiero gdy nie mają już żadnych godzin z ostatnich 30 dni."""
        granica = self._zegar() - DNI_HISTORII * 24 * GODZINA_S
        for klucz in [k for k in self._cele if k not in znane]:
            godziny = self._cele[klucz].get("godziny") or []
            if not godziny or godziny[-1][0] < granica:
                del self._cele[klucz]
                self._zmieniona = True
