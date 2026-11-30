# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Sekcja `platformy` stanu serwera: rejestr wydań projektów i rozmiar katalogów danych baz — dane, których nie ma w innych sekcjach stanu.

Każdy serwer zbiera je u siebie (projekty i bazy leżą na jednym serwerze), a strona składa platformy ze stanu obu serwerów (`platforms_model`).
Wyłącznie odczyt: dowiązania `current`, plik `RELEASE`, listy katalogów wydań i metadane plików (`stat`), bez logowania do baz i bez czytania treści plików danych.

Rejestr wydań to układ projektów Danaco: `environments/production/current → releases/<wydanie>` (albo `<program>/current → ../releases/<program>/<wydanie>`), a w katalogu
wydania plik `RELEASE` z wierszami `klucz=wartość` (`release`, `commit`, `ref`, `built`). Rozmiar liczy wątek w tle (katalog bazy potrafi mieć miliony plików) z limitem czasu
i liczby wpisów; wynik jest pamiętany `platforms.database_size_ttl_s`, a zbieranie stanu nigdy na niego nie czeka.
"""

import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .context import Kontekst, bezpiecznie, iso
from .platforms_catalog import Catalog, build_catalog, database_paths_to_measure, release_projects, version_files

SECTION_TTL_S = 60.0
MAX_PREVIOUS_RELEASES = 5
MAX_RELEASE_PROGRAMS = 12
MAX_RELEASE_FILE_B = 4096
MEASURE_BUDGET_S = 25.0
MEASURE_MAX_ENTRIES = 3_000_000
RELEASE_KEYS = ("release", "commit", "ref", "built")
ENVIRONMENT = "production"


def _read_release_file(directory: Path) -> dict[str, str]:
    """Plik `RELEASE` wydania (`klucz=wartość`), tylko znane klucze; brak pliku albo błąd odczytu to pusty wynik."""
    try:
        with open(directory / "RELEASE", encoding="utf-8", errors="replace") as handle:
            text = handle.read(MAX_RELEASE_FILE_B)
    except OSError:
        return {}
    result: dict[str, str] = {}
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() in RELEASE_KEYS:
            result[key.strip()] = value.strip()[:200]
    return result


def _mtime_iso(path: Path) -> str | None:
    try:
        return iso(path.stat().st_mtime)
    except OSError:
        return None


def _release_entry(current: Path, project: str, program: str | None) -> dict[str, Any] | None:
    """Wydanie wskazane przez dowiązanie `current` i lista poprzednich wydań z tego samego katalogu `releases`."""
    try:
        target = os.readlink(current)
    except OSError:
        return None
    release_dir = Path(os.path.normpath(current.parent / target))
    info = _read_release_file(release_dir)
    releases_dir = release_dir.parent
    previous: list[tuple[float, str]] = []
    try:
        with os.scandir(releases_dir) as entries:
            for entry in entries:
                if entry.name != release_dir.name and entry.is_dir(follow_symlinks=False):
                    previous.append((entry.stat(follow_symlinks=False).st_mtime, entry.name))
    except OSError:
        pass
    previous.sort(reverse=True)
    return {
        "projekt": project, "program": program, "srodowisko": ENVIRONMENT, "wydanie": info.get("release") or release_dir.name, "commit": info.get("commit"), "ref": info.get("ref"),
        "zbudowano": info.get("built") or _mtime_iso(release_dir), "liczba_wydan": len(previous) + 1, "zrodlo": "current",
        "poprzednie": [{"wydanie": name, "zbudowano": iso(mtime)} for mtime, name in previous[:MAX_PREVIOUS_RELEASES]],
    }


def read_project_releases(projects_root: Path, project: str) -> list[dict[str, Any]]:
    """Wydania produkcji projektu: `current` w katalogu produkcji albo w jego podkatalogach (programy projektu, np. strona, usługi, analizy e-kancelarii)."""
    production = projects_root / project / "environments" / ENVIRONMENT
    entries: list[dict[str, Any]] = []
    if (production / "current").is_symlink():
        entry = _release_entry(production / "current", project, None)
        if entry:
            entries.append(entry)
        return entries
    try:
        names = sorted(e.name for e in os.scandir(production) if e.is_dir(follow_symlinks=False))[:200]
    except OSError:
        return entries
    for name in names:
        if len(entries) >= MAX_RELEASE_PROGRAMS:
            break
        if (production / name / "current").is_symlink() and (entry := _release_entry(production / name / "current", project, name)):
            entries.append(entry)
    return entries


def read_version_file(path: Path, platform: str) -> dict[str, Any] | None:
    """Wersja programu z pliku (np. `VERSION` Diagnostic), gdy projekt nie ma katalogu `current`."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            version = handle.read(200).strip().splitlines()[0][:100]
    except (OSError, IndexError):
        return None
    return {
        "projekt": None, "platforma": platform, "program": None, "srodowisko": ENVIRONMENT, "wydanie": version, "commit": version, "ref": None, "zbudowano": _mtime_iso(path),
        "liczba_wydan": 1, "zrodlo": "plik-wersji", "poprzednie": [],
    }


