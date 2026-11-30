# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wspólne elementy nowych napraw etapu 2 (Veeam, zombie, I/O, sprzątanie dysku, wdrożenie konfiguracji, wybór procesu przy braku pamięci).
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Wspólne elementy nowych akcji napraw (Veeam, zombie, I/O, sprzątanie dysku, wdrożenie konfiguracji, wybór procesu przy braku pamięci).

Każda naprawa jest zwykłą akcją z zamkniętego katalogu (`przygotuj → token → wykonaj`, żadna nie uruchamia się sama) i ma te same cechy:

* wynik `wykonaj` niesie `skutek` (`ok`, `czesciowo`, `brak`), listę kontroli w `wiersze` i identyfikator przebiegu w `szczegoly["przebieg"]`;
* weryfikator `verify(k, przebieg) → WynikWeryfikacji` w kontrakcie wyniku weryfikacji kolejki napraw: pola `passed`, `checks` i `trwa` są zgodne z modułem
  `repair_verification` kolejki napraw, ale ten moduł go nie importuje (kolejka rejestruje weryfikatory przez `repair_actions.register_verifiers`);
* cofnięcie jest osobną akcją (też za zgodą), która czyta zapis przebiegu z `RunStore` (plik `repair-actions-runs.json`, 0600, zapis atomowy).

