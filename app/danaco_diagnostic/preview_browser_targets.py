# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przeglądarka: rozpoznanie realnych adresów produkcji i stagingu projektów oraz ich kandydatów.

Źródła (tylko odczyt):
- Caddy (`caddy_odczyt`): witryny serwera z Caddyfile i importów; witryny drugiego serwera z drzewa konfiguracji w `danaco-server-config`
  (Caddy na obu serwerach czyta konfigurację z repozytorium). Projekt i środowisko witryny wynikają ze ścieżki dziennika dostępu
  (`logs/<projekt>/[<podprojekt>/]<production|staging>/caddy/…`) albo z `root` (`…/danaco-projects/<projekt>/environments/<środowisko>/…`);
  `previews.*` to witryna statycznych podglądów wydań.
- Projekty (`/<serwer>/danaco-projects/<projekt>/environments`): bieżące wydanie produkcji i stagingu (dowiązanie `current`), wydania w
  `environments/staging/releases`, rejestry `environments/rollback/releases.tsv` (komponenty: `rollback/<komponent>/releases.tsv`)
  oraz rejestr wydań Diagnostic (`releases/rollback/wydania.json`).

Lista dozwolonych hostów dla proxy to wyłącznie hosty z konfiguracji Caddy obu serwerów. Moduł niczego nie zapisuje i nie czyta sekretów.
"""

from __future__ import annotations

import glob
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import caddy_read as caddy_odczyt

MAIN_SERVER = "danaco-server"
DEFAULT_CADDYFILE = Path("/etc/caddy/Caddyfile")
PEER_SITES_GLOB = "/danaco-server/danaco-config/danaco-server-config/services/caddy/nexus/sites/*.caddy"
PREVIEWS_DIR = Path("/danaco-server/danaco-users/danaco-official/danaco-official/previews")
PREVIEWS_HOST = "previews.danaco-group.pl"
# Zmienna skrótu hasła w Caddy → nazwa poświadczenia, które zna backend (wartość czyta wyłącznie `preview_browser_routes`).
CREDENTIAL_VARIABLES = {"DANACO_CADDY_PREVIEWS_HASH": "previews"}
LOG_PATTERN = re.compile(r"/logs/(?P<project>[a-z0-9][a-z0-9.-]*)/(?:(?P<subproject>[a-z0-9][a-z0-9.-]*)/)?(?P<environment>production|staging)/caddy/")
ROOT_PATTERN = re.compile(r"/danaco-projects/(?P<project>[a-z0-9][a-z0-9.-]*)/environments/(?P<environment>production|staging)(?:/|$)")
VARIABLE_PATTERN = re.compile(r"\{\$([A-Z0-9_]+)")
HOST_PATTERN = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")
PROJECT_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9.-]{0,79}$")
RELEASE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
RELEASES_LIMIT = 12
CACHE_SECONDS = 30.0
SERVICE_PREFIXES = ("cloud.", "office.", "admin.", "login.", "mcp.", "mail.", "api.", "autoconfig.", "autodiscover.", "mta-sts.", "pobierz.", "hub.")


@dataclass
class Site:
    host: str
    server: str
    project: str | None
    environment: str  # production | staging | previews | other
    auth: str  # none | basic | partial
    credential: str | None  # nazwa poświadczenia znanego backendowi (np. "previews") albo None
    target: str  # proxy | files | redirect | respond | other
    file: str
    aliases: list[str] = field(default_factory=list)

    @property
    def url(self) -> str:
        return f"https://{self.host}/"

    def as_data(self) -> dict[str, Any]:
        return {"host": self.host, "url": self.url, "server": self.server, "project": self.project, "environment": self.environment, "auth": self.auth,
                "credential_known": self.credential is not None, "target": self.target, "file": self.file}


def site_host(address: str) -> str | None:
    """Nazwa hosta z adresu witryny Caddy, gdy to zwykła domena na domyślnym porcie HTTPS; adresy http://, porty, IP, wildcardy i lokalne → None."""
    text = address.strip()
    if not text or text.startswith(("http://", ":", "{", "(", "@", "/")) or "*" in text:
        return None
    text = text.removeprefix("https://").partition("/")[0]
    host, _, port = text.partition(":")
    host = host.lower()
    if port and port != "443":
        return None
    if not HOST_PATTERN.match(host) or host.endswith(".local") or host == "localhost":
        return None
    return host


