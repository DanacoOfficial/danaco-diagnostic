# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przywracanie z kopii zapasowych: źródła kopii, punkty (data, rozmiar, zawartość), przeglądanie, podgląd, porównanie, wyszukiwanie i przywracanie.

Strona „Przywracanie” (`#/przywracanie`) pokazuje wszystkie kopie tego serwera, jakie istnieją naprawdę:

* obraz całej maszyny z agenta Veeam (wersje kopii z `veeamconfig backup list` i `point list`; przeglądać można punkt zamontowany
  tylko do odczytu przez `punkty_kopii`, wcześniej trzeba go otworzyć istniejącym przyciskiem „Przeglądaj”);
* kopie plikowe tworzone przez zadania systemd (zrzuty baz `pg_dump`, `config.php` Nextcloud, zrzuty baz i Qdrant na danaco-nexus):
  katalogi z plikami nadpisywanymi co tydzień albo codziennie; pliki powstałe w jednym przebiegu (przerwy do 30 min) tworzą jeden punkt.

Operacje działają jak reszta eksploratora (`danaco-diagnostic pliki <operacja> -`, jako root, parametry w pierwszym wierszu wejścia):
`kopie-zrodla`, `kopie-punkty`, `kopie-drzewo`, `kopie-podglad`, `kopie-porownaj`, `kopie-szukaj` tylko czytają, a `kopie-przywroc-plan`
opisuje skutek przywrócenia bez zmian. Zmienia dopiero `kopie-przywroc`, wywoływane wyłącznie przez akcję `przywroc-z-kopii`
(`backup_restore_actions`: okno potwierdzenia, token, hasło przy ryzyku, wpis w dzienniku akcji).