Moduł niczego nie wykonuje na systemie: polecenia idą przez `Kontekst.uruchom` (zwykłe) albo `poza_sandbox.uruchom` (jako root poza sandboxem usługi).
"""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import outside_sandbox as poza_sandbox
from .context import BladPolecenia, BladZrodla, Kontekst, liczba_z_nazwa
from .files import zapisz_atomowo
from .settings import Ustawienia
from .authentication import BladAkcji

SKUTEK_OK = "ok"
SKUTEK_CZESCIOWO = "czesciowo"
SKUTEK_BRAK = "brak"
RUN_FILE_NAME = "repair-actions-runs.json"
RUN_FILE_VERSION = 1
RUN_RETENTION_S = 30 * 86400
RUN_LIMIT = 200
RUN_ID_PATTERN = re.compile(r"^rar-\d{14}-[0-9a-f]{6}$")
MAX_LINES = 40
MAX_LINE_LENGTH = 240
_STORE_LOCK = threading.Lock()


@dataclass(frozen=True)
class Kontrola:
    """Jedna kontrola skutku (zgodna z `repair_verification.Kontrola`): nazwa, oczekiwana i zaobserwowana wartość, wynik."""

    nazwa: str
    oczekiwane: str
    zaobserwowane: str
    ok: bool

    def jako_slownik(self) -> dict[str, Any]:
        return {"nazwa": self.nazwa, "oczekiwane": self.oczekiwane, "zaobserwowane": self.zaobserwowane, "ok": self.ok}

    def jako_wiersz(self) -> str:
        return f"{'OK' if self.ok else 'Błąd'}: {self.nazwa} — oczekiwano „{self.oczekiwane}”, jest „{self.zaobserwowane}”"


@dataclass
class WynikWeryfikacji:
    """Wynik weryfikatora (zgodny z `repair_verification.WynikWeryfikacji`); `trwa=True` oznacza, że stan końcowy jeszcze nie nastąpił, a `finalny=True` — że niezaliczona
    kontrola jest już rozstrzygnięta (np. kopia zakończona błędem) i kolejka nie ma po co czekać do terminu."""

    passed: bool
    checks: list[Kontrola] = field(default_factory=list)
    trwa: bool = False
    finalny: bool = False

    def jako_slownik(self) -> dict[str, Any]:
        return {"passed": self.passed, "trwa": self.trwa, "checks": [c.jako_slownik() for c in self.checks]}


@dataclass
class Przebieg:
    """Co wykonano (kształt jak `repair_verification.Przebieg`): akcja, cel, chwila końca akcji, wynik i odczyty bazowe."""

    akcja: str
    serwer: str
    cel: dict[str, Any]
    start_unix: float
    wynik: dict[str, Any] = field(default_factory=dict)
    kolejka: str | None = None
    baza: dict[str, Any] = field(default_factory=dict)


def shorten(text: str, limit: int = MAX_LINE_LENGTH) -> str:
    one_line = " ".join(str(text).split())
    return one_line if len(one_line) <= limit else one_line[: limit - 1] + "…"


def effect_from_checks(checks: list[Kontrola]) -> str:
    """`ok` gdy wszystkie kontrole przeszły, `brak` gdy żadna, inaczej `czesciowo` (brak kontroli to `brak`: nic nie dowodzi skutku)."""
    if not checks:
        return SKUTEK_BRAK
    passed = sum(1 for c in checks if c.ok)
    if passed == len(checks):
        return SKUTEK_OK
    return SKUTEK_CZESCIOWO if passed else SKUTEK_BRAK


def verification(checks: list[Kontrola], running: bool = False, final: bool = False) -> WynikWeryfikacji:
    """Wynik weryfikatora z listy kontroli; `running` dla stanu, który jeszcze się nie ustalił (np. trwająca kopia), `final` dla porażki, która już nie minie."""
    return WynikWeryfikacji(bool(checks) and all(c.ok for c in checks) and not running, checks, running, final)


def action_result(message: str, effect: str, checks: list[Kontrola], details: dict[str, Any] | None = None, lines: list[str] | None = None) -> dict[str, Any]:
    """Wynik `wykonaj`: komunikat, `skutek`, kontrole jako wiersze i szczegóły (tylko wartości proste: okno naprawy pokazuje je w liście faktów)."""
    return {
        "komunikat": message, "skutek": effect, "szczegoly": dict(details or {}),
        "wiersze": [c.jako_wiersz() for c in checks] + [shorten(line) for line in (lines or [])][:MAX_LINES],
    }


def refusal(code: str, message: str) -> BladAkcji:
    return BladAkcji(code, message)


def execution_error(message: str) -> BladAkcji:
    return BladAkcji("blad-wykonania", message)


def run_as_root(k: Kontekst, argv: list[str], limit_s: float) -> tuple[int, str]:
    """Polecenie jako root, poza sandboxem usługi (`systemd-run`), z połączonym wyjściem; błąd uruchomienia to `BladAkcji`."""
    try:
        return poza_sandbox.uruchom(k, argv, limit_s)
    except BladPolecenia as error:
        raise execution_error(str(error)) from error


def read_command(k: Kontekst, argv: list[str], limit_s: float = 10.0) -> tuple[int, str]:
    """Polecenie odczytu bez zmian w systemie (zwykły wykonawca kontekstu); brak programu i przekroczenie czasu to `(-1, komunikat)`."""
    try:
        return k.uruchom(argv, limit_s)
    except BladZrodla as error:
        return -1, str(error)


def validate_run_id(value: Any) -> str:
    if not isinstance(value, str) or not RUN_ID_PATTERN.fullmatch(value):
        raise BladAkcji("zle-zadanie", "Przebieg trzeba wskazać identyfikatorem (przebieg).")
    return value


def exact_target(target: Any, fields: set[str], description: str) -> dict[str, Any]:
    if not isinstance(target, dict) or set(target) != fields:
        raise BladAkcji("zle-zadanie", description)
    return target


def count_text(count: int, one: str, few: str, many: str) -> str:
    return liczba_z_nazwa(count, one, few, many)


class RunStore:
    """Zapisy przebiegów napraw (dane potrzebne do weryfikacji i cofnięcia): plik JSON w katalogu danych serwera, 0600, zapis atomowy.

    Wpis ma `id`, `action`, `cel`, `serwer`, `start`, `koniec` (czas uniksowy) i pola akcji (`dane`); `cofniety` ustawia cofnięcie."""

    def __init__(self, settings: Ustawienia, clock: Callable[[], float] = time.time) -> None:
        self.path: Path = settings.katalog_danych / RUN_FILE_NAME
        self.clock = clock

    def _read(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"wersja": RUN_FILE_VERSION, "przebiegi": {}}
        if not isinstance(data, dict) or not isinstance(data.get("przebiegi"), dict):
            return {"wersja": RUN_FILE_VERSION, "przebiegi": {}}
        return data

    def _write(self, data: dict[str, Any]) -> None:
        threshold = self.clock() - RUN_RETENTION_S
        runs = {key: value for key, value in data["przebiegi"].items() if isinstance(value, dict) and float(value.get("koniec") or 0) >= threshold}
        newest = sorted(runs.items(), key=lambda item: float(item[1].get("koniec") or 0))[-RUN_LIMIT:]
        data = {"wersja": RUN_FILE_VERSION, "przebiegi": dict(newest)}
        zapisz_atomowo(self.path, json.dumps(data, ensure_ascii=False, separators=(",", ":")), 0o600)

    def new_id(self) -> str:
        return time.strftime("rar-%Y%m%d%H%M%S", time.gmtime(self.clock())) + "-" + secrets.token_hex(3)

    def save(self, entry: dict[str, Any]) -> str:
        """Dopisuje albo zastępuje wpis (klucz `id`; brak klucza dostaje nowy identyfikator); zwraca identyfikator."""
        entry = dict(entry)
        entry.setdefault("id", self.new_id())
        entry.setdefault("koniec", self.clock())
        with _STORE_LOCK:
            data = self._read()
            data["przebiegi"][entry["id"]] = entry
            self._write(data)
        return str(entry["id"])

    def record(self, action: str, target: dict[str, Any], server: str, started_at: float, data: dict[str, Any]) -> str:
        """Zapis przebiegu akcji `action` (dane potrzebne do weryfikacji i cofnięcia); zwraca identyfikator."""
        return self.save({"action": action, "cel": target, "serwer": server, "start": started_at, "dane": data})

    def get(self, run_id: str) -> dict[str, Any] | None:
        with _STORE_LOCK:
            entry = self._read()["przebiegi"].get(run_id)
        return dict(entry) if isinstance(entry, dict) else None

    def latest(self, action: str, target: dict[str, Any] | None = None, after: float | None = None) -> dict[str, Any] | None:
        """Najnowszy wpis akcji (z tym celem, gdy podano; z końcem nie wcześniej niż `after`)."""
        with _STORE_LOCK:
            runs = [r for r in self._read()["przebiegi"].values() if isinstance(r, dict) and r.get("action") == action]
        if target is not None:
            runs = [r for r in runs if r.get("cel") == target]
        if after is not None:
            runs = [r for r in runs if float(r.get("koniec") or 0) >= after]
        return dict(max(runs, key=lambda r: float(r.get("koniec") or 0))) if runs else None

    def mark_reverted(self, run_id: str, result: dict[str, Any]) -> None:
        with _STORE_LOCK:
            data = self._read()
            entry = data["przebiegi"].get(run_id)
            if isinstance(entry, dict):
                entry["cofniety"] = {"kiedy": self.clock(), **result}
                self._write(data)


def run_for_undo(store: RunStore, run_id: str, actions: tuple[str, ...]) -> dict[str, Any]:
    """Wpis przebiegu do cofnięcia: musi istnieć, pochodzić z jednej z `actions` i nie być już cofnięty (inaczej `cel-zmienil-sie`)."""
    entry = store.get(run_id)
    if entry is None or entry.get("action") not in actions:
        raise BladAkcji("cel-zmienil-sie", "Nie ma zapisu tego przebiegu (wygasł po 30 dniach albo pochodzi z innego serwera). Odświeżanie listy napraw nic nie zmieni.")
    if entry.get("cofniety"):
        raise BladAkcji("cel-niedozwolony", "Ten przebieg został już cofnięty.")
    return entry
