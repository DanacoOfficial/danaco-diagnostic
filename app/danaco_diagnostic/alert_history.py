# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Historia minionych alarmów serwera: od kiedy do kiedy trwał każdy alarm.

Plik JSON w katalogu danych serwera (zapis atomowy po każdej zmianie, prawa 0600) przeżywa restart usługi i wydanie programu.
Zapisuje alarmy trwające (żeby po restarcie nie zgubić początku) oraz minione z ostatnich 30 dni, najwyżej 500 (po przekroczeniu odpadają najpierw najstarsze o najniższym poziomie). Alarm uznaje się
za miniony dopiero, gdy nie ma go nieprzerwanie przez `KARENCJA_ZAKONCZENIA_S`: chwilowy brak odczytu jednej sekcji stanu nie
zamyka alarmu, a czas końca to chwila, od której go nie było. Identyfikator alarmu zawiera poziom, więc zmiana poziomu kończy
jeden alarm i zaczyna drugi. Stronę zasila odczyt `alarmy-historia`, który każdy serwer wykonuje na własnym pliku.
"""

import json
import os
import secrets
from pathlib import Path
from typing import Any

from .log import dziennik
from .context import Kontekst, iso, unix_z_iso
from .authentication import BladAkcji

NAZWA_PLIKU = "alert-history.json"
KLUCZ_PAMIECI = "historia-alarmow"
WERSJA_PLIKU = 1
KARENCJA_ZAKONCZENIA_S = 120
MAKS_MINIONYCH = 500
MAKS_WIEK_MINIONYCH_S = 30 * 86400
POLA_WPISU = ("id", "poziom", "obszar", "tekst", "od")
# Przy przekroczeniu limitu odpadają najpierw najstarsze alarmy najniższego poziomu, żeby częste informacje (np. zapomniane procesy,
# każdy nowy PID to nowy alarm) nie wypychały z historii alarmów krytycznych.
WAGA_POZIOMU = {"informacja": 1, "ostrzezenie": 2, "krytyczny": 3}


def _wpis_poprawny(wpis: Any) -> bool:
    return isinstance(wpis, dict) and all(isinstance(wpis.get(p), str) for p in POLA_WPISU) and unix_z_iso(wpis["od"]) is not None


class HistoriaAlarmow:
    def __init__(self, plik: Path) -> None:
        self.plik = plik
        self.aktywne: dict[str, dict[str, Any]] = {}
        self.minione: list[dict[str, Any]] = []
        self._wczytaj()

    def _wczytaj(self) -> None:
        try:
            dane = json.loads(self.plik.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as blad:
            dziennik.blad_zrodla("historia-alarmow", blad)
            return
        if not isinstance(dane, dict) or dane.get("wersja") != WERSJA_PLIKU:
            return
        aktywne, minione = dane.get("aktywne"), dane.get("minione")
        if isinstance(aktywne, dict):
            self.aktywne = {k: w for k, w in aktywne.items() if isinstance(k, str) and _wpis_poprawny(w) and w["id"] == k}
        if isinstance(minione, list):
            self.minione = [w for w in minione if _wpis_poprawny(w) and unix_z_iso(w.get("do")) is not None]

    def aktualizuj(self, alarmy: list[dict[str, Any]], teraz_unix: float) -> bool:
        """Dopisuje nowe alarmy, zamyka te, których nie ma od `KARENCJA_ZAKONCZENIA_S`, i przycina minione; zwraca, czy trzeba zapisać plik."""
        zmiana = False
        obecne = {a["id"]: a for a in alarmy}
        for klucz, alarm in obecne.items():
            wpis = self.aktywne.get(klucz)
            if wpis is None:
                self.aktywne[klucz] = {"id": klucz, "poziom": alarm["poziom"], "obszar": alarm["obszar"], "tekst": alarm["tekst"], "od": alarm.get("od") or iso(teraz_unix)}
                zmiana = True
                continue
            wpis["tekst"] = alarm["tekst"]
            if wpis.pop("znikl", None) is not None:
                zmiana = True
        for klucz in [k for k in self.aktywne if k not in obecne]:
            wpis = self.aktywne[klucz]
            if "znikl" not in wpis:
                wpis["znikl"] = iso(teraz_unix)
                zmiana = True
            if teraz_unix - (unix_z_iso(wpis["znikl"]) or teraz_unix) >= KARENCJA_ZAKONCZENIA_S:
                del self.aktywne[klucz]
                self.minione.append({**{p: wpis[p] for p in POLA_WPISU}, "do": wpis["znikl"]})
                zmiana = True
        granica = teraz_unix - MAKS_WIEK_MINIONYCH_S
        wazne = sorted((w for w in self.minione if (unix_z_iso(w["do"]) or 0.0) >= granica), key=lambda w: (WAGA_POZIOMU.get(w["poziom"], 0), w["do"]))
        przyciete = sorted(wazne[-MAKS_MINIONYCH:], key=lambda w: w["do"])
        if len(przyciete) != len(self.minione):
            self.minione, zmiana = przyciete, True
        return zmiana

    def zapisz(self) -> None:
        self.plik.parent.mkdir(parents=True, exist_ok=True)
        tymczasowy = self.plik.with_name(f".{self.plik.name}.{secrets.token_hex(6)}")
        deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(deskryptor, "w", encoding="utf-8") as cel:
                json.dump({"wersja": WERSJA_PLIKU, "aktywne": self.aktywne, "minione": self.minione}, cel, ensure_ascii=False, separators=(",", ":"))
                cel.flush()
                os.fsync(cel.fileno())
            os.replace(tymczasowy, self.plik)
        except BaseException:
            tymczasowy.unlink(missing_ok=True)
            raise


def _historia(k: Kontekst) -> HistoriaAlarmow:
    return k.pamiec(KLUCZ_PAMIECI, lambda: HistoriaAlarmow(k.ustawienia.katalog_danych / NAZWA_PLIKU))


def poczatek_trwajacego(k: Kontekst, klucz: str) -> str | None:
    """Początek alarmu zapisany w pliku historii (przed restartem usługi albo wydaniem); None, gdy plik go nie zna albo historia nie jest tu zapisywana.
    Dzięki temu trwający alarm nie zaczyna się od nowa po każdym restarcie."""
    if not k.zapisuje_historie_alarmow:
        return None
    wpis = _historia(k).aktywne.get(klucz)
    return wpis["od"] if wpis else None


def zapisz_przebieg(k: Kontekst, alarmy: list[dict[str, Any]]) -> None:
    """Jeden krok historii po zebraniu alarmów; błąd zapisu trafia do dziennika usługi i nie przerywa zbierania stanu."""
    historia = _historia(k)
    if not historia.aktualizuj(alarmy, k.teraz_unix()):
        return
    try:
        historia.zapisz()
    except OSError as blad:
        dziennik.blad_zrodla("historia-alarmow", blad)


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Odczyt `alarmy-historia`: minione alarmy tego serwera od najnowszego i liczba alarmów trwających."""
    if parametry:
        raise BladAkcji("zle-zadanie", "Historia alarmów nie przyjmuje parametrów.")
    historia = HistoriaAlarmow(k.ustawienia.katalog_danych / NAZWA_PLIKU)
    wpisy = sorted(historia.minione, key=lambda w: w["do"], reverse=True)
    return {
        "serwer": k.ustawienia.serwer, "zebrano": iso(k.teraz_unix()), "trwajace": sum(1 for w in historia.aktywne.values() if "znikl" not in w),
        "wpisy": [{**{p: w[p] for p in POLA_WPISU}, "do": w["do"]} for w in wpisy],
    }