Przywrócenie kopiuje przez `kopiowanie.kopiuj` (deskryptory katalogów, zdjęcie SUID i SGID, kosz zamiast nadpisania) w jednym z dwóch trybów:
`obok` (domyślny: `<nazwa>.przywrocone-<data kopii>` w katalogu obok dawnego miejsca albo w katalogu przywracania) albo `na-miejsce` (obecny wpis
trafia do kosza, a na jego miejsce wraca wersja z kopii). Po kopiowaniu liczone są sumy kontrolne SHA-256 źródła i celu (dla katalogu — skrót
spisu wszystkich plików, dowiązań i katalogów); niezgodność kończy się odmową `suma-niezgodna`. Nic nie jest zapisywane w katalogach kopii ani
w punkcie zamontowanym, a ścieżki dowiązań wychodzące poza punkt są odrzucane.
"""

import contextlib
import difflib
import fnmatch
import hashlib
import os
import re
import shutil
import stat
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from . import explorer as eksplorator, backups as kopie, copying as kopiowanie, backup_points as punkty_kopii
from .explorer import BladPliku, ZasadyKosza
from .context import SRODOWISKO_POLECEN, liczba_z_nazwa
from .trash_entries import znajdz_korzenie
from .settings import Ustawienia

OPERATIONS = ("kopie-zrodla", "kopie-punkty", "kopie-drzewo", "kopie-podglad", "kopie-porownaj", "kopie-szukaj", "kopie-przywroc-plan", "kopie-przywroc")
READ_OPERATIONS = frozenset(OPERATIONS[:-1])
VEEAM_ID = "veeam"
GAP_BETWEEN_RUNS_S = 1800
MAX_ENTRIES = 2000
MAX_PREVIEW_B = 256 * 1024
MAX_HASH_FILE_B = 2 * 1024 ** 3
HASH_CHUNK_B = 4 * 1024 * 1024
MAX_DIFF_LINES = 5000
MAX_DIFF_FILE_B = eksplorator.MAKS_TEKST_B
MAX_SEARCH_RESULTS = 300
MIN_PATTERN_LENGTH = 2
SEARCH_TIME_LIMIT_S = 20.0
MAX_TREE_WALK = 200_000
MAX_ITEMS = 200
MAX_HISTORY_SCAN = 20_000
MAX_HISTORY_ENTRIES = 100
RESTORE_ACTION = "przywroc-z-kopii"
VERIFY_TIME_LIMIT_S = 900.0
MAX_PATH_LENGTH = 4096
SKIPPED_NAMES = frozenset({"README.md", "CHANGELOG.md"})
SKIPPED_SUFFIXES = (".tworzenie", ".partial", ".tmp", ".danaco-przenoszenie", ".danaco-kopiowanie")
PSEUDO_TOP_DIRS = frozenset({"proc", "sys", "dev", "run"})
POINT_ID = re.compile(r"^([a-z0-9]+(?:-[a-z0-9]+)*):(.{1,300})$")
DIRECTORY_KEY = re.compile(r"^d:([A-Za-z0-9._ -]{1,200})$")
TIME_KEY = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
SIZE_UNITS = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3, "TB": 1024 ** 4}
SESSION_OIB = re.compile(r"OIB ID:\s*\{?([0-9a-fA-F-]{36})\}?")
SESSION_SIZE = re.compile(r"(Processed|Transferred):\s*([0-9]+(?:[.,][0-9]+)?)\s*([KMGT]?B)")
MODES = ("obok", "na-miejsce")
RESTORE_SUFFIX = ".przywrocone-"
RESTORE_DIR_NAME = "przywrocone-kopie"
SECRET_LINE = re.compile(r"""^(\s*['"]?[\w.-]*(?:pass(?:word)?|secret|salt|token|api[_-]?key|private[_-]?key|credential)[\w.-]*['"]?\s*(?:=>|=|:)\s*)(.*?)(,?)\s*$""", re.IGNORECASE)
MASK = "\u2022\u2022\u2022\u2022\u2022\u2022 (ukryte)"
TYPE_LABELS = {"full": "pełna", "increment": "przyrostowa", "incremental": "przyrostowa", "reverseincrement": "przyrostowa"}


@dataclass(frozen=True)
class Source:
    """Katalog z plikami kopii jednego zadania. `counterparts` łączy nazwę pliku kopii (wyrażenie regularne) z miejscem, do którego kopia pasuje na serwerze."""

    id: str
    name: str
    directory: str
    description: str
    format: str
    retention: str
    timer: str | None = None
    counterparts: tuple[tuple[str, str], ...] = ()


# Kopie plikowe znane z zadań systemd obu serwerów (stan z 21.10.2026). Źródło bez katalogu na danym serwerze jest pomijane.
DEFAULT_SOURCES = (
    Source("aio-baza", "Baza Danaco AiO", "/danaco-server/danaco-projects/danaco-aio/environments/production/data/kopie",
           "Dobowy zrzut bazy danaco_aio z kontenera (pg_dump), sprawdzony przez pg_restore -l.", "pg_dump -Fc (.dump)", "7 plików, nadpisywanych co tydzień (po dniu tygodnia)",
           "danaco-aio-backup.timer"),
    Source("nextcloud-group", "Nextcloud danaco-group", "/danaco-server/danaco-projects/danaco-group/environments/production/data/cloud/kopie",
           "Dobowy zrzut bazy Nextcloud i plik config.php.", "pg_dump -Fc (.dump) i config.php", "7 dni, nadpisywane co tydzień", "danaco-group-cloud-backup.timer"),
    Source("nextcloud-core", "Nextcloud danaco-core", "/danaco-server/danaco-projects/danaco-core/environments/production/cloud/data/kopie",
           "Dobowy zrzut bazy Nextcloud i plik config.php.", "pg_dump -Fc (.dump) i config.php", "7 dni, nadpisywane co tydzień", "danaco-core-cloud-backup.timer"),
    Source("too-baza", "Baza Danaco Too", "/danaco-server/danaco-projects/danaco-too/environments/production/databases/backups",
           "Zrzut bazy Danaco Too (14 miejsc obiegowych).", "pg_dump -Fc (.dump)", "14 plików obiegowych"),
    Source("zrzuty-nexus", "Zrzuty baz przed kopią (danaco-nexus)", "/danaco-nexus/danaco-services/backup/veeam/data/dump",
           "Zrzuty baz Postgres, kontenerów, Qdrant i Valkey o 21:15 UTC, godzinę przed obrazem maszyny; stałe pliki nadpisywane co przebieg.",
           "pg_dump, .sql.zst, qdrant.snapshot, valkey.rdb.zst, SHA256SUMS", "jeden przebieg, nadpisywany codziennie", "danaco-backup-dumps.timer"),
)


@dataclass
class Env:
    settings: Ustawienia
    sources: tuple[Source, ...]
    veeam: Callable[[list[str], float], tuple[int, str]] | None
    places: punkty_kopii.Miejsca
    trash: ZasadyKosza
    trash_roots: list
    restore_dir: Path
    now: Callable[[], float] = time.time

    @classmethod
    def from_settings(cls, settings: Ustawienia, trash: ZasadyKosza, sources: tuple[Source, ...] | None = None) -> "Env":
        has_agent = shutil.which(punkty_kopii.PROGRAM, path=SRODOWISKO_POLECEN["PATH"]) is not None
        chosen = DEFAULT_SOURCES if sources is None else sources
        return cls(
            settings=settings, sources=tuple(s for s in chosen if os.path.isdir(s.directory)),
            veeam=punkty_kopii.wywolaj_veeamconfig if has_agent else None, places=punkty_kopii.Miejsca.z_ustawien(settings), trash=trash,
            trash_roots=znajdz_korzenie(settings.kosz), restore_dir=settings.katalog_danych / RESTORE_DIR_NAME,
        )


@dataclass(frozen=True)
class Point:
    id: str
    kind: str
    created: str
    root: str
    source: Source | None = None
    names: tuple[str, ...] | None = None
    registry: dict[str, Any] | None = None

    @property
    def date(self) -> str:
        return self.created[:10]

    def summary(self) -> dict[str, Any]:
        return {"id": self.id, "source": self.source.id if self.source else VEEAM_ID, "created": self.created, "kind": self.kind}


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _readable(text: str) -> str:
    return eksplorator.czytelny_tekst(text) if eksplorator.nieczytelny_tekst(text) else text


def _bad_path(message: str) -> BladPliku:
    return BladPliku("sciezka-niepoprawna", message)


def split_path(value: Any) -> list[str]:
    """Ścieżka w kopii: bezwzględna, bez „..” i bez znaków sterujących; zwraca niepuste człony."""
    if not isinstance(value, str) or not value.startswith("/") or len(value) > MAX_PATH_LENGTH or any(ord(c) < 32 for c in value):
        raise _bad_path("Ścieżka w kopii musi zaczynać się od / i nie może zawierać znaków sterujących.")
    parts = [p for p in value.split("/") if p not in ("", ".")]
    if ".." in parts:
        raise _bad_path("Ścieżka w kopii nie może zawierać członu „..”.")
    return parts


def _under(path: str, directory: str) -> bool:
    return path == directory or path.startswith(directory.rstrip("/") + "/")


# --- źródła i punkty plikowe ---------------------------------------------------------------------------------------------------

def _skipped(name: str) -> bool:
    return name.startswith(".") or name in SKIPPED_NAMES or name.endswith(SKIPPED_SUFFIXES)


def _tree_size(path: str, limit: int = MAX_TREE_WALK) -> tuple[int | None, int | None]:
    """(bajty, liczba plików) katalogu bez wchodzenia w dowiązania; `None`, gdy drzewo przekracza limit wpisów."""
    total = files = seen = 0
    for base, dirs, names in os.walk(path, followlinks=False):
        for name in names:
            seen += 1
            if seen > limit:
                return None, None
            try:
                st = os.lstat(os.path.join(base, name))
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                total += st.st_size
                files += 1
        seen += len(dirs)
    return total, files


def _scan_source(source: Source) -> tuple[list[list[tuple[float, str, int]]], list[tuple[float, str]]]:
    """Przebiegi (pliki z przerwami do 30 min) i podkatalogi katalogu kopii; błąd odczytu katalogu to odmowa."""
    files: list[tuple[float, str, int]] = []
    directories: list[tuple[float, str]] = []
    try:
        with os.scandir(source.directory) as entries:
            for entry in entries:
                if _skipped(entry.name):
                    continue
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if stat.S_ISREG(st.st_mode):
                    files.append((st.st_mtime, entry.name, st.st_size))
                elif stat.S_ISDIR(st.st_mode):
                    directories.append((st.st_mtime, entry.name))
    except OSError as error:
        raise eksplorator._odmowa_systemu(error, source.directory) from error
    files.sort()
    runs: list[list[tuple[float, str, int]]] = []
    for item in files:
        if runs and item[0] - runs[-1][-1][0] <= GAP_BETWEEN_RUNS_S:
            runs[-1].append(item)
        else:
            runs.append([item])
    return runs, directories


def file_points(source: Source) -> list[dict[str, Any]]:
    """Punkty kopii plikowej od najnowszego: pliki z jednego przebiegu tworzą jeden punkt, każdy podkatalog jest osobnym punktem."""
    runs, directories = _scan_source(source)
    points = []
    for run in runs:
        names = sorted(n for _, n, _ in run)
        points.append({
            "id": f"{source.id}:{_iso(run[0][0])}", "source": source.id, "created": _iso(run[-1][0]), "kind": "files", "type": None, "corrupt": False,
            "size_bytes": sum(s for _, _, s in run), "files": len(run), "names": [_readable(n) for n in names[:12]], "content": _files_content(names), "mounted": None,
        })
    for mtime, name in directories:
        size, count = _tree_size(os.path.join(source.directory, name))
        points.append({
            "id": f"{source.id}:d:{name}", "source": source.id, "created": _iso(mtime), "kind": "directory", "type": None, "corrupt": False,
            "size_bytes": size, "files": count, "names": [_readable(name)], "content": f"katalog {_readable(name)}" + (f", {liczba_z_nazwa(count, 'plik', 'pliki', 'plików')}" if count is not None else ""),
            "mounted": None,
        })
    points.sort(key=lambda p: p["created"], reverse=True)
    return points


def _files_content(names: list[str]) -> str:
    shown = ", ".join(_readable(n) for n in names[:3]) + (f" i {len(names) - 3} innych" if len(names) > 3 else "")
    return f"{liczba_z_nazwa(len(names), 'plik', 'pliki', 'plików')}: {shown}"


def _find_file_point(source: Source, key: str) -> Point | None:
    directory_key = DIRECTORY_KEY.match(key)
    if directory_key:
        path = os.path.join(source.directory, directory_key.group(1))
        try:
            st = os.lstat(path)
        except OSError:
            return None
        return Point(f"{source.id}:{key}", "directory", _iso(st.st_mtime), path, source) if stat.S_ISDIR(st.st_mode) else None
    if not TIME_KEY.match(key):
        return None
    runs, _ = _scan_source(source)
    run = next((r for r in runs if _iso(r[0][0]) == key), None)
    if run is None:
        return None
    return Point(f"{source.id}:{key}", "files", _iso(run[-1][0]), source.directory, source, tuple(sorted(n for _, n, _ in run)))


# --- Veeam ---------------------------------------------------------------------------------------------------------------------------------

def _to_bytes(value: str, unit: str) -> int:
    return int(float(value.replace(",", ".")) * SIZE_UNITS[unit])


def _session_sizes(run: Callable[[list[str], float], tuple[int, str]]) -> dict[str, tuple[int | None, int | None]]:
    """Dla udanych sesji kopii: identyfikator punktu → (przetworzone, przesłane) bajty z `session info` (tylko odczyt)."""
    code, text = run([punkty_kopii.PROGRAM, "session", "list"], punkty_kopii.LIMIT_POLECENIA_AGENTA_S)
    if code != 0:
        return {}
    sizes: dict[str, tuple[int | None, int | None]] = {}
    sessions = [s for s in kopie._sesje(text) if (s["rodzaj"] or "").lower() == "backup" and s["stan"] in ("success", "warning") and s["id"]]
    for session in sessions[:60]:
        identifier = kopie.identyfikator(session["id"])
        if identifier is None:
            continue
        code, info = run([punkty_kopii.PROGRAM, "session", "info", "--id", identifier], punkty_kopii.LIMIT_POLECENIA_AGENTA_S)
        oib = SESSION_OIB.search(info) if code == 0 else None
        if oib is None:
            continue
        values = {m.group(1): _to_bytes(m.group(2), m.group(3)) for m in SESSION_SIZE.finditer(info)}
        sizes[oib.group(1).lower()] = (values.get("Processed"), values.get("Transferred"))
    return sizes


def _mounted_registry(env: Env) -> dict[str, Any] | None:
    places = env.places
    if not places.baza.is_dir():
        return None
    try:
        with punkty_kopii._zamek(places, wylaczny=False):
            return punkty_kopii._zamontowany(places)
    except BladPliku as error:
        if error.kod in ("punkt-zajety", "punkt-niezamontowany"):
            return None
        raise


def veeam_points(env: Env) -> list[dict[str, Any]]:
    if env.veeam is None:
        raise BladPliku("brak-agenta", "Na tym serwerze nie ma agenta kopii Veeam.")
    points = kopie.punkty_przywracania(env.veeam)
    if points is None:
        raise BladPliku("agent-niedostepny", "Agent kopii Veeam nie podał listy punktów przywracania.")
    sizes = _session_sizes(env.veeam)
    registry = _mounted_registry(env)
    result = []
    for point in points:
        processed, transferred = sizes.get(point["id"], (None, None))
        label = TYPE_LABELS.get(point["rodzaj"] or "", point["rodzaj"] or "")
        result.append({
            "id": f"{VEEAM_ID}:{point['id']}", "source": VEEAM_ID, "created": point["utworzono"], "kind": "image", "type": point["rodzaj"], "corrupt": point["uszkodzony"],
            "size_bytes": transferred, "processed_bytes": processed, "files": None, "names": [],
            "content": "Obraz całej maszyny" + (f" ({label})" if label else "") + (" — otwarty tylko do odczytu" if registry and registry.get("id") == point["id"] else ""),
            "mounted": bool(registry and registry.get("id") == point["id"]), "job": point["zadanie"],
        })
    return result


# --- źródła i punkty (operacje odczytu) -------------------------------------------------------------------------------------------------

def op_sources(env: Env, params: dict[str, Any]) -> dict[str, Any]:
    sources = []
    for source in env.sources:
        entry: dict[str, Any] = {
            "id": source.id, "name": source.name, "kind": "files", "description": source.description, "format": source.format, "retention": source.retention,
            "timer": source.timer, "directory": source.directory, "error": None,
        }
        try:
            points = file_points(source)
            entry.update(points=len(points), latest=points[0]["created"] if points else None, size_bytes=sum(p["size_bytes"] or 0 for p in points))
        except BladPliku as error:
            entry.update(points=0, latest=None, size_bytes=0, error=error.komunikat)
        sources.append(entry)
    if env.veeam is not None:
        entry = {"id": VEEAM_ID, "name": "Obraz maszyny (Veeam)", "kind": "image", "timer": None, "directory": None, "error": None,
                 "description": "Obraz całej maszyny wysyłany co noc do chmury OVHcloud; zadaniami zarządza portal kopii (tryb tylko do odczytu), więc strona ich nie uruchamia.",
                 "format": "Veeam Agent for Linux: kopia pełna i przyrostowa, kompresja Lz4", "retention": "według zadania w portalu (zwykle 14 dni)"}
        try:
            points = veeam_points(env)
            entry.update(points=len(points), latest=points[0]["created"] if points else None, size_bytes=sum(p["size_bytes"] or 0 for p in points))
        except BladPliku as error:
            entry.update(points=0, latest=None, size_bytes=0, error=error.komunikat)
        sources.insert(0, entry)
    return {"server": env.settings.serwer, "sources": sources, "fetched": _iso(env.now()), "restore_directory": str(env.restore_dir)}


def op_points(env: Env, params: dict[str, Any]) -> dict[str, Any]:
    wanted = params.get("source")
    if wanted is not None and (not isinstance(wanted, str) or len(wanted) > 80):
        raise BladPliku("dane-niepoprawne", "Źródło kopii wskazuje jego identyfikator.")
    points: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for source in env.sources:
        if wanted not in (None, source.id):
            continue
        try:
            points += file_points(source)
        except BladPliku as error:
            errors.append({"source": source.id, "message": error.komunikat})
    if wanted in (None, VEEAM_ID) and env.veeam is not None:
        try:
            points += veeam_points(env)
        except BladPliku as error:
            errors.append({"source": VEEAM_ID, "message": error.komunikat})
    if wanted is not None and wanted != VEEAM_ID and not any(s.id == wanted for s in env.sources):
        raise BladPliku("zrodlo-nieznane", "Takiego źródła kopii nie ma na tym serwerze.")
    points.sort(key=lambda p: p["created"], reverse=True)
    return {"server": env.settings.serwer, "points": points, "errors": errors, "fetched": _iso(env.now())}


# --- otwieranie punktu i ścieżki w nim ---------------------------------------------------------------------------------------------------

@contextlib.contextmanager
def open_point(env: Env, point_id: Any) -> Iterator[Point]:
    """Punkt gotowy do odczytu. Punkt Veeam musi być zamontowany; na czas operacji trzyma wspólny zamek, więc nie zostanie odmontowany w trakcie."""
    match = POINT_ID.match(point_id) if isinstance(point_id, str) else None
    if match is None:
        raise BladPliku("dane-niepoprawne", "Punkt kopii wskazuje identyfikator w postaci źródło:klucz.")
    source_id, key = match.groups()
    if source_id == VEEAM_ID:
        identifier = kopie.identyfikator(key)
        if identifier is None or identifier != key.lower():
            raise BladPliku("dane-niepoprawne", "Niepoprawny identyfikator punktu przywracania.")
        places = env.places
        if not places.baza.is_dir():
            raise BladPliku("punkt-niezamontowany", punkty_kopii.KOMUNIKAT_NIEZAMONTOWANY)
        with punkty_kopii._zamek(places, wylaczny=False):
            registry = punkty_kopii._zamontowany(places)
            if registry is None:
                raise BladPliku("punkt-niezamontowany", "Ta kopia obrazu maszyny nie jest otwarta. Otwórz ją przyciskiem „Przeglądaj” (łączenie z chmurą trwa kilka minut).")
            if registry["id"] != identifier:
                raise BladPliku("inny-punkt-zamontowany", "Otwarty jest inny punkt kopii. Odmontuj go albo otwórz ten, który chcesz przeglądać.")
            punkty_kopii._dotknij(places)
            yield Point(point_id, "image", registry.get("utworzono") or "", str(places.montaz), None, None, registry)
        return
    source = next((s for s in env.sources if s.id == source_id), None)
    if source is None:
        raise BladPliku("zrodlo-nieznane", "Takiego źródła kopii nie ma na tym serwerze.")
    point = _find_file_point(source, key)
    if point is None:
        raise BladPliku("nie-ma-punktu", "Takiej kopii już nie ma (pliki zostały nadpisane przez kolejny przebieg). Odśwież listę.")
    yield point


def real_path(point: Point, parts: list[str], follow: bool = True) -> str:
    """Ścieżka na dysku dla ścieżki w kopii; wszystko, co po rozwinięciu dowiązań wychodzi poza punkt, jest odrzucane."""
    if point.names is not None and parts and parts[0] not in point.names:
        raise BladPliku("nie-ma", "Tego pliku nie ma w tej kopii.")
    if point.names is not None and not parts:
        return point.root
    path = os.path.join(point.root, *parts)
    root = os.path.realpath(point.root)
    resolved = os.path.realpath(path) if follow else os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))
    if not _under(resolved, root):
        raise BladPliku("poza-punktem", "To dowiązanie w kopii wskazuje poza kopię, więc nie jest tu otwierane.")
    return path