def _log_paths(directives: list[caddy_odczyt.Dyrektywa]) -> list[str]:
    result: list[str] = []
    for d in directives:
        if d.nazwa == "log" and d.podrzedne:
            for inner in d.podrzedne:
                if inner.nazwa == "output" and len(inner.argumenty) >= 2 and inner.argumenty[0] == "file":
                    result.append(inner.argumenty[1])
        elif d.nazwa in ("handle", "handle_path", "route") and d.podrzedne:
            result.extend(_log_paths(d.podrzedne))
    return result


def _root_paths(directives: list[caddy_odczyt.Dyrektywa]) -> list[str]:
    result: list[str] = []
    for d in directives:
        if d.nazwa == "root" and d.argumenty:
            result.append(d.argumenty[-1])
        elif d.podrzedne:
            result.extend(_root_paths(d.podrzedne))
    return result


def _auth(directives: list[caddy_odczyt.Dyrektywa]) -> tuple[str, str | None]:
    """(none | basic | partial, nazwa znanego poświadczenia): `basic_auth` bez dopasowania na poziomie witryny to pełne, z `@dopasowaniem` albo
    w `handle` — częściowe; zmienna skrótu z `CREDENTIAL_VARIABLES` wskazuje poświadczenie, które zna backend."""
    best, credential = "none", None
    for d in directives:
        if d.nazwa in ("basic_auth", "basicauth"):
            full = not (d.argumenty and d.argumenty[0].startswith("@"))
            variables = [m for line in (d.podrzedne or []) for token in [line.nazwa, *line.argumenty] for m in VARIABLE_PATTERN.findall(token)]
            known = next((CREDENTIAL_VARIABLES[v] for v in variables if v in CREDENTIAL_VARIABLES), None)
            if full:
                return "basic", known
            best, credential = "partial", known or credential
        elif d.nazwa == "respond" and d.argumenty and d.argumenty[-1] == "401" and best == "none":
            # Strona z hasłem w adresie i ciasteczkiem (np. test.danaco-lex.pl): odpowiedź 401 z formularzem; poświadczenia proxy tu nie pasują.
            best = "partial"
        elif d.nazwa in ("handle", "handle_path", "route") and d.podrzedne:
            inner, known = _auth(d.podrzedne)
            if inner != "none" and best == "none":
                best, credential = "partial", known
    return best, credential


def _target(names: list[str]) -> str:
    for name, label in (("reverse_proxy", "proxy"), ("file_server", "files"), ("redir", "redirect"), ("respond", "respond")):
        if name in names:
            return label
    return "other"


def _project_and_environment(host: str, directives: list[caddy_odczyt.Dyrektywa]) -> tuple[str | None, str]:
    for path in _log_paths(directives):
        m = LOG_PATTERN.search(path)
        if m:
            project = m.group("project") if m.group("subproject") is None else f"{m.group('project')}-{m.group('subproject')}"
            return project, m.group("environment")
    for path in _root_paths(directives):
        m = ROOT_PATTERN.search(path)
        if m:
            return m.group("project"), m.group("environment")
    if host.startswith("previews."):
        return None, "previews"
    if host.startswith(("test.", "test-", "www.test.", "staging.")):
        return None, "staging"
    return None, "other"


def sites_from_config(config: caddy_odczyt.Konfiguracja, server: str) -> list[Site]:
    """Witryny (po jednej na host) z odczytanej konfiguracji Caddy; ta sama domena w kilku blokach daje jeden wpis z najbogatszymi danymi."""
    result: dict[str, Site] = {}
    for block in config.witryny:
        hosts = [h for h in (site_host(a) for a in block.adresy) if h]
        if not hosts:
            continue
        directives = caddy_odczyt.dyrektywy_pierwszego_poziomu(block.dyrektywy, config.fragmenty)
        auth, credential = _auth(directives)
        target = _target([d.nazwa for d in directives])
        for host in hosts:
            project, environment = _project_and_environment(host, directives)
            entry = Site(host, server, project, environment, auth, credential, target, Path(block.plik).name, [h for h in hosts if h != host])
            old = result.get(host)
            if old is None or (old.target in ("redirect", "respond", "other") and target in ("proxy", "files")):
                result[host] = entry
    return sorted(result.values(), key=lambda s: (s.project or "~", {"production": 0, "staging": 1, "previews": 2}.get(s.environment, 3), s.host))