def directory_size(path: Path, budget_s: float = MEASURE_BUDGET_S, max_entries: int = MEASURE_MAX_ENTRIES, clock: Callable[[], float] = time.monotonic) -> tuple[int, bool]:
    """Zajęte miejsce katalogu w bajtach (bloki dysku jak `du`) i znacznik niepełnego pomiaru (limit czasu albo liczby wpisów); bez podążania za dowiązaniami."""
    deadline = clock() + budget_s
    total = 0
    seen = 0
    stack = [path]
    while stack:
        directory = stack.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    seen += 1
                    if seen > max_entries or (seen % 512 == 0 and clock() > deadline):
                        return total, True
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        total += entry.stat(follow_symlinks=False).st_blocks * 512
                    except OSError:
                        continue
        except OSError:
            if directory == path:
                raise
    return total, False


class SizeMeter:
    """Pomiar rozmiaru katalogów w jednym wątku tła; `snapshot` oddaje ostatnie wyniki bez czekania, `update` zleca odświeżenie po upływie `ttl_s`."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._results: dict[str, dict[str, Any]] = {}
        self._started: float | None = None
        self._thread: threading.Thread | None = None

    def update(self, paths: dict[str, Path], ttl_s: float, wait: bool = False) -> None:
        with self._lock:
            thread = self._thread if self._thread is not None and self._thread.is_alive() else None
            stale = self._started is None or self._clock() - self._started >= ttl_s or not self._results.keys() >= paths.keys()
            if thread is None and paths and stale:
                self._started = self._clock()
                thread = self._thread = threading.Thread(target=self._measure, args=(dict(paths),), name="platformy-rozmiar", daemon=True)
                thread.start()
        if wait and thread is not None:
            thread.join()

    def _measure(self, paths: dict[str, Path]) -> None:
        for name, path in paths.items():
            entry: dict[str, Any] = {"sciezka": str(path), "rozmiar_b": None, "zmierzono": None, "powod": None, "niepelny": False}
            try:
                size, partial = directory_size(path)
                entry.update(rozmiar_b=size, niepelny=partial, zmierzono=iso(self._clock()))
            except OSError as error:
                entry["powod"] = "Brak dostępu do katalogu danych." if isinstance(error, PermissionError) else "Nie udało się odczytać katalogu danych."
                entry["zmierzono"] = iso(self._clock())
            with self._lock:
                self._results[name] = entry

    def snapshot(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return {name: dict(entry) for name, entry in self._results.items()}


class Memory:
    """Pamięć między próbkami: ostatnia sekcja, jej czas i miernik rozmiarów (jeden na proces usługi)."""

    def __init__(self) -> None:
        self.section: dict[str, Any] | None = None
        self.collected = 0.0
        self.meter = SizeMeter()


def _under_root(root: Path, path: str) -> Path:
    """Ścieżka bezwzględna pod korzeniem kontekstu (`/` na serwerze, katalog próbny w testach)."""
    return root / path.lstrip("/")


def build_section(k: Kontekst, catalog: Catalog, memory: Memory, wait: bool = False) -> dict[str, Any]:
    settings = k.ustawienia.platforms
    projects_root = _under_root(k.korzen, f"/{k.ustawienia.serwer}/danaco-projects")
    releases: list[dict[str, Any]] = []
    for project in release_projects(catalog):
        releases.extend(read_project_releases(projects_root, project))
    for platform, path in version_files(catalog):
        entry = read_version_file(_under_root(k.korzen, path), platform)
        if entry:
            releases.append(entry)
    candidates = {name: _under_root(k.korzen, path) for name, path in database_paths_to_measure(catalog).items()}
    existing = {name: path for name, path in candidates.items() if path.is_dir()}
    memory.meter.update(existing, settings.database_size_ttl_s, wait=wait)
    measured = memory.meter.snapshot()
    databases = [{"nazwa": name, **{key: value for key, value in measured[name].items() if key != "sciezka"}, "sciezka": str(candidates[name])} for name in existing if name in measured]
    return {"dostepne": True, "zebrano": iso(k.teraz_unix()), "wydania": releases, "bazy": databases}


def collect(k: Kontekst, wait: bool = False) -> dict[str, Any]:
    """Sekcja `platformy` stanu serwera (z krótkim buforem: rejestr wydań i lista katalogów nie zmieniają się co próbkę)."""
    settings = k.ustawienia.platforms
    if not settings.enabled:
        return {"dostepne": False, "powod": "Moduł Platformy jest wyłączony w ustawieniach tego serwera."}
    memory = k.pamiec("platformy", Memory)
    if memory.section is not None and k.teraz_unix() - memory.collected < SECTION_TTL_S and not wait:
        return memory.section
    section = bezpiecznie("platformy", "Nie udało się odczytać rejestru wydań i rozmiarów baz.", lambda: build_section(k, build_catalog(settings), memory, wait))
    memory.section, memory.collected = section, k.teraz_unix()
    return section