def _lstat(path: str) -> os.stat_result:
    try:
        return os.lstat(path)
    except OSError as error:
        raise eksplorator._odmowa_systemu(error, path) from error


def _entry_type(st: os.stat_result) -> str:
    return "directory" if stat.S_ISDIR(st.st_mode) else "link" if stat.S_ISLNK(st.st_mode) else "file" if stat.S_ISREG(st.st_mode) else "other"


def _describe(path: str, name: str, virtual: str) -> dict[str, Any] | None:
    try:
        st = os.lstat(path)
    except OSError:
        return None
    entry: dict[str, Any] = {"name": _readable(name), "path": virtual, "type": _entry_type(st), "size_bytes": st.st_size if stat.S_ISREG(st.st_mode) else None, "modified": _iso(st.st_mtime)}
    if stat.S_ISLNK(st.st_mode):
        with contextlib.suppress(OSError):
            entry["target"] = _readable(os.readlink(path))
    return entry


def _virtual(parts: list[str]) -> str:
    return "/" + "/".join(parts)


def op_tree(env: Env, params: dict[str, Any]) -> dict[str, Any]:
    parts = split_path(params.get("path", "/"))
    with open_point(env, params.get("point")) as point:
        path = real_path(point, parts)
        if point.names is not None and not parts:
            entries = [e for e in (_describe(os.path.join(point.root, n), n, "/" + n) for n in sorted(point.names)) if e]
            return {"point": point.summary(), "path": "/", "entries": entries, "total": len(entries), "truncated": False}
        st = _lstat(path)
        if not stat.S_ISDIR(st.st_mode):
            raise BladPliku("nie-katalog", "To nie jest katalog.")
        entries = []
        total = 0
        try:
            with os.scandir(path) as scan:
                for item in scan:
                    total += 1
                    if len(entries) < MAX_ENTRIES:
                        described = _describe(item.path, item.name, _virtual([*parts, item.name]))
                        if described:
                            entries.append(described)
        except OSError as error:
            raise eksplorator._odmowa_systemu(error, path) from error
        entries.sort(key=lambda e: (e["type"] != "directory", e["name"].casefold()))
        return {"point": point.summary(), "path": _virtual(parts), "entries": entries, "total": total, "truncated": total > len(entries)}


