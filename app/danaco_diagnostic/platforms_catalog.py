# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Katalog platform firmy i usług publicznych: domyślne wykrycie w kodzie oraz rozpoznanie, do której platformy należy usługa, kontener, host albo cel sprawdzania.

Lista platform wynika z projektów w `danaco-projects`, konfiguracji Caddy (`danaco-server-config/services/caddy/*/sites`), nazw usług systemd i celów modułu „Strony”.
Kolejność platform w katalogu jest kolejnością rozstrzygania sporu o składnik (pierwsza pasująca wygrywa), więc platformy o węższych wzorcach stoją przed szerszymi
(np. hosty `*.danaco-nexus.pl` przed hostami poczty `mail.*`). Jawne przypisania z ustawień (`platforms.assignments`) mają pierwszeństwo przed wszystkim.
"""

import dataclasses
import fnmatch
from dataclasses import dataclass
from typing import Any

from .service_descriptions import WZOR_KATALOGU_PROJEKTU
from .platforms_settings import Assignments, DatabaseDef, PlatformDef, PlatformsSettings, ServiceDef

SERVER = "danaco-server"
NEXUS = "danaco-nexus"
LEX_DATA = "/danaco-server/danaco-projects/danaco-lex"
TOO_DATA = "/danaco-server/danaco-projects/danaco-too/environments/production/databases/postgresql-18/too"
DOCKER_VOLUMES = "/danaco-server/danaco-cache/containers/docker/volumes"

# Rodzaj bazy z nazwy usługi albo obrazu kontenera (pierwsze pasujące słowo).
DATABASE_WORDS = (
    ("postgres", "postgresql"), ("valkey", "valkey"), ("redis", "redis"), ("qdrant", "qdrant"), ("mariadb", "mariadb"), ("mysql", "mysql"), ("mongo", "mongodb"), ("minio", "minio"),
)
# Jednostki o nazwie bazy, które bazami nie są (sprzątanie, powiadomienia, kopie).
NOT_DATABASE_UNIT_WORDS = ("cleanup", "notify", "backup", "dump", "retention", "report", "check", "ci-", "-ci")

# Domyślne katalogi danych baz w kontenerach (pomiar rozmiaru; odczyt metadanych plików). Ustawienia dopisują i zmieniają je w `platforms.database_paths`.
DEFAULT_DATABASE_PATHS = {
    "danaco-group-cloud-db-1": f"{DOCKER_VOLUMES}/danaco-group_cloud_db/_data",
    "danaco-group-cloud-redis-1": f"{DOCKER_VOLUMES}/danaco-group_cloud_redis/_data",
    "danaco-aio-postgres-1": f"{DOCKER_VOLUMES}/danaco-aio_aio_pg/_data",
    "danaco-aio-redis-1": f"{DOCKER_VOLUMES}/danaco-aio_aio_redis/_data",
    "danaco-aio-minio-1": f"{DOCKER_VOLUMES}/danaco-aio_aio_minio/_data",
    "danaco-core-cloud-db-1": f"{DOCKER_VOLUMES}/danaco-core_cloud_db/_data",
    "danaco-core-cloud-redis-1": f"{DOCKER_VOLUMES}/danaco-core_cloud_redis/_data",
}

DEFAULT_PLATFORMS: tuple[PlatformDef, ...] = (
    PlatformDef(
        id="nexus-2", name="Danaco Nexus 2.0", description="Nowa wersja Danaco Nexus w budowie: usługi i środowiska testowe na serwerze danaco-nexus.",
        servers=(NEXUS,), projects=("danaco-nexus-2.0",), units=("danaco-nexus-2-*", "danaco-nexus-build-safeguard*"), containers=("danaco-nexus-2-*", "nexus-2-*"),
        release_projects=("danaco-nexus-2.0",), project_link="danaco-nexus-2.0",
    ),
    PlatformDef(
        id="nexus-1", name="Danaco Nexus 1.0", description="Danaco Nexus: aplikacja, konta, poczta Nexus One i strona danaco-nexus.pl na serwerze danaco-nexus.",
        servers=(NEXUS,), projects=("danaco-nexus-1.0",), units=("danaco-nexus-*", "nexus-one@*"), containers=("danaco-nexus-*", "nexus-*"),
        hosts=("danaco-nexus.pl", "*.danaco-nexus.pl", "nexus.mail.pl", "*.nexus.mail.pl"), release_projects=("danaco-nexus-1.0",), visits_host="danaco-nexus.pl",
        project_link="danaco-nexus-1.0",
    ),
    PlatformDef(
        id="mail", name="Danaco Mail", description="Poczta firmy: serwer Stalwart i poczta w przeglądarce dla danaco-group.pl i danaco-core.pl oraz autokonfiguracja i MTA-STS wszystkich domen.",
        servers=(SERVER,), projects=("danaco-mail",), units=("danaco-mail*", "danaco-core-mail*", "stalwart*"), hosts=("mail.*", "mta-sts.*", "autoconfig.*", "autodiscover.*"),
        databases=(DatabaseDef("stalwart", "Magazyn poczty (Stalwart)", "mail-store", unit="danaco-mail-server.service", path="/danaco-server/danaco-mail/server"),),
        release_projects=("danaco-mail",), project_link="danaco-mail",
    ),
    PlatformDef(
        id="e-kancelaria", name="e-kancelaria.app", description="Aplikacja e-kancelaria.app: strona, usługi analiz, generator PDF, proxy przepisów i instytucji oraz worker Cloudflare z bazą D1.",
        servers=(SERVER,), projects=("danaco-e-kancelaria",), units=("e-kancelaria*", "danaco-e-kancelaria-*", "danaco-kancelaria-*", "ekancelaria-*"),
        hosts=("e-kancelaria.app", "*.e-kancelaria.app", "e-kancelaria.online", "*.e-kancelaria.online"),
        databases=(DatabaseDef("d1", "Baza D1 workera (Cloudflare)", "d1", target="https:api.e-kancelaria.app/health"),),
        release_projects=("danaco-e-kancelaria",), visits_host="e-kancelaria.app", project_link="danaco-e-kancelaria",
    ),
    PlatformDef(
        id="lex-institutions", name="Danaco Lex Instytucje", description="Repozytorium instytucji dla Danaco Lex: API, wyszukiwarka i aktualizacje danych instytucji.",
        servers=(SERVER,), projects=("danaco-lex-instytucje",), units=("danaco-instytucje-*",), release_projects=("danaco-lex-instytucje",), project_link="danaco-lex-instytucje",
    ),
    PlatformDef(
        id="lex", name="Danaco Lex", description="Danaco Lex (danaco-lex.pl): witryna, API, wyszukiwarka, asystent, konta i bazy wiedzy prawnej (PostgreSQL, Qdrant).",
        servers=(SERVER,), projects=("danaco-lex",), units=("danaco-lex-*", "danaco-postgresql-*"), containers=("qdrant",), hosts=("danaco-lex.pl", "*.danaco-lex.pl"),
        databases=(
            DatabaseDef("postgresql", "PostgreSQL (klaster lex)", "postgresql", unit="danaco-postgresql-18.service",
                        path=f"{LEX_DATA}/environments/production/databases/postgresql-18/lex"),
            DatabaseDef("qdrant", "Qdrant (wiedza prawna)", "qdrant", container="qdrant", path=f"{LEX_DATA}/bazy-danych/qdrant/storage"),
        ),
        release_projects=("danaco-lex",), visits_host="danaco-lex.pl", project_link="danaco-lex",
    ),
    PlatformDef(
        id="pilot", name="Danaco Pilot", description="Pilot: hub (hub.danaco-core.pl) i rdzeń eadmin-core.", servers=(SERVER,), projects=("danaco-pilot",),
        units=("danaco-hub.service", "danaco-eadmin-core.service", "danaco-pilot-*"), hosts=("hub.danaco-core.pl",), release_projects=("danaco-pilot",), project_link="danaco-pilot",
    ),
    PlatformDef(
        id="core", name="Danaco Core", description="Danaco Core: LexAI Pro, serwer MCP (mcp.danaco-core.pl), narzędzia wspólne i chmura cloud.danaco-core.pl.",
        servers=(SERVER,), projects=("danaco-core",), units=("danaco-mcp*", "danaco-core-*"), containers=("danaco-core-*",),
        hosts=("danaco-core.pl", "*.danaco-core.pl"), release_projects=("danaco-core",), project_link="danaco-core",
    ),
    PlatformDef(
        id="lynx", name="Danaco Lynx", description="Lynx AI: usługa asystenta dla klientów Lynx.", servers=(SERVER,), projects=("danaco-lynx",), units=("danaco-lynx-*",),
        release_projects=("danaco-lynx",), project_link="danaco-lynx",
    ),
    PlatformDef(
        id="console", name="Danaco Console", description="Konsola Danaco (trzy instancje) i portal pobierz.danaco-group.pl.", servers=(SERVER,), projects=("danaco-console",),
        units=("danaco-console*",), hosts=("console*.danaco-group.pl", "pobierz.danaco-group.pl"), release_projects=("danaco-console",), project_link="danaco-console",
    ),
    PlatformDef(
        id="aio", name="Danaco AiO", description="Panel AiO (admin, logowanie): API, PostgreSQL, Redis i magazyn plików MinIO.", servers=(SERVER,), projects=("danaco-aio",),
        units=("danaco-aio*",), containers=("danaco-aio-*",), hosts=("admin.danaco-group.pl", "login.danaco-group.pl", "aio.danaco-group.pl"),
        release_projects=("danaco-aio",), project_link="danaco-aio",
    ),
    PlatformDef(
        id="too", name="Danaco Too", description="Danaco Too: asystent Danaco Official (rdzeń, worker i klaster PostgreSQL).", servers=(SERVER,), projects=("danaco-too",),
        units=("danaco-too*",), hosts=("too.danaco-group.pl",),
        databases=(DatabaseDef("postgresql", "PostgreSQL (klaster too)", "postgresql", unit="danaco-too-postgresql.service", path=TOO_DATA),),
        release_projects=("danaco-too",), project_link="danaco-too",
    ),
    PlatformDef(
        id="diagnostic", name="Danaco Diagnostic", description="Ten program: diagnostyka obu serwerów (diagnostyka.danaco-group.pl).", servers=(SERVER, NEXUS), projects=("danaco-diagnostic",),
        units=("danaco-diagnostic*",), hosts=("diagnostyka.*",), release_projects=("danaco-diagnostic",), project_link="danaco-diagnostic",
        version_files=("/danaco-nexus/danaco-services/danaco-diagnostic/app/VERSION",),
    ),
    PlatformDef(
        id="group", name="Danaco Group www", description="Witryna danaco-group.pl, chmura Nextcloud (cloud.danaco-group.pl) i Collabora (office.danaco-group.pl).", servers=(SERVER,), projects=("danaco-group",),
        units=("danaco-group-*",), containers=("danaco-group-*", "danaco-collabora*"),
        hosts=("danaco-group.pl", "www.danaco-group.pl", "danacogroup.com.pl", "www.danacogroup.com.pl", "cloud.danaco-group.pl", "office.danaco-group.pl", "test.danaco-group.pl"),
        release_projects=("danaco-group",), visits_host="www.danaco-group.pl", project_link="danaco-group",
    ),
)

DEFAULT_SERVICES: tuple[ServiceDef, ...] = (
    ServiceDef("mcp", "MCP LexAI Pro", "mcp", "core", "Serwer MCP dla klientów modelu: narzędzia prawnicze LexAI Pro. Wymaga logowania.", "mcp.danaco-core.pl", "HTTPS (MCP)",
               ("https:mcp.danaco-core.pl",), ("danaco-mcp.service", "danaco-mcp-lex.service")),
    ServiceDef("nexus-api", "API Danaco Nexus", "api", "nexus-1", "Interfejs API aplikacji Danaco Nexus.", "api.danaco-nexus.pl", "HTTPS", ("https:api.danaco-nexus.pl",)),
    ServiceDef("nexus-app", "Aplikacja Danaco Nexus", "app", "nexus-1", "Aplikacja Danaco Nexus dla klientów.", "app.danaco-nexus.pl", "HTTPS", ("https:app.danaco-nexus.pl",)),
    ServiceDef("ekancelaria-api", "API e-kancelaria.app", "api", "e-kancelaria", "Zdrowie aplikacji e-kancelaria.app (odpowiedź z polem status).", "e-kancelaria.app/api/health", "HTTPS",
               ("https:e-kancelaria.app/api/health",), ("e-kancelaria.service",)),
    ServiceDef("ekancelaria-engine", "Proxy analiz e-kancelaria", "api", "e-kancelaria", "Proxy usługi analiz e-kancelaria.app.", "e-kancelaria.app/engine/stan", "HTTPS",
               ("https:e-kancelaria.app/engine/stan", "https:e-kancelaria.app/silnik/stan"), ("danaco-e-kancelaria-analysis-proxy.service", "danaco-e-kancelaria-analysis-service.service")),
    ServiceDef("ekancelaria-worker", "Worker Cloudflare e-kancelaria", "worker", "e-kancelaria", "Worker Cloudflare z bazą D1: API klientów e-kancelaria.app poza serwerami Danaco.",
               "api.e-kancelaria.app", "HTTPS (Cloudflare Workers, D1)", ("https:api.e-kancelaria.app/health",)),
    ServiceDef("mail-group", "Poczta danaco-group.pl", "mail", "mail", "Serwer poczty Stalwart: wysyłanie, odbieranie, kalendarz i reguły.", "mail.danaco-group.pl", "SMTP, IMAP, POP3, Sieve, HTTPS",
               ("poczta:mail.danaco-group.pl:*", "https:mail.danaco-group.pl"), ("danaco-mail-server.service", "danaco-mail.service")),
    ServiceDef("mail-core", "Poczta danaco-core.pl", "mail", "mail", "Poczta domeny danaco-core.pl na tym samym serwerze Stalwart.", "mail.danaco-core.pl", "SMTP, IMAP, POP3, Sieve, HTTPS",
               ("poczta:mail.danaco-core.pl:*", "https:mail.danaco-core.pl"), ("danaco-core-mail.service",)),
    ServiceDef("mail-nexus", "Poczta Danaco Nexus", "mail", "nexus-1", "Poczta Nexus One na serwerze danaco-nexus.", "mail.danaco-nexus.pl", "SMTP, IMAP, HTTPS",
               ("poczta:mail.danaco-nexus.pl:*", "https:mail.danaco-nexus.pl")),
    ServiceDef("hub", "Hub Pilot", "app", "pilot", "Hub Pilot: panel i API Pilota.", "hub.danaco-core.pl", "HTTPS", ("https:hub.danaco-core.pl",), ("danaco-hub.service",)),
    ServiceDef("too", "Danaco Too", "app", "too", "Asystent Danaco Official.", "too.danaco-group.pl", "HTTPS", ("https:too.danaco-group.pl",), ("danaco-too.service",)),
    ServiceDef("cloud-group", "Chmura danaco-group.pl", "cloud", "group", "Nextcloud Grupy z edycją dokumentów Collabora.", "cloud.danaco-group.pl", "HTTPS",
               ("https:cloud.danaco-group.pl", "https:office.danaco-group.pl")),
    ServiceDef("cloud-core", "Chmura danaco-core.pl", "cloud", "core", "Nextcloud Danaco Core.", "cloud.danaco-core.pl", "HTTPS", ("https:cloud.danaco-core.pl",)),
    ServiceDef("cloud-nexus", "Chmura Danaco Nexus", "cloud", "nexus-1", "Nextcloud Danaco Nexus.", "cloud.danaco-nexus.pl", "HTTPS", ("https:cloud.danaco-nexus.pl",)),
    ServiceDef("diagnostic", "Danaco Diagnostic", "tool", "diagnostic", "Ten program: diagnostyka serwerów z logowaniem dwuetapowym.", "diagnostyka.danaco-group.pl", "HTTPS",
               ("https:diagnostyka.danaco-group.pl",), ("danaco-diagnostic.service",)),
)


@dataclass(frozen=True)
class Catalog:
    platforms: tuple[PlatformDef, ...]
    services: tuple[ServiceDef, ...]
    assignments: Assignments
    database_paths: dict[str, str]
    warnings: tuple[str, ...] = ()

    def platform(self, identifier: str) -> PlatformDef | None:
        return next((p for p in self.platforms if p.id == identifier), None)

    def _assigned(self, pairs: tuple[tuple[str, str], ...], name: str) -> str | None:
        found = next((platform for pattern, platform in pairs if fnmatch.fnmatchcase(name, pattern)), None)
        return found if found is not None and self.platform(found) is not None else None

    def _first(self, name: str, patterns_of: str) -> str | None:
        return next((p.id for p in self.platforms if any(fnmatch.fnmatchcase(name, w) for w in getattr(p, patterns_of))), None)

    def platform_for_unit(self, unit: str, working_directory: str | None = None) -> str | None:
        """Platforma usługi systemd: przypisanie z ustawień, wzorzec nazwy (także nazwa jednostki bazy), a na końcu katalog projektu z `WorkingDirectory`."""
        explicit = self._assigned(self.assignments.units, unit)
        if explicit:
            return explicit
        by_name = self._first(unit, "units") or next((p.id for p in self.platforms if any(d.unit == unit for d in p.databases)), None)
        if by_name:
            return by_name
        project = project_of_path(working_directory)
        return next((p.id for p in self.platforms if project is not None and project in p.projects), None)

    def platform_for_container(self, name: str, compose_project: str | None = None) -> str | None:
        """Platforma kontenera: przypisanie z ustawień, wzorzec nazwy (także nazwa kontenera bazy), a na końcu projekt compose."""
        explicit = self._assigned(self.assignments.containers, name)
        if explicit:
            return explicit
        by_name = self._first(name, "containers") or next((p.id for p in self.platforms if any(d.container == name for d in p.databases)), None)
        if by_name:
            return by_name
        return next((p.id for p in self.platforms if compose_project and compose_project in p.projects), None)

    def platform_for_host(self, host: str) -> str | None:
        host = host.lower()
        return self._assigned(self.assignments.hosts, host) or self._first(host, "hosts")

    def platform_for_target(self, target: dict[str, Any]) -> str | None:
        """Platforma celu sprawdzania stron (po hoście); cel poczty ma host serwera poczty."""
        host = target.get("host")
        return self.platform_for_host(host) if isinstance(host, str) and host else None

    def database_path(self, name: str, definition: DatabaseDef | None = None) -> str | None:
        if name in self.database_paths:
            return self.database_paths[name]
        return definition.path if definition is not None and definition.path else None


def project_of_path(path: str | None) -> str | None:
    """Nazwa projektu z ścieżki w `danaco-projects` (`/<serwer>/danaco-projects/<projekt>/…`)."""
    match = WZOR_KATALOGU_PROJEKTU.search(path) if path else None
    return match.group(1) if match else None


def database_kind(name: str, image: str | None = None) -> str | None:
    """Rodzaj bazy z nazwy usługi albo z obrazu kontenera; `None`, gdy to nie baza danych."""
    if image:
        text = image.lower().split("@", 1)[0].rsplit("/", 1)[-1].split(":", 1)[0]
    else:
        text = name.lower()
        if any(word in text for word in NOT_DATABASE_UNIT_WORDS):
            return None
    return next((kind for word, kind in DATABASE_WORDS if word in text), None)


def _merge_platform(base: PlatformDef | None, patch_id: str, fields: dict[str, Any]) -> PlatformDef | None:
    if base is not None:
        return dataclasses.replace(base, **fields)
    if "name" not in fields:
        return None
    return PlatformDef(id=patch_id, **fields)


def _merge_service(base: ServiceDef | None, patch_id: str, fields: dict[str, Any]) -> ServiceDef | None:
    if base is not None:
        return dataclasses.replace(base, **fields)
    if "name" not in fields or not fields.get("targets"):
        return None
    return ServiceDef(id=patch_id, **fields)


def build_catalog(settings: PlatformsSettings | None = None) -> Catalog:
    """Katalog z domyślnych definicji i ustawień: zmiany pól po `id`, nowe platformy i usługi, ukryte pozycje, przypisania i ścieżki baz."""
    settings = settings or PlatformsSettings()
    warnings: list[str] = []
    platforms = {p.id: p for p in DEFAULT_PLATFORMS}
    order = [p.id for p in DEFAULT_PLATFORMS]
    for patch in settings.definitions:
        merged = _merge_platform(platforms.get(patch.id), patch.id, patch.fields)
        if merged is None:
            warnings.append(f"Platforma „{patch.id}” z ustawień nie ma pola name, więc została pominięta.")
            continue
        if patch.id not in platforms:
            order.append(patch.id)
        platforms[patch.id] = merged
    services = {s.id: s for s in DEFAULT_SERVICES}
    service_order = [s.id for s in DEFAULT_SERVICES]
    for patch in settings.services:
        merged_service = _merge_service(services.get(patch.id), patch.id, patch.fields)
        if merged_service is None:
            warnings.append(f"Usługa „{patch.id}” z ustawień wymaga pól name i targets, więc została pominięta.")
            continue
        if patch.id not in services:
            service_order.append(patch.id)
        services[patch.id] = merged_service
    visible = tuple(platforms[i] for i in order if i not in settings.disabled)
    known = {p.id for p in visible}
    for kind in ("units", "containers", "hosts"):
        for pattern, platform in getattr(settings.assignments, kind):
            if platform not in known:
                warnings.append(f"Przypisanie „{pattern}” wskazuje nieznaną platformę „{platform}”.")
    return Catalog(
        platforms=visible, services=tuple(services[i] for i in service_order if i not in settings.disabled_services), assignments=settings.assignments,
        database_paths={**DEFAULT_DATABASE_PATHS, **settings.database_paths}, warnings=tuple(warnings),
    )


def release_projects(catalog: Catalog) -> tuple[str, ...]:
    """Katalogi projektów, których rejestr wydań program odczytuje (suma po platformach)."""
    seen: dict[str, None] = {}
    for platform in catalog.platforms:
        for project in platform.release_projects:
            seen.setdefault(project)
    return tuple(seen)


def version_files(catalog: Catalog) -> tuple[tuple[str, str], ...]:
    """Pliki z numerem wersji (projekt bez katalogu `current`): para (platforma, ścieżka)."""
    return tuple((p.id, path) for p in catalog.platforms for path in p.version_files)


def database_paths_to_measure(catalog: Catalog) -> dict[str, str]:
    """Wszystkie znane ścieżki katalogów danych baz (nazwa → ścieżka), do pomiaru rozmiaru tam, gdzie katalog istnieje."""
    paths = dict(catalog.database_paths)
    for platform in catalog.platforms:
        for database in platform.databases:
            if database.path:
                paths.setdefault(database.unit or database.container or database.id, database.path)
    return paths