def load_sites(server: str, files: list[Path]) -> tuple[list[Site], list[str]]:
    config = caddy_odczyt.wczytaj(files)
    return sites_from_config(config, server), list(config.bledy)


def peer_sites(server: str = "danaco-nexus", pattern: str = PEER_SITES_GLOB) -> tuple[list[Site], list[str]]:
    """Witryny drugiego serwera z drzewa konfiguracji w repozytorium (odczyt z tego serwera); pusta lista, gdy drzewa nie ma."""
    files = [Path(p) for p in sorted(glob.glob(pattern))]
    if not files:
        return [], [f"brak plików konfiguracji Caddy serwera {server} ({pattern})"]
    return load_sites(server, files)


# --- projekty i kandydaci -------------------------------------------------------------------------------------------

def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _release_from_link(path: Path) -> str | None:
    try:
        target = os.readlink(path)
    except OSError:
        return None
    name = Path(target).name
    return name if RELEASE_ID_PATTERN.match(name) else None


def _tsv_rows(path: Path) -> list[dict[str, str]]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    rows = []
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) >= 5:
            rows.append({"time": fields[0], "stage": fields[1], "release": fields[2], "commit": fields[3], "result": fields[4]})
    return rows


def _directory_date(path: Path) -> str | None:
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(path.stat().st_mtime))
    except OSError:
        return None


def _new_release(release_id: str, commit: str = "-") -> dict[str, Any]:
    return {"id": release_id, "commit": commit, "staging_time": None, "staging_result": None, "production_time": None, "production_result": None}


