# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Ustawienia modułu „Platformy” (pole `platforms` w settings.json): przypisanie składników do platform firmy i progi oceny.

Domyślne wykrycie platform leży w kodzie (`platforms_catalog`): nazwy usług systemd, kontenerów i hostów z konfiguracji Caddy, projekty z katalogu
`danaco-projects`. To pole tylko poprawia wykrycie, nigdy go nie zastępuje — bez pola `platforms` moduł działa na wartościach domyślnych.

  {"platforms": {
     "enabled": true,
     "tls_warning_days": 14, "tls_critical_days": 3,
     "disabled": ["lynx"],                                          # platformy ukryte
     "definitions": [                                               # nowa platforma albo zmiana pól platformy domyślnej (po `id`)
        {"id": "lex", "hosts": ["danaco-lex.pl", "*.danaco-lex.pl"], "units": ["danaco-lex-*"], "databases": [{"id": "pg", "name": "PostgreSQL", "kind": "postgresql", "unit": "danaco-postgresql-18.service"}]}],
     "assignments": {"units": {"danaco-foo.service": "lex"}, "containers": {"foo-*": "lex"}, "hosts": {"foo.example.pl": "lex"}},
     "database_paths": {"danaco-postgresql-18.service": "/ścieżka/do/katalogu/danych"},   # tylko pomiar rozmiaru katalogu (odczyt metadanych)
     "database_size_ttl_s": 1800,
     "services": [{"id": "mcp", "name": "MCP", "kind": "mcp", "targets": ["https:mcp.danaco-core.pl"]}],   # usługi firmy: nowa albo zmiana domyślnej
     "disabled_services": ["hub"]}}

