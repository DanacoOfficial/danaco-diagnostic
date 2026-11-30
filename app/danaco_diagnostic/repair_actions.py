# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Rejestr nowych napraw etapu 2: akcje zamkniętego katalogu (walidacja celu, opis przygotowania, wykonanie), weryfikatory, cofnięcia i odczyty wyboru celu.
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Rejestr nowych akcji napraw: akcje zamkniętego katalogu (walidacja celu, opis przygotowania, wykonanie), weryfikatory, cofnięcia i odczyty wyboru celu.

Moduł jest podpięty do katalogu akcji jednym wpisem w `akcje_zarzadzania.MODULY` (kontrakt jak innych modułów zarządzania: `AKCJE`, `waliduj_cel`, `przygotuj`,
`wykonaj`, `wymaga_hasla`), a odczyty `memory-consumer-select`, `io-throttle-select` i `config-deploy-areas` jednym wpisem w `odczyty_zarzadzania.ODCZYTY`. Żadna z napraw nie uruchamia się sama:
każda przechodzi `przygotuj → token → wykonaj` z oknem potwierdzenia (dokładne polecenie, ryzyko, cofnięcie), a wynik niesie `skutek` (ok / czesciowo / brak).

Kolejka przygotowanych napraw (`repair_queue*`, `repair_preparers`, `repair_verification`) dostaje stąd gotowe weryfikatory w jej kontrakcie
(`register_verifiers`): każda akcja z `AKCJE` ma `verify(kontekst, przebieg) → WynikWeryfikacji`, odczyt bazowy po wykonaniu (`BAZY`) i okno ustalania/terminu (`OKNA`).

| Naprawa | Akcje | Cofnięcie | Okno weryfikacji (ustalanie / termin) |
|---|---|---|---|
| kopia Veeam | `veeam-job-start`, `veeam-difference-storage-create` | `veeam-difference-storage-remove` (rmdir pustego) | 0 / 2 h; 0 / 30 s |
| zombie | `zombie-reap` | brak (proces martwy) | 0 / 10 s |
| I/O | `io-throttle` | `io-throttle-restore` | 60 s / 180 s |
| dysk | `disk-cleanup-run`, `trash-empty` | `disk-cleanup-restore` (kosz-przywroc); `trash-empty` nieodwracalne | 0 / 120 s; 0 / 15 min |
| konfiguracja | `config-deploy-area` | `config-deploy-restore` | 0 / 60 s |
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from types import ModuleType
from typing import Any

from . import repair_actions_config, repair_actions_disk, repair_actions_io, repair_actions_process, repair_actions_veeam
from .context import Kontekst
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

MODULES: tuple[ModuleType, ...] = (repair_actions_veeam, repair_actions_process, repair_actions_io, repair_actions_disk, repair_actions_config)
AKCJE: tuple[str, ...] = tuple(action for module in MODULES for action in module.ACTIONS)
OWNER: dict[str, ModuleType] = {action: module for module in MODULES for action in module.ACTIONS}
PASSWORD_ACTIONS = frozenset({repair_actions_config.DEPLOY, repair_actions_config.RESTORE})
UNDO_OF: dict[str, str] = {
    repair_actions_veeam.CREATE_STORAGE: repair_actions_veeam.REMOVE_STORAGE, repair_actions_io.THROTTLE: repair_actions_io.RESTORE,
    repair_actions_disk.CLEANUP: repair_actions_disk.RESTORE, repair_actions_config.DEPLOY: repair_actions_config.RESTORE,
}
# Weryfikatory (kontrakt wyniku weryfikacji z `repair_verification`), odczyty bazowe po wykonaniu i okna `(czas ustalania, termin)` w sekundach.
WERYFIKATORY: dict[str, Callable[[Any, Any], Any]] = {a: m.VERIFY[a] for m in MODULES for a in m.ACTIONS}
BAZY: dict[str, Callable[[Any, dict[str, Any]], dict[str, Any]]] = {a: f for m in MODULES for a, f in m.BASELINE.items()}
OKNA: dict[str, tuple[float, float]] = {a: w for m in MODULES for a, w in m.WINDOWS.items()}
# Odczyty (bez tokenu, bez zmian na serwerze): wybór celu naprawy; trafiają do `odczyty_zarzadzania.ODCZYTY`.
ODCZYTY: dict[str, Callable[[Kontekst, dict[str, Any] | None], dict[str, Any]]] = {
    "memory-consumer-select": repair_actions_process.select_memory_consumer,
    "io-throttle-select": repair_actions_io.select_io_writer,
    "config-deploy-areas": repair_actions_config.deploy_areas,
}
_LOCKS: dict[ModuleType, threading.Lock] = {module: threading.Lock() for module in MODULES}


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    return OWNER[akcja].validate_target(akcja, cel)


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    return akcja in PASSWORD_ACTIONS


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    """Opis do okna potwierdzenia; niczego nie zmienia (tylko odczyty i plan `--dry-run`/`--check`)."""
    return OWNER[akcja].PREPARE[akcja](k, ustawienia, akcja, cel)


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    """Wykonanie po potwierdzeniu: warunki są sprawdzane jeszcze raz w module akcji; jedna naprawa modułu naraz."""
    module = OWNER[akcja]
    lock = _LOCKS[module]
    if not lock.acquire(blocking=False):
        raise BladAkcji("cel-niedozwolony", "Inna naprawa tego rodzaju jest właśnie w toku. Poczekaj na jej koniec.")
    try:
        return module.EXECUTE[akcja](k, ustawienia, akcja, cel)
    finally:
        lock.release()


def register_verifiers(registry: dict[str, Callable[[Any, Any], Any]], windows: dict[str, Any] | None = None, window_type: Callable[[float, float], Any] | None = None,
                       baselines: dict[str, Callable[[Any, dict[str, Any]], dict[str, Any]]] | None = None) -> None:
    """Wpisuje weryfikatory (i opcjonalnie okna oraz odczyty bazowe) do rejestrów kolejki napraw (`REJESTR_WERYFIKATOROW`, `OKNA_WERYFIKACJI`, `BAZY_WERYFIKACJI`).

    `window_type` to klasa okna kolejki (`Okno(settle_s, deadline_s)`); bez niej okna nie są wpisywane."""
    registry.update(WERYFIKATORY)
    if windows is not None and window_type is not None:
        windows.update({action: window_type(settle, deadline) for action, (settle, deadline) in OKNA.items()})
    if baselines is not None:
        baselines.update(BAZY)