def _releases_from_registry(rows: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    releases: dict[str, dict[str, Any]] = {}
    for row in rows:
        entry = releases.setdefault(row["release"], _new_release(row["release"], row["commit"]))
        if row["stage"] == "staging":
            entry["staging_time"], entry["staging_result"] = row["time"], row["result"]
        elif row["stage"] == "production":
            entry["production_time"], entry["production_result"] = row["time"], row["result"]
    return releases


def _releases_from_json(entries: Any) -> dict[str, dict[str, Any]]:
    releases: dict[str, dict[str, Any]] = {}
    for item in entries if isinstance(entries, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("wersja"), str) or not RELEASE_ID_PATTERN.match(item["wersja"]):
            continue
        entry = releases.setdefault(item["wersja"], _new_release(item["wersja"], item.get("commit") or "-"))
        if item.get("czas"):
            entry["staging_time"] = item["czas"]
            entry["staging_result"] = "ok" if item.get("gotowa") or item.get("test") == "ok" else ("blad" if item.get("test") == "nieudany" else item.get("test"))
        if item.get("produkcja_od"):
            entry["production_time"], entry["production_result"] = item["produkcja_od"], "ok"
            if entry["staging_result"] is None:
                entry["staging_result"] = item.get("test")
    return releases


def _release_state(entry: dict[str, Any], production: str | None, staging: str | None) -> str:
    if entry["id"] == production:
        return "production"
    if entry["id"] == staging:
        return "staging"
    if entry.get("staging_result") in ("blad", "nieudany"):
        return "failed"
    if entry.get("production_time") and entry.get("production_result") == "ok":
        return "released"
    return "candidate"


def project_component(project_root: Path, project: str, component: str | None) -> dict[str, Any] | None:
    """Wydania jednego projektu (albo komponentu projektu z osobnym rejestrem): bieżące na produkcji i na stagingu oraz lista kandydatów."""
    environments = project_root / "environments"
    if not environments.is_dir():
        return None
    registry = environments / "rollback" / ((component + "/") if component else "") / "releases.tsv"
    releases = _releases_from_registry(_tsv_rows(registry))
    json_file = environments / "production" / "releases" / "rollback" / "wydania.json"
    if not releases and json_file.is_file():
        releases = _releases_from_json(_read_json(json_file))

    def base(env: str) -> Path:
        return environments / env / (component if component else "")

    production = _release_from_link(base("production") / "current")
    staging = _release_from_link(base("staging") / "current")
    if production is None and json_file.is_file():
        entries = _read_json(json_file)
        current = [e for e in entries if isinstance(e, dict) and e.get("produkcja_od") and not e.get("produkcja_do") and isinstance(e.get("wersja"), str)] if isinstance(entries, list) else []
        production = current[-1]["wersja"] if current else None
    staging_releases = base("staging") / "releases"
    for directory in sorted(staging_releases.glob("*")) if staging_releases.is_dir() else []:
        if directory.is_dir() and RELEASE_ID_PATTERN.match(directory.name):
            entry = releases.setdefault(directory.name, _new_release(directory.name))
            entry["staging_time"] = entry["staging_time"] or _directory_date(directory)
    for name in (production, staging):
        if name and name not in releases:
            releases[name] = _new_release(name)
    if not releases:
        return None
    result = []
    for entry in releases.values():
        commit = entry["commit"] if entry["commit"] not in ("-", "") else ""
        result.append({
            "id": entry["id"], "version": (commit[:8] if commit else entry["id"]), "commit": commit or None, "state": _release_state(entry, production, staging),
            "date": entry["staging_time"] or entry["production_time"], "production_since": entry["production_time"],
        })
    result.sort(key=lambda r: (r["id"] == production, r["id"] == staging, r["date"] or ""), reverse=True)
    return {"project": f"{project}-{component}" if component else project, "component": component, "production": production, "staging": staging, "releases": result[:RELEASES_LIMIT],
            "releases_count": len(result)}


def list_projects(root: Path) -> list[dict[str, Any]]:
    """Projekty z `<root>/<projekt>/environments` wraz z komponentami i ich wydaniami; brak katalogu daje pustą listę."""
    result: list[dict[str, Any]] = []
    try:
        directories = sorted(p for p in root.iterdir() if p.is_dir() and PROJECT_ID_PATTERN.match(p.name))
    except OSError:
        return []
    for directory in directories:
        rollback = directory / "environments" / "rollback"
        components = sorted(p.name for p in rollback.iterdir() if p.is_dir() and (p / "releases.tsv").is_file()) if rollback.is_dir() else []
        entries = [project_component(directory, directory.name, c) for c in components] if components else [project_component(directory, directory.name, None)]
        result.extend(e for e in entries if e)
    return result


def _static_preview_url(project: str, directory: Path, host: str = PREVIEWS_HOST) -> str | None:
    if not PROJECT_ID_PATTERN.match(project):
        return None
    return f"https://{host}/{project}/" if (directory / project / "index.html").is_file() else None


def _site_score(site: Site) -> tuple[int, int, int, str]:
    """Kolejność wyboru głównego adresu projektu: strona (proxy, pliki) przed przekierowaniem, hosty ogólne (www, domena główna) przed usługowymi."""
    return (0 if site.target in ("proxy", "files") else 1, 1 if site.host.startswith(SERVICE_PREFIXES) else 0, 0 if site.host.startswith("www.") or site.host.count(".") == 1 else 1, site.host)


def _project_sites(sites: list[Site], project: str, environment: str, component: str | None = None) -> list[Site]:
    """Witryny środowiska projektu; komponent bez własnych witryn (np. `danaco-e-kancelaria-website`) dziedziczy witryny projektu nadrzędnego."""
    names = [project]
    if component and project.endswith("-" + component):
        names.append(project[: -len(component) - 1])
    for name in names:
        found = sorted((s for s in sites if s.project == name and s.environment == environment), key=_site_score)
        if found:
            return found
    return []


def add_addresses(projects_data: list[dict[str, Any]], sites: list[Site], previews_dir: Path = PREVIEWS_DIR) -> list[dict[str, Any]]:
    """Dołącza do projektów adresy produkcji i stagingu (witryny Caddy) oraz adres każdego wydania, które można teraz obejrzeć.

    Adres wydania: na produkcji — produkcja; na stagingu — witryna stagingu albo statyczny podgląd wydania (`previews`); pozostałe wydania
    (kandydaci nieobecni teraz na stagingu, dawne wydania) nie mają adresu. Projekty widoczne tylko w Caddy (drugi serwer) dostają wpis bez wydań."""
    result = []
    known = {p["project"] for p in projects_data}
    full = list(projects_data)
    for project in sorted({s.project for s in sites if s.project and s.environment in ("production", "staging")}):
        if project not in known and not any(project.startswith(k + "-") or k.startswith(project + "-") for k in known):
            full.append({"project": project, "component": None, "production": None, "staging": None, "releases": [], "releases_count": 0, "no_registry": True})
    previews_host = next((s.host for s in sites if s.environment == "previews"), PREVIEWS_HOST)
    for project in full:
        name = project["project"]
        production = _project_sites(sites, name, "production", project.get("component"))
        staging = _project_sites(sites, name, "staging", project.get("component"))
        static = _static_preview_url(name, previews_dir, previews_host)
        releases = []
        for release in project["releases"]:
            url, source = None, None
            if release["id"] == project["production"]:
                if production:
                    url, source = production[0].url, "production"
                elif staging:
                    url, source = staging[0].url, "staging"
                elif static:
                    url, source = static, "static-preview"
            elif release["id"] == project["staging"]:
                if staging:
                    url, source = staging[0].url, "staging"
                elif static:
                    url, source = static, "static-preview"
            releases.append({**release, "url": url, "url_source": source})
        result.append({
            **project, "releases": releases,
            "production_url": production[0].url if production else None, "production_hosts": [s.host for s in production], "production_auth": production[0].auth if production else None,
            "staging_url": staging[0].url if staging else None, "staging_hosts": [s.host for s in staging], "staging_auth": staging[0].auth if staging else None,
            "static_preview_url": static,
        })
    return result


# --- lista dozwolonych hostów i zestawienie --------------------------------------------------------------------------

@dataclass
class Targets:
    sites: list[Site]
    projects: list[dict[str, Any]]
    errors: list[str]
    fetched_at: float

    def hosts(self) -> dict[str, Site]:
        return {s.host: s for s in self.sites}

    def as_data(self) -> dict[str, Any]:
        assigned = {s.host for p in self.projects for s in self.sites if s.project == p["project"] and s.environment in ("production", "staging")}
        return {
            "projects": self.projects, "sites": [s.as_data() for s in self.sites], "other_sites": [s.as_data() for s in self.sites if s.host not in assigned],
            "errors": self.errors, "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.fetched_at)),
        }


_cache: dict[str, Any] = {"targets": None, "time": 0.0, "key": None}
_lock = threading.Lock()


def collect_targets(server: str = MAIN_SERVER, caddy_files: list[Path] | None = None, projects_root: Path | None = None, previews_dir: Path = PREVIEWS_DIR,
                    peer_pattern: str = PEER_SITES_GLOB, peer: str | None = "danaco-nexus", now: float | None = None) -> Targets:
    """Witryny obu serwerów i projekty tego serwera z kandydatami; adresy produkcji i stagingu z konfiguracji Caddy."""
    errors: list[str] = []
    sites, found = load_sites(server, caddy_files or [DEFAULT_CADDYFILE])
    errors += found
    if peer:
        remote, found = peer_sites(peer, peer_pattern)
        errors += found
        known = {s.host for s in sites}
        sites += [s for s in remote if s.host not in known]
    root = projects_root or Path("/") / server / "danaco-projects"
    data = add_addresses(list_projects(root), sites, previews_dir)
    return Targets(sites, data, errors, now if now is not None else time.time())


def cached_targets(**arguments: Any) -> Targets:
    """`collect_targets` z krótką pamięcią podręczną (odczyt dziesiątek plików przy każdym żądaniu byłby zbędny); testy podają `now`."""
    now = arguments.get("now") if arguments.get("now") is not None else time.time()
    key = repr(sorted((k, str(v)) for k, v in arguments.items() if k != "now"))
    with _lock:
        if _cache["targets"] is not None and now - _cache["time"] < CACHE_SECONDS and _cache["key"] == key:
            return _cache["targets"]
    targets = collect_targets(**arguments)
    with _lock:
        _cache.update(targets=targets, time=now, key=key)
    return targets


def allowed_host(targets: Targets, host: str) -> Site | None:
    return targets.hosts().get(host.lower())


def split_address(address: str) -> tuple[str, str, str] | None:
    """(schemat, host, ścieżka z zapytaniem) z adresu https://host/…; inne schematy, dane logowania w adresie, porty i niepoprawne hosty → None."""
    try:
        parts = urlsplit(address.strip())
    except ValueError:
        return None
    if parts.scheme not in ("https", "http") or parts.username or parts.password or not parts.hostname:
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    if port not in (None, 80, 443):
        return None
    host = parts.hostname.lower()
    if not HOST_PATTERN.match(host):
        return None
    path = parts.path or "/"
    return parts.scheme, host, path + (("?" + parts.query) if parts.query else "")