def detect_format(head: bytes, name: str = "") -> str | None:
    """Rodzaj pliku z jego początku: pomaga ocenić zawartość kopii bez otwierania jej w programie."""
    checks = ((b"PGDMP", "archiwum pg_dump (format własny, odczyt przez pg_restore)"), (b"\x28\xb5\x2f\xfd", "skompresowane zstd"), (b"\x1f\x8b", "skompresowane gzip"),
              (b"SQLite format 3\x00", "baza SQLite"), (b"PK\x03\x04", "archiwum zip"), (b"%PDF", "dokument PDF"), (b"REDIS", "zrzut Valkey/Redis (RDB)"))
    for prefix, label in checks:
        if head.startswith(prefix):
            return label
    if len(head) > 262 and head[257:262] == b"ustar":
        return "archiwum tar" + (" (migawka Qdrant)" if name.endswith(".snapshot") else "")
    if head.startswith(b"<?php"):
        return "plik PHP"
    return None


def sha256_file(path: str, deadline: float | None = None) -> str:
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as file:
            while chunk := file.read(HASH_CHUNK_B):
                digest.update(chunk)
                if deadline is not None and time.monotonic() > deadline:
                    raise BladPliku("limit-czasu", "Liczenie sumy kontrolnej trwa zbyt długo.")
    except OSError as error:
        raise eksplorator._odmowa_systemu(error, path) from error
    return digest.hexdigest()