Pola nieznane są odrzucane (literówka nie może po cichu wyłączyć wykrycia). Wartości to wzorce glob (`fnmatch`), ścieżki bezwzględne i identyfikatory.
"""

import re
from dataclasses import dataclass, field
from typing import Any

ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SERVER_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,40}$")
HOST_PATTERN = re.compile(r"^[a-z0-9*?][a-z0-9.*?-]{0,252}$")
UNIT_PATTERN = re.compile(r"^[A-Za-z0-9:_.@*?\[\]-]{1,256}$")
CONTAINER_PATTERN = re.compile(r"^[A-Za-z0-9_.*?-]{1,128}$")
PROJECT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
TARGET_PATTERN = re.compile(r"^(?:https|poczta|tcp):[A-Za-z0-9_.*?:/-]{1,300}$")
MAX_TEXT = 300
MAX_ITEMS = 200
DATABASE_KINDS = ("postgresql", "redis", "valkey", "qdrant", "minio", "mariadb", "mysql", "mongodb", "sqlite", "d1", "mail-store", "other")
SERVICE_KINDS = ("mcp", "api", "mail", "worker", "app", "cloud", "tool")
PLATFORM_FIELDS = {"id", "name", "description", "servers", "projects", "units", "containers", "hosts", "databases", "release_projects", "version_files", "visits_host", "project_link"}
DATABASE_FIELDS = {"id", "name", "kind", "unit", "container", "path", "target"}
SERVICE_FIELDS = {"id", "name", "kind", "platform", "description", "address", "protocol", "targets", "units", "expectation"}
ASSIGNMENT_KINDS = ("units", "containers", "hosts")
SETTINGS_FIELDS = {
    "enabled", "tls_warning_days", "tls_critical_days", "disabled", "definitions", "assignments", "database_paths", "database_size_ttl_s", "services", "disabled_services",
}


class PlatformsSettingsError(Exception):
    """Pole `platforms` w ustawieniach jest niepoprawne; komunikat jest po polsku."""


def _error(path: str, description: str) -> PlatformsSettingsError:
    return PlatformsSettingsError(f"Ustawienia: pole „platforms.{path}” {description}" if path else f"Ustawienia: pole „platforms” {description}")


@dataclass(frozen=True)
class DatabaseDef:
    """Baza danych platformy: usługa systemd, kontener albo baza zewnętrzna (`target` to cel sprawdzania stron, np. zdrowie workera z bazą D1).

    `path` to katalog danych, którego rozmiar program mierzy (odczyt metadanych plików, bez logowania do bazy)."""

    id: str
    name: str
    kind: str = "other"
    unit: str | None = None
    container: str | None = None
    path: str | None = None
    target: str | None = None


@dataclass(frozen=True)
class PlatformDef:
    """Platforma firmy: do niej przypisuje się usługi systemd, kontenery, hosty (domeny) i bazy. Wzorce to glob (`fnmatch`), kolejność platform w katalogu rozstrzyga spór."""

    id: str
    name: str
    description: str = ""
    servers: tuple[str, ...] = ()
    projects: tuple[str, ...] = ()
    units: tuple[str, ...] = ()
    containers: tuple[str, ...] = ()
    hosts: tuple[str, ...] = ()
    databases: tuple[DatabaseDef, ...] = ()
    release_projects: tuple[str, ...] = ()
    version_files: tuple[str, ...] = ()
    visits_host: str | None = None
    project_link: str | None = None


@dataclass(frozen=True)
class ServiceDef:
    """Usługa firmy widoczna z zewnątrz (MCP, API, poczta, worker Cloudflare): metadane bez sekretów i cele sprawdzania stron, z których liczy się dostępność i certyfikat."""

    id: str
    name: str
    kind: str = "api"
    platform: str | None = None
    description: str = ""
    address: str = ""
    protocol: str = "HTTPS"
    targets: tuple[str, ...] = ()
    units: tuple[str, ...] = ()
    expectation: str | None = None


@dataclass(frozen=True)
class Assignments:
    """Jawne przypisania (wzorzec → identyfikator platformy); mają pierwszeństwo przed wykryciem w kodzie."""

    units: tuple[tuple[str, str], ...] = ()
    containers: tuple[tuple[str, str], ...] = ()
    hosts: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Patch:
    """Zmiana albo dodanie elementu katalogu: tylko pola podane w ustawieniach (reszta zostaje z wartości domyślnych)."""

    id: str
    fields: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PlatformsSettings:
    enabled: bool = True
    tls_warning_days: int = 14
    tls_critical_days: int = 3
    disabled: tuple[str, ...] = ()
    definitions: tuple[Patch, ...] = ()
    assignments: Assignments = field(default_factory=Assignments)
    database_paths: dict[str, str] = field(default_factory=dict)
    database_size_ttl_s: int = 1800
    services: tuple[Patch, ...] = ()
    disabled_services: tuple[str, ...] = ()


def _text(data: dict[str, Any], key: str, path: str, maximum: int = MAX_TEXT) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise _error(f"{path}.{key}", f"musi być niepustym tekstem (do {maximum} znaków, bez znaków sterujących)")
    return value.strip()


def _optional_text(data: dict[str, Any], key: str, path: str, maximum: int = MAX_TEXT) -> str | None:
    return None if data.get(key) is None else _text(data, key, path, maximum)


def _pattern_list(data: dict[str, Any], key: str, path: str, pattern: re.Pattern[str], what: str, lower: bool = False) -> tuple[str, ...]:
    value = data.get(key)
    if not isinstance(value, list) or len(value) > MAX_ITEMS or not all(isinstance(x, str) and pattern.match(x.strip().lower() if lower else x.strip()) for x in value):
        raise _error(f"{path}.{key}", f"musi być listą wzorców: {what}")
    return tuple((x.strip().lower() if lower else x.strip()) for x in value)


def _absolute_path(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.startswith("/") or len(value) > 4096 or any(ord(c) < 32 for c in value) or ".." in value.split("/"):
        raise _error(path, "musi być ścieżką bezwzględną bez „..”")
    return value


def _positive_int(data: dict[str, Any], key: str, default: int, minimum: int, maximum: int) -> int:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise _error(key, f"musi być liczbą całkowitą od {minimum} do {maximum}")
    return value


def _database(data: Any, path: str) -> DatabaseDef:
    if not isinstance(data, dict) or set(data) - DATABASE_FIELDS:
        raise _error(path, f"musi być obiektem z polami spośród: {', '.join(sorted(DATABASE_FIELDS))}")
    identifier = _text(data, "id", path, 60)
    if not ID_PATTERN.match(identifier):
        raise _error(f"{path}.id", "musi być identyfikatorem małymi literami, cyframi i myślnikami")
    kind = data.get("kind", "other")
    if kind not in DATABASE_KINDS:
        raise _error(f"{path}.kind", f"musi być jednym z: {', '.join(DATABASE_KINDS)}")
    unit, container, target = (_optional_text(data, k, path, 300) for k in ("unit", "container", "target"))
    if unit is not None and not UNIT_PATTERN.match(unit):
        raise _error(f"{path}.unit", "musi być nazwą jednostki systemd")
    if container is not None and not CONTAINER_PATTERN.match(container):
        raise _error(f"{path}.container", "musi być nazwą kontenera")
    if target is not None and not TARGET_PATTERN.match(target):
        raise _error(f"{path}.target", "musi być identyfikatorem celu sprawdzania stron (https:host, poczta:host:port)")
    if sum(x is not None for x in (unit, container, target)) != 1:
        raise _error(path, "musi wskazywać dokładnie jedno źródło stanu: unit, container albo target")
    return DatabaseDef(
        id=identifier, name=_text(data, "name", path, 100) if "name" in data else identifier, kind=kind, unit=unit, container=container, target=target,
        path=_absolute_path(data["path"], f"{path}.path") if data.get("path") is not None else None,
    )


def _platform_fields(data: dict[str, Any], path: str) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if "name" in data:
        fields["name"] = _text(data, "name", path, 80)
    if "description" in data:
        fields["description"] = _text(data, "description", path, 400)
    if "servers" in data:
        fields["servers"] = _pattern_list(data, "servers", path, SERVER_PATTERN, "nazw serwerów")
    for key in ("projects", "release_projects"):
        if key in data:
            fields[key] = _pattern_list(data, key, path, PROJECT_PATTERN, "nazw katalogów projektów")
    if "units" in data:
        fields["units"] = _pattern_list(data, "units", path, UNIT_PATTERN, "nazw jednostek systemd (glob)")
    if "containers" in data:
        fields["containers"] = _pattern_list(data, "containers", path, CONTAINER_PATTERN, "nazw kontenerów (glob)")
    if "hosts" in data:
        fields["hosts"] = _pattern_list(data, "hosts", path, HOST_PATTERN, "hostów (glob, małe litery)", lower=True)
    if "version_files" in data:
        value = data["version_files"]
        if not isinstance(value, list) or len(value) > 20:
            raise _error(f"{path}.version_files", "musi być listą ścieżek bezwzględnych")
        fields["version_files"] = tuple(_absolute_path(x, f"{path}.version_files") for x in value)
    for key in ("visits_host", "project_link"):
        if key in data:
            fields[key] = _optional_text(data, key, path, 120)
    if "databases" in data:
        value = data["databases"]
        if not isinstance(value, list) or len(value) > 50:
            raise _error(f"{path}.databases", "musi być listą baz danych")
        databases = tuple(_database(x, f"{path}.databases[{i}]") for i, x in enumerate(value))
        if len({d.id for d in databases}) != len(databases):
            raise _error(f"{path}.databases", "zawiera dwie bazy o tym samym id")
        fields["databases"] = databases
    return fields


def _service_fields(data: dict[str, Any], path: str) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if "name" in data:
        fields["name"] = _text(data, "name", path, 80)
    if "kind" in data:
        if data["kind"] not in SERVICE_KINDS:
            raise _error(f"{path}.kind", f"musi być jednym z: {', '.join(SERVICE_KINDS)}")
        fields["kind"] = data["kind"]
    for key, maximum in (("description", 400), ("address", 200), ("protocol", 30), ("expectation", 200)):
        if key in data:
            fields[key] = _text(data, key, path, maximum) if key != "expectation" else _optional_text(data, key, path, maximum)
    if "platform" in data:
        platform = data["platform"]
        if platform is not None and (not isinstance(platform, str) or not ID_PATTERN.match(platform)):
            raise _error(f"{path}.platform", "musi być identyfikatorem platformy albo null")
        fields["platform"] = platform
    if "targets" in data:
        fields["targets"] = _pattern_list(data, "targets", path, TARGET_PATTERN, "celów sprawdzania stron (https:host/ścieżka, poczta:host:*)")
    if "units" in data:
        fields["units"] = _pattern_list(data, "units", path, UNIT_PATTERN, "nazw jednostek systemd (glob)")
    return fields


def _patches(data: Any, key: str, allowed: set[str], builder: Any) -> tuple[Patch, ...]:
    if data is None:
        return ()
    if not isinstance(data, list) or len(data) > MAX_ITEMS:
        raise _error(key, "musi być listą obiektów")
    patches: list[Patch] = []
    for index, item in enumerate(data):
        path = f"{key}[{index}]"
        if not isinstance(item, dict) or set(item) - allowed:
            raise _error(path, f"musi być obiektem z polami spośród: {', '.join(sorted(allowed))}")
        identifier = _text(item, "id", path, 60)
        if not ID_PATTERN.match(identifier):
            raise _error(f"{path}.id", "musi być identyfikatorem małymi literami, cyframi i myślnikami")
        if any(p.id == identifier for p in patches):
            raise _error(path, f"powtarza id „{identifier}”")
        patches.append(Patch(identifier, builder(item, path)))
    return tuple(patches)


def _assignments(data: Any) -> Assignments:
    if data is None:
        return Assignments()
    if not isinstance(data, dict) or set(data) - set(ASSIGNMENT_KINDS):
        raise _error("assignments", f"musi być obiektem z polami: {', '.join(ASSIGNMENT_KINDS)}")
    patterns = {"units": UNIT_PATTERN, "containers": CONTAINER_PATTERN, "hosts": HOST_PATTERN}
    result: dict[str, tuple[tuple[str, str], ...]] = {}
    for kind in ASSIGNMENT_KINDS:
        mapping = data.get(kind, {})
        if not isinstance(mapping, dict) or len(mapping) > MAX_ITEMS:
            raise _error(f"assignments.{kind}", "musi być obiektem: wzorzec → identyfikator platformy")
        pairs = []
        for pattern, platform in mapping.items():
            key = pattern.strip().lower() if kind == "hosts" else pattern.strip()
            if not patterns[kind].match(key) or not isinstance(platform, str) or not ID_PATTERN.match(platform):
                raise _error(f"assignments.{kind}", f"zawiera niepoprawny wpis „{pattern}”")
            pairs.append((key, platform))
        result[kind] = tuple(pairs)
    return Assignments(**result)


def _database_paths(data: Any) -> dict[str, str]:
    if data is None:
        return {}
    if not isinstance(data, dict) or len(data) > MAX_ITEMS or not all(isinstance(k, str) and 0 < len(k) <= 256 for k in data):
        raise _error("database_paths", "musi być obiektem: nazwa usługi albo kontenera → ścieżka katalogu danych")
    return {k: _absolute_path(v, f"database_paths.{k}") for k, v in data.items()}


def _id_list(data: Any, key: str) -> tuple[str, ...]:
    if data is None:
        return ()
    if not isinstance(data, list) or len(data) > MAX_ITEMS or not all(isinstance(x, str) and ID_PATTERN.match(x) for x in data):
        raise _error(key, "musi być listą identyfikatorów")
    return tuple(data)


def from_dict(data: Any) -> PlatformsSettings:
    """Ustawienia z pola `platforms`; `None` (brak pola) daje wartości domyślne."""
    if data is None:
        return PlatformsSettings()
    if not isinstance(data, dict) or set(data) - SETTINGS_FIELDS:
        raise _error("", f"musi być obiektem z polami spośród: {', '.join(sorted(SETTINGS_FIELDS))}")
    if not isinstance(data.get("enabled", True), bool):
        raise _error("enabled", "musi być wartością true albo false")
    warning = _positive_int(data, "tls_warning_days", 14, 1, 365)
    critical = _positive_int(data, "tls_critical_days", 3, 0, 365)
    if critical >= warning:
        raise _error("tls_critical_days", "musi być mniejsze niż tls_warning_days")
    return PlatformsSettings(
        enabled=data.get("enabled", True), tls_warning_days=warning, tls_critical_days=critical, disabled=_id_list(data.get("disabled"), "disabled"),
        definitions=_patches(data.get("definitions"), "definitions", PLATFORM_FIELDS, _platform_fields),
        assignments=_assignments(data.get("assignments")), database_paths=_database_paths(data.get("database_paths")),
        database_size_ttl_s=_positive_int(data, "database_size_ttl_s", 1800, 60, 86400),
        services=_patches(data.get("services"), "services", SERVICE_FIELDS, _service_fields), disabled_services=_id_list(data.get("disabled_services"), "disabled_services"),
    )
