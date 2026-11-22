# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zadania w tle modułu „Drukarka”: utworzenie i przywrócenie kopii konfiguracji trwają do ok. 10 minut, więc akcja tylko je uruchamia.

Stan zadania (`running`, `succeeded`, `failed`, `interrupted`) jest w pamięci i w `data/printer/tasks.json` (zapis atomowy, 0600,
najwyżej `MAX_TASKS` ostatnich). Zadanie, które przy starcie usługi figuruje jako `running`, przerwał restart: dostaje stan
`interrupted`. W jednej grupie (np. kopie) działa najwyżej jedno zadanie naraz.
"""

from __future__ import annotations

import json
import secrets
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .files import zapisz_atomowo
from .printer_ews import PrinterError, PrinterFormError
from .printer_settings import PrinterSettings, printer_data_path

TASKS_FILE = "tasks.json"
MAX_TASKS = 50
STATES = ("running", "succeeded", "failed", "interrupted")
PUBLIC_FIELDS = ("id", "kind", "group", "state", "actor", "params", "started_at", "finished_at", "result", "error")

_lock = threading.Lock()
_tasks: dict[Path, dict[str, dict[str, Any]]] = {}


class TaskBusy(PrinterFormError):
    """W tej grupie działa już inne zadanie."""


class TaskNotFound(PrinterFormError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(3)


def _path(settings: PrinterSettings) -> Path:
    return printer_data_path(settings, TASKS_FILE)


def _load(path: Path) -> dict[str, dict[str, Any]]:
    """Zadania z pliku przy pierwszym użyciu w procesie; `running` z poprzedniego procesu to `interrupted`."""
    if path in _tasks:
        return _tasks[path]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        loaded = data.get("tasks") if isinstance(data, dict) else None
    except (OSError, ValueError):
        loaded = None
    tasks: dict[str, dict[str, Any]] = {}
    for task in loaded if isinstance(loaded, list) else []:
        if isinstance(task, dict) and isinstance(task.get("id"), str) and task.get("state") in STATES:
            if task["state"] == "running":
                task.update(state="interrupted", finished_at=task.get("finished_at") or _now(),
                            error={"code": "interrupted", "message": "Zadanie przerwał restart usługi; sprawdź stan drukarki i kopii."})
            tasks[task["id"]] = task
    _tasks[path] = tasks
    return tasks


def _save(path: Path, tasks: dict[str, dict[str, Any]]) -> None:
    newest = sorted(tasks.values(), key=lambda t: t["started_at"] + t["id"], reverse=True)
    running = [t for t in newest if t["state"] == "running"]
    kept = running + [t for t in newest if t["state"] != "running"][:max(0, MAX_TASKS - len(running))]
    tasks.clear()
    tasks.update((t["id"], t) for t in kept)
    zapisz_atomowo(path, json.dumps({"version": 1, "tasks": kept}, ensure_ascii=False, indent=2) + "\n", 0o600)


def _public(task: dict[str, Any]) -> dict[str, Any]:
    return {key: task.get(key) for key in PUBLIC_FIELDS}


def running(settings: PrinterSettings, group: str) -> dict[str, Any] | None:
    """Zadanie działające w grupie albo None."""
    with _lock:
        tasks = _load(_path(settings))
        task = next((t for t in tasks.values() if t["group"] == group and t["state"] == "running"), None)
        return _public(task) if task else None


def start(settings: PrinterSettings, kind: str, group: str, actor: str, params: dict[str, Any], work: Callable[[], dict[str, Any]],
          on_finish: Callable[[dict[str, Any]], None] | None = None, spawn: Callable[[Callable[[], None], str], None] | None = None) -> dict[str, Any]:
    """Uruchamia `work` w wątku i zwraca stan zadania; `on_finish` dostaje stan końcowy (np. wpis audytu)."""
    path = _path(settings)
    with _lock:
        tasks = _load(path)
        busy = next((t for t in tasks.values() if t["group"] == group and t["state"] == "running"), None)
        if busy is not None:
            raise TaskBusy(f"Trwa już zadanie {busy['kind']} ({busy['id']}). Poczekaj na jego koniec.")
        task = {"id": _new_id(), "kind": kind, "group": group, "state": "running", "actor": actor, "params": params,
                "started_at": _now(), "finished_at": None, "result": None, "error": None}
        tasks[task["id"]] = task
        _save(path, tasks)
        snapshot = _public(task)
    (spawn or _spawn)(lambda: _run(path, task, work, on_finish), f"printer-{kind}")
    return snapshot


def _spawn(target: Callable[[], None], name: str) -> None:
    threading.Thread(target=target, name=name, daemon=True).start()


def _run(path: Path, task: dict[str, Any], work: Callable[[], dict[str, Any]], on_finish: Callable[[dict[str, Any]], None] | None) -> None:
    try:
        result = work()
        update: dict[str, Any] = {"state": "succeeded", "result": result}
    except PrinterError as error:
        update = {"state": "failed", "error": {"code": error.code, "message": error.message}}
    except Exception as error:  # noqa: BLE001 — zadanie w tle nie może zginąć bez śladu; szczegół trafia do stanu zadania
        update = {"state": "failed", "error": {"code": "internal", "message": f"Nieoczekiwany błąd zadania ({type(error).__name__})."}}
    with _lock:
        task.update(update, finished_at=_now())
        tasks = _load(path)
        tasks[task["id"]] = task
        _save(path, tasks)
        final = _public(task)
    if on_finish is not None:
        on_finish(final)


def get(settings: PrinterSettings, task_id: Any) -> dict[str, Any]:
    with _lock:
        task = _load(_path(settings)).get(task_id) if isinstance(task_id, str) else None
        if task is None:
            raise TaskNotFound("Nie ma takiego zadania drukarki.")
        return _public(task)


def recent(settings: PrinterSettings, group: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    """Ostatnie zadania (od najnowszego), opcjonalnie tylko z jednej grupy."""
    with _lock:
        tasks = sorted(_load(_path(settings)).values(), key=lambda t: t["started_at"] + t["id"], reverse=True)
        return [_public(t) for t in tasks if group is None or t["group"] == group][:limit]


def forget_cache() -> None:
    """Zapomina stan w pamięci (testy i ponowne wczytanie pliku)."""
    with _lock:
        _tasks.clear()