def _file_in_point(point: Point, params: dict[str, Any]) -> tuple[list[str], str, os.stat_result]:
    parts = split_path(params.get("path"))
    if not parts:
        raise _bad_path("Wskaż plik w kopii.")
    path = real_path(point, parts)
    try:
        st = os.stat(path)
    except OSError as error:
        raise eksplorator._odmowa_systemu(error, path) from error
    if not stat.S_ISREG(st.st_mode):
        raise BladPliku("nie-plik", f"{_virtual(parts)} nie jest zwykłym plikiem.")
    return parts, path, st


def mask_secrets(lines: list[str], prefixes: str = "") -> tuple[list[str], int]:
    """Ukrywa wartości w wierszach wyglądających na hasła, sól, sekrety i tokeny (`'dbpassword' => '…'`, `KLUCZ_TOKEN=…`): kopia pliku z sekretami
    nie pokazuje ich na stronie. `prefixes` to znaki zaczynające wiersz różnicy (`+`, `-`, spacja), które zostają przed ukrytą wartością."""
    masked = 0
    result = []
    for line in lines:
        prefix, body = (line[0], line[1:]) if prefixes and line[:1] and line[0] in prefixes else ("", line)
        match = SECRET_LINE.match(body)
        if match and match.group(2):
            result.append(prefix + match.group(1) + MASK + match.group(3))
            masked += 1
        else:
            result.append(line)
    return result, masked


def op_preview(env: Env, params: dict[str, Any]) -> dict[str, Any]:
    with open_point(env, params.get("point")) as point:
        parts, path, st = _file_in_point(point, params)
        try:
            with open(path, "rb") as file:
                data = file.read(MAX_PREVIEW_B + 1)
        except OSError as error:
            raise eksplorator._odmowa_systemu(error, path) from error
        truncated = len(data) > MAX_PREVIEW_B
        data = data[:MAX_PREVIEW_B]
        result: dict[str, Any] = {"point": point.summary(), "path": _virtual(parts), "size_bytes": st.st_size, "modified": _iso(st.st_mtime), "truncated": truncated,
                                  "format": detect_format(data[:512], parts[-1]), "sha256": sha256_file(path) if st.st_size <= MAX_HASH_FILE_B else None}
        try:
            if b"\x00" in data[:8192]:
                raise UnicodeDecodeError("utf-8", b"", 0, 1, "bajt zerowy")
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError as error:
                if not truncated or error.start < len(data) - 4:
                    raise
                text = data[:error.start].decode("utf-8")
            shown, masked = mask_secrets(text.split("\n"))
            result.update(binary=False, content="\n".join(shown), masked=masked)
        except UnicodeDecodeError:
            result.update(binary=True, content=None)
        return result


def _read_text(path: str) -> list[str]:
    st = _lstat(path) if not os.path.exists(path) else os.stat(path)
    if not stat.S_ISREG(st.st_mode):
        raise BladPliku("nie-plik", f"{path} nie jest zwykłym plikiem.")
    if st.st_size > MAX_DIFF_FILE_B:
        raise BladPliku("za-duzy", "Plik jest za duży do porównania na stronie (limit 2 MiB).")
    with open(path, "rb") as file:
        data = file.read(MAX_DIFF_FILE_B + 1)
    if b"\x00" in data[:8192]:
        raise BladPliku("plik-binarny", "To nie jest plik tekstowy, więc porównanie wierszy jest niemożliwe (porównano sumy kontrolne).")
    try:
        return data.decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        raise BladPliku("plik-binarny", "To nie jest plik tekstowy, więc porównanie wierszy jest niemożliwe (porównano sumy kontrolne).") from error


def counterpart_path(env: Env, point: Point, parts: list[str], real: str, overrides: dict[str, Any] | None = None) -> str | None:
    """Gdzie na tym serwerze leży odpowiednik pliku z kopii: dla obrazu maszyny ta sama ścieżka, dla kopii plikowej — wskazana albo wynikająca ze źródła."""
    virtual = _virtual(parts)
    if overrides and isinstance(overrides.get(virtual), str) and overrides[virtual].startswith("/"):
        return eksplorator.sciezka(overrides[virtual])
    if point.kind == "image":
        resolved = os.path.join(os.path.realpath(os.path.dirname(real)), os.path.basename(real))
        return punkty_kopii.zywa_sciezka(env.places, resolved)
    if point.source is not None and len(parts) == 1:
        for pattern, target in point.source.counterparts:
            if re.fullmatch(pattern, parts[0]):
                return target
    return None


def op_compare(env: Env, params: dict[str, Any]) -> dict[str, Any]:
    with open_point(env, params.get("point")) as point:
        parts, path, st = _file_in_point(point, params)
        target = params.get("target")
        if target is not None:
            live = eksplorator.sciezka(target)
        else:
            live = counterpart_path(env, point, parts, path)
        if live is None:
            raise BladPliku("brak-celu", "Ta kopia nie ma odpowiednika na serwerze. Wskaż plik, z którym mam ją porównać.")
        if point.kind == "image" and env.places.zawiera_po_rozwinieciu(live):
            raise BladPliku("poza-punktem", "Obecną wersją nie może być wpis z tej samej kopii.")
        result: dict[str, Any] = {"point": point.summary(), "path": _virtual(parts), "target": live, "target_exists": True, "differs": None, "diff": "", "added": 0, "removed": 0,
                                  "truncated": False, "binary": False, "sha256_copy": sha256_file(path) if st.st_size <= MAX_HASH_FILE_B else None, "sha256_target": None}
        if not os.path.lexists(live):
            return {**result, "target_exists": False, "differs": True}
        try:
            live_st = os.stat(live)
        except OSError as error:
            raise eksplorator._odmowa_systemu(error, live) from error
        if not stat.S_ISREG(live_st.st_mode):
            raise BladPliku("nie-plik", f"{live} nie jest zwykłym plikiem.")
        result["sha256_target"] = sha256_file(live) if live_st.st_size <= MAX_HASH_FILE_B else None
        try:
            old, new = _read_text(path), _read_text(live)
        except BladPliku as error:
            if error.kod != "plik-binarny":
                raise
            return {**result, "binary": True, "differs": result["sha256_copy"] != result["sha256_target"]}
        lines = list(difflib.unified_diff(old, new, fromfile=f"kopia z {point.created}", tofile="obecny", lineterm="", n=3))
        body = lines[:MAX_DIFF_LINES]
        shown = body[:2] + mask_secrets(body[2:], "+- ")[0]
        masked = mask_secrets(body[2:], "+- ")[1]
        return {**result, "differs": bool(lines), "diff": "\n".join(shown), "truncated": len(lines) > MAX_DIFF_LINES, "masked": masked,
                "added": sum(1 for w in lines if w.startswith("+") and not w.startswith("+++")), "removed": sum(1 for w in lines if w.startswith("-") and not w.startswith("---"))}


# --- wyszukiwanie we wszystkich kopiach ------------------------------------------------------------------------------------------------------

def _matcher(pattern: str) -> Callable[[str], bool]:
    lowered = pattern.casefold()
    if any(c in pattern for c in "*?["):
        return lambda name: fnmatch.fnmatchcase(name.casefold(), lowered)
    return lambda name: lowered in name.casefold()


def _walk_matches(root: str, base_virtual: str, match: Callable[[str], bool], deadline: float, limit: int, top_skip: frozenset[str] = frozenset()) -> tuple[list[dict[str, Any]], int, bool]:
    found: list[dict[str, Any]] = []
    seen = 0
    for base, dirs, names in os.walk(root, followlinks=False):
        if base == root and top_skip:
            dirs[:] = [d for d in dirs if d not in top_skip]
        relative = os.path.relpath(base, root)
        prefix = [p for p in relative.split(os.sep) if p and p != "."]
        for name in [*dirs, *names]:
            seen += 1
            if match(name):
                entry = _describe(os.path.join(base, name), name, base_virtual.rstrip("/") + "/" + "/".join([*prefix, name]))
                if entry:
                    found.append(entry)
                    if len(found) >= limit:
                        return found, seen, True
            if seen % 500 == 0 and time.monotonic() > deadline:
                return found, seen, True
    return found, seen, False


def op_search(env: Env, params: dict[str, Any]) -> dict[str, Any]:
    pattern = params.get("pattern")
    if not isinstance(pattern, str) or len(pattern.strip()) < MIN_PATTERN_LENGTH or len(pattern) > 200:
        raise BladPliku("dane-niepoprawne", f"Wzór nazwy musi mieć co najmniej {MIN_PATTERN_LENGTH} znaki.")
    wanted = params.get("source")
    if wanted is not None and (not isinstance(wanted, str) or len(wanted) > 80):
        raise BladPliku("dane-niepoprawne", "Źródło kopii wskazuje jego identyfikator.")
    match = _matcher(pattern.strip())
    deadline = time.monotonic() + SEARCH_TIME_LIMIT_S
    results: list[dict[str, Any]] = []
    scanned_points = scanned_entries = 0
    skipped: list[dict[str, str]] = []
    truncated = False
    for source in env.sources:
        if wanted not in (None, source.id) or truncated:
            continue
        try:
            points = file_points(source)
        except BladPliku as error:
            skipped.append({"source": source.id, "message": error.komunikat})
            continue
        for item in points:
            if truncated:
                break
            scanned_points += 1
            with contextlib.suppress(BladPliku), open_point(env, item["id"]) as point:
                if point.names is not None:
                    hits = [e for e in (_describe(os.path.join(point.root, n), n, "/" + n) for n in sorted(point.names)) if e and match(e["name"])]
                    scanned_entries += len(point.names)
                    left = MAX_SEARCH_RESULTS - len(results)
                    hits, over = hits[:left], len(hits) > left
                else:
                    hits, seen, over = _walk_matches(point.root, "/", match, deadline, MAX_SEARCH_RESULTS - len(results))
                    scanned_entries += seen
                results += [{**h, "point": item["id"], "source": source.id, "created": item["created"]} for h in hits]
                truncated = over or len(results) >= MAX_SEARCH_RESULTS or time.monotonic() > deadline
    if wanted in (None, VEEAM_ID) and env.veeam is not None and not truncated:
        registry = _mounted_registry(env)
        try:
            image_points = veeam_points(env)
        except BladPliku as error:
            image_points = []
            skipped.append({"source": VEEAM_ID, "message": error.komunikat})
        closed = [p for p in image_points if not p["mounted"]]
        if registry is not None:
            with contextlib.suppress(BladPliku), open_point(env, f"{VEEAM_ID}:{registry['id']}") as point:
                hits, seen, over = _walk_matches(point.root, "/", match, deadline, MAX_SEARCH_RESULTS - len(results), PSEUDO_TOP_DIRS)
                scanned_points += 1
                scanned_entries += seen
                results += [{**h, "point": point.id, "source": VEEAM_ID, "created": point.created} for h in hits]
                truncated = truncated or over
        if closed:
            skipped.append({"source": VEEAM_ID, "message": f"Nie przeszukano {len(closed)} punktów obrazu maszyny, bo nie są otwarte (otwarty może być jeden naraz)."})
    results.sort(key=lambda r: (r["created"], r["path"]), reverse=True)
    return {"pattern": pattern.strip(), "results": results[:MAX_SEARCH_RESULTS], "scanned_points": scanned_points, "scanned_entries": scanned_entries,
            "truncated": truncated, "skipped": skipped, "fetched": _iso(env.now())}


# --- plan przywracania i przywracanie ------------------------------------------------------------------------------------------------------------

def tree_fingerprint(path: str, deadline: float | None = None) -> dict[str, Any]:
    """Odcisk pliku, dowiązania albo katalogu: liczba plików, bajty i SHA-256 (plik: treść; katalog: spis typów, nazw i sum plików)."""
    st = _lstat(path)
    if stat.S_ISREG(st.st_mode):
        return {"files": 1, "bytes": st.st_size, "sha256": sha256_file(path, deadline)}
    if stat.S_ISLNK(st.st_mode):
        return {"files": 0, "bytes": 0, "sha256": hashlib.sha256(b"l\0" + os.fsencode(os.readlink(path))).hexdigest()}
    lines: list[str] = []
    files = total = 0
    for base, dirs, names in os.walk(path, followlinks=False):
        relative = os.path.relpath(base, path)
        for name in dirs:
            full = os.path.join(base, name)
            rel = os.path.normpath(os.path.join(relative, name))
            lines.append(f"l\0{rel}\0{os.readlink(full)}" if os.path.islink(full) else f"d\0{rel}")
        for name in names:
            full = os.path.join(base, name)
            rel = os.path.normpath(os.path.join(relative, name))
            item = _lstat(full)
            if stat.S_ISLNK(item.st_mode):
                lines.append(f"l\0{rel}\0{os.readlink(full)}")
            elif stat.S_ISREG(item.st_mode):
                lines.append(f"f\0{rel}\0{sha256_file(full, deadline)}\0{item.st_size}")
                files += 1
                total += item.st_size
    lines.sort()
    return {"files": files, "bytes": total, "sha256": hashlib.sha256("\n".join(lines).encode("utf-8", "surrogateescape")).hexdigest()}


def _forbidden_target(env: Env, directory: str) -> None:
    resolved = os.path.realpath(directory)
    if env.places.zawiera_po_rozwinieciu(directory) or env.places.zawiera_po_rozwinieciu(resolved):
        raise BladPliku("kopia-tylko-odczyt", "Punkt kopii jest tylko do odczytu, więc nie można w nim zapisywać.")
    for source in env.sources:
        if _under(resolved, os.path.realpath(source.directory)):
            raise BladPliku("kopia-tylko-odczyt", f"Katalog kopii „{source.name}” jest tylko do odczytu. Wskaż inny katalog docelowy.")


def _existing_ancestor(path: str) -> str:
    while path != "/" and not os.path.isdir(path):
        path = os.path.dirname(path)
    return path


def _entry_info(path: str) -> dict[str, Any] | None:
    try:
        st = os.lstat(path)
    except OSError:
        return None
    return {"path": path, "type": _entry_type(st), "size_bytes": st.st_size if stat.S_ISREG(st.st_mode) else None, "modified": _iso(st.st_mtime)}


def _validate_request(params: dict[str, Any]) -> tuple[list[str], str, str | None, dict[str, Any]]:
    paths = params.get("paths")
    if not isinstance(paths, list) or not paths or not all(isinstance(p, str) for p in paths):
        raise BladPliku("dane-niepoprawne", "Wskaż co najmniej jeden plik albo katalog z kopii (paths).")
    if len(paths) > MAX_ITEMS:
        raise BladPliku("limit-wpisow", f"Naraz można przywrócić najwyżej {MAX_ITEMS} wpisów.")
    mode = params.get("mode", "obok")
    if mode not in MODES:
        raise BladPliku("dane-niepoprawne", "Tryb przywracania to „obok” albo „na-miejsce”.")
    directory = params.get("directory")
    if directory is not None and (not isinstance(directory, str) or not directory.startswith("/")):
        raise BladPliku("dane-niepoprawne", "Katalog docelowy musi być ścieżką bezwzględną.")
    if directory is not None and mode == "na-miejsce":
        raise BladPliku("dane-niepoprawne", "Przy przywracaniu na miejsce katalog docelowy wynika z dawnego miejsca pliku; wybierz tryb „obok”, żeby podać inny katalog.")
    targets = params.get("targets") or {}
    if not isinstance(targets, dict) or len(targets) > MAX_ITEMS:
        raise BladPliku("dane-niepoprawne", "Odpowiedniki plików (targets) to obiekt: ścieżka w kopii → ścieżka na serwerze.")
    return list(dict.fromkeys(paths)), mode, directory, targets


def _free_name(directory: str, name: str) -> str:
    """Pierwsza wolna nazwa w katalogu: `<nazwa>`, potem `<nazwa>-2`, `-3` … (kolejne przywrócenie z tej samej kopii nie nadpisuje poprzedniego)."""
    candidate = name
    for number in range(2, 1000):
        if not os.path.lexists(os.path.join(directory, candidate)):
            return candidate
        candidate = f"{name}-{number}"
    return candidate


def _plan_item(env: Env, point: Point, virtual: str, mode: str, directory: str | None, targets: dict[str, Any]) -> dict[str, Any]:
    parts = split_path(virtual)
    if not parts:
        raise _bad_path("Wskaż plik albo katalog w kopii; całej kopii nie da się przywrócić ze strony.")
    if point.kind == "image" and len(parts) == 1:
        raise BladPliku("caly-wolumin", "Całego woluminu ani katalogu najwyższego poziomu nie da się przywrócić ze strony. Wybierz plik albo katalog w środku.")
    source_path = real_path(point, parts, follow=False)
    st = _lstat(source_path)
    is_dir = stat.S_ISDIR(st.st_mode)
    live = counterpart_path(env, point, parts, source_path, targets)
    if mode == "na-miejsce":
        if live is None:
            raise BladPliku("brak-celu", f"Dla {_virtual(parts)} nie wiadomo, gdzie jest odpowiednik na serwerze. Przywróć obok albo wskaż miejsce.")
        target_dir, name, replace = os.path.dirname(live), os.path.basename(live), True
    else:
        default_dir = directory or (os.path.dirname(live) if live and point.kind == "image" else str(env.restore_dir / (point.source.id if point.source else VEEAM_ID)))
        target_dir, name, replace = default_dir, f"{parts[-1]}{RESTORE_SUFFIX}{point.date}", False
        name = _free_name(target_dir, name)
    target_dir = eksplorator.sciezka(target_dir)
    _forbidden_target(env, target_dir)
    creates = not os.path.isdir(target_dir)
    if creates and not (directory is None and target_dir.startswith(str(env.restore_dir))):
        raise BladPliku("nie-ma", f"Nie ma katalogu {target_dir}. Wskaż istniejący katalog.")
    target_path = os.path.join(os.path.realpath(target_dir) if not creates else target_dir, name)
    existing = _entry_info(target_path)
    do_trash = None
    if existing is not None and replace:
        do_trash = env.trash.program is not None and os.access(env.trash.program, os.X_OK) and env.trash.do_kosza(target_path)
        if not do_trash:
            raise BladPliku("bez-kosza", f"{target_path} nie trafiłby do kosza, więc nie zostanie zastąpiony. Przywróć obok.")
    size, count = (_tree_size(source_path) if is_dir else (st.st_size, 1))
    critical = punkty_kopii.rodzaj_krytyczny(target_path, is_dir) if replace else None
    notes = []
    if stat.S_ISREG(st.st_mode) and st.st_mode & punkty_kopii.BITY_SPECJALNE:
        notes.append("Bity SUID i SGID tego pliku nie zostaną przywrócone.")
    if not replace and existing is not None:
        notes.append("W tym miejscu jest już wpis o tej nazwie, więc kopia dostanie nazwę z dopiskiem czasu.")
    return {"path": _virtual(parts), "name": _readable(parts[-1]), "type": _entry_type(st), "size_bytes": size, "files": count, "source_path": source_path, "counterpart": live,
            "target_directory": target_dir, "target_name": name, "target": target_path, "replace": replace, "existing": existing, "to_trash": do_trash, "creates_directory": creates,
            "critical": critical, "critical_entry": bool(replace and eksplorator.sciezka_krytyczna(target_path)), "notes": notes}


def op_restore_plan(env: Env, params: dict[str, Any]) -> dict[str, Any]:
    paths, mode, directory, targets = _validate_request(params)
    with open_point(env, params.get("point")) as point:
        items = [_plan_item(env, point, p, mode, directory, targets) for p in paths]
        targets_list = [i["target"] for i in items]
        duplicates = sorted({t for t in targets_list if targets_list.count(t) > 1})
        if duplicates:
            raise BladPliku("dane-niepoprawne", f"Dwa wpisy miałyby trafić w to samo miejsce ({duplicates[0]}). Wybierz je osobno.")
        total = sum(i["size_bytes"] or 0 for i in items)
        needed: dict[int, list[int]] = {}
        for item in items:
            ancestor = _existing_ancestor(item["target_directory"])
            entry = needed.setdefault(os.stat(ancestor).st_dev, [shutil.disk_usage(ancestor).free, 0])
            entry[1] += item["size_bytes"] or 0
        if any(required * 1.05 > free for free, required in needed.values()):
            raise BladPliku("brak-miejsca", "W miejscu docelowym nie ma dość wolnego miejsca na przywracane dane.")
        return {"point": {**point.summary(), "date": point.date}, "mode": mode, "items": items, "total_bytes": total, "needs_password": any(i["critical"] or i["critical_entry"] for i in items),
                "restore_directory": str(env.restore_dir), "fetched": _iso(env.now())}


def op_restore(env: Env, params: dict[str, Any]) -> dict[str, Any]:
    paths, mode, directory, targets = _validate_request(params)
    with open_point(env, params.get("point")) as point:
        items = [_plan_item(env, point, p, mode, directory, targets) for p in paths]
        deadline = time.monotonic() + VERIFY_TIME_LIMIT_S
        results = []
        for item in items:
            results.append(_restore_item(env, item, deadline))
        ok = all(r["status"] == "przywrocono" for r in results)
        return {"status": "przywrocono" if ok else ("czesciowo" if any(r["status"] == "przywrocono" for r in results) else "blad"), "mode": mode,
                "point": {**point.summary(), "date": point.date}, "results": results, "finished": _iso(env.now())}


def _restore_item(env: Env, item: dict[str, Any], deadline: float) -> dict[str, Any]:
    result: dict[str, Any] = {"path": item["path"], "target": item["target"], "status": "blad", "replaced": False, "message": None, "checksum": None}
    try:
        if item["creates_directory"]:
            os.makedirs(item["target_directory"], mode=0o700, exist_ok=True)
        task = {"sciezka": item["source_path"], "katalog": item["target_directory"], "nazwa": item["target_name"], "konflikt": "zamien" if item["replace"] else "nowa-nazwa"}
        copied = kopiowanie.kopiuj(task, env.trash, env.trash_roots)
        result["target"] = copied.get("cel", item["target"])
        result["replaced"] = bool(copied.get("zastapiono"))
        source = tree_fingerprint(item["source_path"], deadline)
        copy = tree_fingerprint(result["target"], deadline)
        same = source["sha256"] == copy["sha256"] and source["files"] == copy["files"] and source["bytes"] == copy["bytes"]
        result["checksum"] = {"sha256_source": source["sha256"], "sha256_copy": copy["sha256"], "files": copy["files"], "bytes": copy["bytes"], "match": same}
        if not same:
            result["message"] = "Suma kontrolna przywróconej kopii różni się od sumy źródła."
            result["status"] = "suma-niezgodna"
            return result
        result["status"] = "przywrocono"
    except BladPliku as error:
        result["message"] = error.komunikat
        result["status"] = "blad" if error.kod != "limit-czasu" else "niezweryfikowano"
        result["code"] = error.kod
    return result


def history_entries(actions: list[dict[str, Any]], server: str, limit: int = MAX_HISTORY_ENTRIES) -> list[dict[str, Any]]:
    """Historia przywracań z dziennika akcji (od najnowszej): wykonania i odmowy akcji `przywroc-z-kopii` dla serwera; samo przygotowanie nie jest wpisem historii."""
    entries = []
    for action in actions:
        if action.get("akcja") != RESTORE_ACTION or action.get("serwer") != server or action.get("zdarzenie") != "wykonanie":
            continue
        target = action.get("cel") if isinstance(action.get("cel"), dict) else {}
        paths = target.get("paths") if isinstance(target.get("paths"), list) else []
        entries.append({"time": action.get("czas"), "result": action.get("wynik"), "message": action.get("komunikat"), "point": target.get("point"), "mode": target.get("mode"),
                        "paths": [p for p in paths if isinstance(p, str)][:20], "count": len(paths), "directory": target.get("directory")})
        if len(entries) >= limit:
            break
    return entries


_HANDLERS: dict[str, Callable[[Env, dict[str, Any]], dict[str, Any]]] = {
    "kopie-zrodla": op_sources, "kopie-punkty": op_points, "kopie-drzewo": op_tree, "kopie-podglad": op_preview, "kopie-porownaj": op_compare,
    "kopie-szukaj": op_search, "kopie-przywroc-plan": op_restore_plan, "kopie-przywroc": op_restore,
}


def wykonawca(dalej: Callable[..., dict[str, Any] | None], ustawienia: Ustawienia) -> Callable[..., dict[str, Any] | None]:
    """Obsługa operacji `kopie-*`; pozostałe operacje eksploratora idą dalej bez zmian."""

    def wykonaj(operacja: str, parametry: Any, zasady: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
        if operacja not in _HANDLERS:
            return dalej(operacja, parametry, zasady, wejscie, wyjscie)
        if not isinstance(parametry, dict):
            raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
        return _HANDLERS[operacja](Env.from_settings(ustawienia, zasady), parametry)

    return wykonaj
