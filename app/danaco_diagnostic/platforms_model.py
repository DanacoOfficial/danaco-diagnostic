# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Widok platform firmy złożony ze stanu zbiorczego obu serwerów: dostępność z zewnątrz (moduł „Strony”), usługi systemd, kontenery, bazy, certyfikaty TLS,
wersje produkcji, alarmy i ocena stanu platformy z reguł (najgorszy stan składników, `platforms_rating`). Czyste funkcje bez wejścia-wyjścia:
dane wejściowe to słownik stanu zbiorczego (`/api/stan`) i ustawienia, więc moduł testuje się na danych próbnych.
"""

import fnmatch
import time
from dataclasses import dataclass, field
from typing import Any

from .context import iso, unix_z_iso
from .platforms_catalog import Catalog, build_catalog, database_kind
from .platforms_rating import LEVELS, NEUTRAL, rate_alarm, rate_certificate, rate_container, rate_target, rate_unit, worst
from .platforms_settings import DatabaseDef, PlatformDef, PlatformsSettings, ServiceDef

STALE_AFTER_CYCLES = 5
DEFAULT_CYCLE_S = 120
MAX_REASON_NAMES = 3
MAX_REASONS = 6
ALARM_AREAS_UNIT = ("usluga", "powiadomienie")
ALARM_FORMS = {
    "critical": ("alarm krytyczny", "alarmy krytyczne", "alarmów krytycznych"),
    "warning": ("alarm ostrzegawczy", "alarmy ostrzegawcze", "alarmów ostrzegawczych"),
}
SORT_ORDER = {"critical": 0, "warning": 1, "ok": 2, NEUTRAL: 3}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _plural(count: int, one: str, few: str, many: str) -> str:
    if count == 1:
        return one
    return few if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14 else many


def _days_text(days: Any) -> str:
    if not isinstance(days, (int, float)):
        return "brak danych"
    if days < 0:
        return "wygasł"
    return f"{int(days)} {'dzień' if int(days) == 1 else 'dni'}"


def _matches(patterns: tuple[str, ...], text: str) -> bool:
    return any(fnmatch.fnmatchcase(text, p) for p in patterns)


@dataclass
class ServerView:
    name: str
    reachable: bool
    disabled: bool
    state: dict[str, Any] | None
    fetched: str | None = None

    def section(self, key: str) -> dict[str, Any]:
        return _dict(_dict(self.state).get(key)) if self.reachable else {}


@dataclass
class TargetView:
    """Cel sprawdzania stron ze wszystkimi wynikami; `main` to wynik z zewnątrz, a gdy go nie ma — własny."""

    id: str
    target: dict[str, Any]
    results: list[dict[str, Any]] = field(default_factory=list)
    main: dict[str, Any] | None = None
    stale: bool = False


@dataclass
class Bundle:
    """Składniki jednej platformy zebrane ze stanów serwerów."""

    platform: PlatformDef
    targets: list[TargetView] = field(default_factory=list)
    units: list[dict[str, Any]] = field(default_factory=list)
    containers: list[dict[str, Any]] = field(default_factory=list)
    databases: list[dict[str, Any]] = field(default_factory=list)
    releases: list[dict[str, Any]] = field(default_factory=list)
    alarms: list[dict[str, Any]] = field(default_factory=list)
    servers: set[str] = field(default_factory=set)


def _server_views(state: dict[str, Any]) -> list[ServerView]:
    views = []
    for name, entry in _dict(state.get("serwery")).items():
        entry = _dict(entry)
        reachable = entry.get("osiagalny") is not False and not entry.get("wylaczony")
        views.append(ServerView(name=str(name), reachable=reachable, disabled=bool(entry.get("wylaczony")), state=entry if reachable else None, fetched=entry.get("zebrano")))
    return views


def _targets(servers: list[ServerView], now: float) -> dict[str, TargetView]:
    """Cele ze wszystkich sekcji `strony` jak w widoku Strony: wynik z zewnątrz ma pierwszeństwo, a sprawdzenie sprzed kilku cykli jest nieaktualne."""
    merged: dict[str, TargetView] = {}
    for server in servers:
        section = server.section("strony")
        if section.get("dostepne") is False or not section:
            continue
        measured = unix_z_iso(section.get("zmierzono"))
        cycle = section.get("co_ile_s") if isinstance(section.get("co_ile_s"), (int, float)) else DEFAULT_CYCLE_S
        stale = measured is None or now - measured > STALE_AFTER_CYCLES * cycle
        for target in _list(section.get("cele")):
            if isinstance(target, dict) and isinstance(target.get("id"), str):
                view = merged.setdefault(target["id"], TargetView(target["id"], target))
                if target.get("serwer") == server.name:
                    view.target = target
        for result in _list(section.get("wyniki")):
            view = merged.get(result.get("id")) if isinstance(result, dict) else None
            if view is not None:
                view.results.append({**result, "sprawdzajacy": server.name, "nieaktualny": stale})
    for view in merged.values():
        fresh = [r for r in view.results if not r["nieaktualny"]]
        view.main = next((r for r in fresh if r.get("droga") == "zewnatrz"), None) or next((r for r in fresh if r.get("droga") == "lokalnie"), None) or (view.results[0] if view.results else None)
        view.stale = view.main is not None and view.main["nieaktualny"]
    return merged


class Model:
    def __init__(self, state: dict[str, Any], settings: PlatformsSettings | None = None, now: float | None = None) -> None:
        self.now = time.time() if now is None else now
        self.settings = settings or PlatformsSettings()
        self.catalog: Catalog = build_catalog(self.settings)
        self.state = state
        self.servers = _server_views(state)
        self.targets = _targets(self.servers, self.now)
        self.bundles: dict[str, Bundle] = {p.id: Bundle(p, servers=set(p.servers)) for p in self.catalog.platforms}
        self.unassigned: dict[str, list[dict[str, Any]]] = {"hosty": [], "uslugi": [], "kontenery": []}
        self._unit_dirs: dict[tuple[str, str], str | None] = {}
        self._assign_targets()
        self._assign_units_and_containers()
        self._assign_databases()
        self._assign_releases()
        self._assign_alarms()

    # --- przypisanie składników ------------------------------------------------------------------

    def _assign_targets(self) -> None:
        for view in self.targets.values():
            platform = self.catalog.platform_for_target(view.target)
            if platform is None:
                if view.target.get("grupa") != "testowe" and view.target.get("rodzaj") != "zaparkowana":
                    self.unassigned["hosty"].append({"id": view.id, "nazwa": view.target.get("nazwa") or view.id, "host": view.target.get("host"), "serwer": view.target.get("serwer")})
                continue
            self.bundles[platform].targets.append(view)
            if view.target.get("serwer"):
                self.bundles[platform].servers.add(str(view.target["serwer"]))

    def _assign_units_and_containers(self) -> None:
        for server in self.servers:
            for unit in _list(server.state and server.state.get("uslugi")):
                if not isinstance(unit, dict) or not isinstance(unit.get("jednostka"), str):
                    continue
                self._unit_dirs[(server.name, unit["jednostka"])] = unit.get("katalog_roboczy")
                platform = self.catalog.platform_for_unit(unit["jednostka"], unit.get("katalog_roboczy"))
                if platform is None:
                    if unit.get("waznosc") == "projekt":
                        self.unassigned["uslugi"].append({"serwer": server.name, "jednostka": unit["jednostka"], "stan": unit.get("stan")})
                    continue
                self.bundles[platform].units.append({**unit, "serwer": server.name, "ocena": rate_unit(unit)})
                self.bundles[platform].servers.add(server.name)
            containers = server.section("kontenery")
            for container in _list(containers.get("lista")) if containers.get("dostepne") is not False else []:
                if not isinstance(container, dict) or not isinstance(container.get("nazwa"), str):
                    continue
                platform = self.catalog.platform_for_container(container["nazwa"], container.get("projekt"))
                if platform is None:
                    self.unassigned["kontenery"].append({"serwer": server.name, "nazwa": container["nazwa"], "stan": container.get("stan"), "obraz": container.get("obraz")})
                    continue
                self.bundles[platform].containers.append({**container, "serwer": server.name, "ocena": rate_container(container)})
                self.bundles[platform].servers.add(server.name)

    def _platform_servers_reachable(self, platform: PlatformDef) -> bool:
        names = set(platform.servers)
        return any(s.reachable for s in self.servers if not names or s.name in names)

    def _database_entry(self, platform: PlatformDef, definition: DatabaseDef, source: dict[str, Any] | None, explicit: bool) -> dict[str, Any]:
        key = definition.unit or definition.container or definition.id
        path = self.catalog.database_path(key, definition)
        server = source["serwer"] if source else None
        entry: dict[str, Any] = {
            "id": definition.id, "nazwa": definition.name, "rodzaj": definition.kind, "serwer": server, "zrodlo": "jednostka" if definition.unit else "kontener" if definition.container else "zewnetrzna",
            "nazwa_zrodla": definition.unit or definition.container or definition.target, "stan": None, "ocena": "unknown", "rozmiar_b": None, "zmierzono": None, "niepelny": False,
            "powod": None, "rozmiar_powod": None, "sciezka": path,
        }
        if definition.target:
            view = self.targets.get(definition.target)
            result = view.main if view else None
            entry.update(stan=_target_state_text(result), ocena=rate_target(view.target, result, view.stale) if view else "unknown", powod=None if view else "Cel sprawdzania nie jest znany.",
                         rozmiar_powod="Baza zewnętrzna: rozmiar nie jest odczytywany.")
            return entry
        if source is None:
            entry["powod"] = "Usługi bazy nie ma na liście usług serwera." if self._platform_servers_reachable(platform) else "Serwer bazy nie odpowiada."
            return entry
        rating = source["ocena"]
        entry["stan"] = source.get("stan")
        if rating == NEUTRAL:
            entry.update(ocena="critical" if explicit else "warning", powod="Baza jest zatrzymana.")
        else:
            entry["ocena"] = rating
        view_server = next((s for s in self.servers if s.name == server), None)
        section = view_server.section("platformy") if view_server else {}
        measured = next((d for d in _list(section.get("bazy")) if isinstance(d, dict) and d.get("nazwa") == key), None)
        if measured is not None:
            entry.update(rozmiar_b=measured.get("rozmiar_b"), zmierzono=measured.get("zmierzono"), niepelny=bool(measured.get("niepelny")), rozmiar_powod=measured.get("powod"))
        elif not path:
            entry["rozmiar_powod"] = "Katalog danych tej bazy nie jest znany (ustawienie platforms.database_paths)."
        elif not section or section.get("dostepne") is False:
            entry["rozmiar_powod"] = "Serwer nie podaje rozmiarów baz (starsza wersja programu albo moduł wyłączony)."
        else:
            entry["rozmiar_powod"] = "Pomiar rozmiaru jeszcze trwa albo katalog danych nie istnieje na tym serwerze."
        return entry

    def _assign_databases(self) -> None:
        for bundle in self.bundles.values():
            covered: set[tuple[str, str]] = set()
            for definition in bundle.platform.databases:
                source = None
                if definition.unit:
                    source = next((u for u in bundle.units if u["jednostka"] == definition.unit), None)
                elif definition.container:
                    source = next((c for c in bundle.containers if c["nazwa"] == definition.container), None)
                if source is not None:
                    covered.add((source["serwer"], definition.unit or definition.container or ""))
                bundle.databases.append(self._database_entry(bundle.platform, definition, source, explicit=True))
            for unit in bundle.units:
                kind = database_kind(unit["jednostka"])
                if kind and (unit["serwer"], unit["jednostka"]) not in covered and unit["ocena"] != NEUTRAL:
                    definition = DatabaseDef(id=f"unit-{unit['jednostka']}", name=str(unit.get("opis") or unit["jednostka"]), kind=kind, unit=unit["jednostka"])
                    bundle.databases.append(self._database_entry(bundle.platform, definition, unit, explicit=False))
            for container in bundle.containers:
                kind = database_kind(container["nazwa"], container.get("obraz"))
                if kind and (container["serwer"], container["nazwa"]) not in covered and container["ocena"] != NEUTRAL:
                    definition = DatabaseDef(id=f"container-{container['nazwa']}", name=container["nazwa"], kind=kind, container=container["nazwa"])
                    bundle.databases.append(self._database_entry(bundle.platform, definition, container, explicit=False))

    def _assign_releases(self) -> None:
        for server in self.servers:
            section = server.section("platformy")
            if section.get("dostepne") is False:
                continue
            for release in _list(section.get("wydania")):
                if not isinstance(release, dict):
                    continue
                for bundle in self.bundles.values():
                    if release.get("projekt") in bundle.platform.release_projects or release.get("platforma") == bundle.platform.id:
                        bundle.releases.append({**release, "serwer": server.name})
                        bundle.servers.add(server.name)

    def _alarm_platform(self, server: str, alarm: dict[str, Any]) -> str | None:
        area, target = alarm.get("obszar"), alarm.get("cel")
        if not isinstance(target, str):
            return None
        if area in ALARM_AREAS_UNIT:
            return self.catalog.platform_for_unit(target, self._unit_dirs.get((server, target)))
        if area == "zadanie":
            unit = target.removesuffix(".timer") + ".service"
            return self.catalog.platform_for_unit(unit, self._unit_dirs.get((server, unit)))
        if area == "kontener":
            return self.catalog.platform_for_container(target, None)
        if area == "strony":
            view = self.targets.get(target)
            if view is not None:
                return self.catalog.platform_for_target(view.target)
            host = target.split(":", 1)[-1].split("/", 1)[0]
            return self.catalog.platform_for_host(host) if "." in host else None
        return None

    def _assign_alarms(self) -> None:
        for server in self.servers:
            for alarm in _list(server.state and server.state.get("alarmy")):
                if not isinstance(alarm, dict):
                    continue
                platform = self._alarm_platform(server.name, alarm)
                if platform in self.bundles:
                    self.bundles[platform].alarms.append({**alarm, "serwer": server.name})

    # --- ocena -----------------------------------------------------------------------------------

    def _target_rows(self, bundle: Bundle) -> list[dict[str, Any]]:
        rows = []
        for view in sorted(bundle.targets, key=lambda v: (v.target.get("grupa") == "testowe", str(v.target.get("nazwa") or v.id))):
            result = view.main or {}
            days = result.get("certyfikat_dni")
            test = view.target.get("grupa") == "testowe"
            rows.append({
                "id": view.id, "nazwa": view.target.get("nazwa") or view.id, "host": view.target.get("host"), "typ": view.target.get("typ"), "grupa": view.target.get("grupa"),
                "port": view.target.get("port"), "serwer": view.target.get("serwer"), "testowy": test, "stan": result.get("stan") or "nieznany",
                "ocena": rate_target(view.target, view.main, view.stale), "kod": result.get("kod"), "czas_ms": result.get("czas_ms"),
                "certyfikat_dni": days if isinstance(days, (int, float)) else None, "certyfikat_do": result.get("certyfikat_do"),
                "certyfikat_ocena": "ok" if test else rate_certificate(days, self.settings.tls_warning_days, self.settings.tls_critical_days),
                "dns_zgodny": result.get("dns_zgodny"), "dostepnosc": _dict(result.get("dostepnosc")), "sprawdzajacy": result.get("sprawdzajacy"), "droga": result.get("droga"),
                "sprawdzono": result.get("sprawdzono"), "od": result.get("od"), "nieaktualny": view.stale, "powody": [str(p) for p in _list(result.get("powody"))][:3],
            })
        return rows

    def _reasons(self, bundle: Bundle, targets: list[dict[str, Any]]) -> list[dict[str, str]]:
        reasons: list[dict[str, str]] = []

        def add(component: str, level: str, text: str) -> None:
            reasons.append({"skladnik": component, "poziom": level, "tekst": text})

        def names(items: list[str]) -> str:
            return ", ".join(items[:MAX_REASON_NAMES]) + (f" i jeszcze {len(items) - MAX_REASON_NAMES}" if len(items) > MAX_REASON_NAMES else "")

        important = [t for t in targets if not t["testowy"]]
        for level, label in (("critical", "Nie odpowiada"), ("warning", "Wymaga uwagi"), ("unknown", "Brak wyniku sprawdzenia")):
            failing = [t["nazwa"] for t in important if t["ocena"] == level]
            if failing:
                add("strony", level, f"{label}: {names(failing)}.")
        for level in ("critical", "warning"):
            expiring = sorted((t for t in important if t["certyfikat_ocena"] == level), key=lambda t: t["certyfikat_dni"])
            if expiring:
                first = expiring[0]
                label = "Certyfikat wygasł albo wygasa lada dzień" if level == "critical" else "Certyfikat wygasa wkrótce"
                more = f" i jeszcze {len(expiring) - 1}" if len(expiring) > 1 else ""
                add("certyfikaty", level, f"{label}: {first['host']} ({_days_text(first['certyfikat_dni'])}){more}.")
        for component, items, key in (("uslugi", bundle.units, "jednostka"), ("kontenery", bundle.containers, "nazwa")):
            for level, label in (("critical", "Nie działa"), ("warning", "Wymaga uwagi")):
                failing = [str(i[key]) for i in items if i["ocena"] == level]
                if failing:
                    add(component, level, f"{label}: {names(failing)}.")
        for level, label in (("critical", "Baza nie działa"), ("warning", "Baza wymaga uwagi"), ("unknown", "Brak stanu bazy")):
            failing = [d["nazwa"] for d in bundle.databases if d["ocena"] == level]
            if failing:
                add("bazy", level, f"{label}: {names(failing)}.")
        for level, forms in ALARM_FORMS.items():
            count = sum(1 for a in bundle.alarms if rate_alarm(a) == level)
            if count:
                add("alarmy", level, f"{count} {_plural(count, *forms)}.")
        for server in self.servers:
            if server.name in bundle.platform.servers and not server.reachable and not server.disabled:
                add("serwery", "unknown", f"Serwer {server.name} nie odpowiada, więc dane platformy są niepełne.")
        return sorted(reasons, key=lambda r: -LEVELS[r["poziom"]])

    def evaluate(self, bundle: Bundle) -> dict[str, Any]:
        targets = self._target_rows(bundle)
        reasons = self._reasons(bundle, targets)
        important = [t for t in targets if not t["testowy"]]
        rated_units = [u for u in bundle.units if u["ocena"] != NEUTRAL]
        rated_containers = [c for c in bundle.containers if c["ocena"] != NEUTRAL]
        sizes = [d["rozmiar_b"] for d in bundle.databases if isinstance(d.get("rozmiar_b"), int)]
        certificates = sorted((t for t in important if t["certyfikat_dni"] is not None), key=lambda t: t["certyfikat_dni"])
        releases = sorted(bundle.releases, key=lambda r: str(r.get("zbudowano") or ""), reverse=True)
        level = worst([r["poziom"] for r in reasons])
        if not (targets or bundle.units or bundle.containers or bundle.databases) and level == "ok":
            level = "unknown"
            reasons.append({"skladnik": "dane", "poziom": "unknown", "tekst": "Nie wykryto żadnego składnika tej platformy w danych serwerów."})
        return {
            "id": bundle.platform.id, "nazwa": bundle.platform.name, "opis": bundle.platform.description, "stan": level, "powody": reasons[:MAX_REASONS],
            "serwery": sorted(bundle.servers),
            "strony": {"razem": len(important), "ok": sum(t["ocena"] == "ok" for t in important), "uwaga": sum(t["ocena"] == "warning" for t in important),
                       "blad": sum(t["ocena"] == "critical" for t in important), "nieznany": sum(t["ocena"] == "unknown" for t in important), "testowe": len(targets) - len(important)},
            "uslugi": {"razem": len(rated_units), "dziala": sum(u["ocena"] == "ok" for u in rated_units), "problem": sum(u["ocena"] in ("warning", "critical") for u in rated_units),
                       "zatrzymane": len(bundle.units) - len(rated_units)},
            "kontenery": {"razem": len(rated_containers), "dziala": sum(c["ocena"] == "ok" for c in rated_containers), "problem": sum(c["ocena"] in ("warning", "critical") for c in rated_containers),
                          "zatrzymane": len(bundle.containers) - len(rated_containers)},
            "bazy": {"razem": len(bundle.databases), "ok": sum(d["ocena"] == "ok" for d in bundle.databases), "problem": sum(d["ocena"] != "ok" for d in bundle.databases),
                     "rozmiar_b": sum(sizes) if sizes else None, "rozmiar_niepelny": len(sizes) < len(bundle.databases) or any(d.get("niepelny") for d in bundle.databases)},
            "certyfikat": {"min_dni": certificates[0]["certyfikat_dni"], "host": certificates[0]["host"], "do": certificates[0]["certyfikat_do"], "ocena": certificates[0]["certyfikat_ocena"]}
            if certificates else None,
            "wersja": {"wydanie": releases[0].get("wydanie"), "program": releases[0].get("program"), "zbudowano": releases[0].get("zbudowano"), "commit": releases[0].get("commit"),
                       "liczba_programow": len({(r.get("serwer"), r.get("program")) for r in releases})} if releases else None,
            "alarmy": {"krytyczny": sum(rate_alarm(a) == "critical" for a in bundle.alarms), "ostrzezenie": sum(rate_alarm(a) == "warning" for a in bundle.alarms),
                       "informacja": sum(a.get("poziom") == "informacja" for a in bundle.alarms)},
            "projekt": bundle.platform.project_link, "odwiedziny_host": bundle.platform.visits_host,
        }

    # --- odpowiedzi ------------------------------------------------------------------------------

    def _header(self) -> dict[str, Any]:
        return {
            "ok": True, "wygenerowano": iso(self.now), "zrodlo_stanu": self.state.get("wygenerowano"),
            "serwery": [{"serwer": s.name, "osiagalny": s.reachable, "wylaczony": s.disabled, "zebrano": s.fetched} for s in self.servers],
            "ostrzezenia": list(self.catalog.warnings),
        }

    def listing(self) -> dict[str, Any]:
        """Lista platform z oceną i licznikami składników oraz składniki bez platformy."""
        return {**self._header(), "platformy": [self.evaluate(b) for b in self.bundles.values()], "nieprzypisane": self.unassigned}

    def detail(self, identifier: str) -> dict[str, Any] | None:
        """Jeden widok platformy: strony i certyfikaty, usługi na obu serwerach, kontenery, bazy, wydania i alarmy; `None` dla nieznanej platformy."""
        bundle = self.bundles.get(identifier)
        if bundle is None:
            return None
        targets = self._target_rows(bundle)
        certificates = sorted((t for t in targets if t["certyfikat_dni"] is not None and not t["testowy"]), key=lambda t: t["certyfikat_dni"])
        units = sorted(bundle.units, key=lambda u: (SORT_ORDER.get(u["ocena"], 9), u["jednostka"], u["serwer"]))
        containers = sorted(bundle.containers, key=lambda c: (SORT_ORDER.get(c["ocena"], 9), c["nazwa"], c["serwer"]))
        alarm_keys = ("id", "serwer", "poziom", "obszar", "tekst", "od", "rada", "cel")
        return {
            **self._header(), "platforma": self.evaluate(bundle), "strony": targets,
            "certyfikaty": [{"host": t["host"], "dni": t["certyfikat_dni"], "do": t["certyfikat_do"], "ocena": t["certyfikat_ocena"], "serwer": t["serwer"]} for t in _unique_hosts(certificates)],
            "uslugi": [_unit_row(u) for u in units], "kontenery": [_container_row(c) for c in containers], "bazy": bundle.databases,
            "wydania": sorted(bundle.releases, key=lambda r: (str(r.get("serwer")), str(r.get("program") or ""))),
            "alarmy": sorted(({k: a.get(k) for k in alarm_keys} for a in bundle.alarms), key=lambda a: -LEVELS.get(rate_alarm(a), 0)),
        }

    def services(self) -> dict[str, Any]:
        """Usługi publiczne firmy (MCP, API, poczta, worker Cloudflare…) z dostępnością i certyfikatem; metadane bez sekretów."""
        return {**self._header(), "uslugi": [self._service_row(s) for s in self.catalog.services]}

    def _service_row(self, service: ServiceDef) -> dict[str, Any]:
        rows = []
        for view in sorted((v for v in self.targets.values() if _matches(service.targets, v.id)), key=lambda v: v.id):
            result = view.main or {}
            rows.append({
                "id": view.id, "nazwa": view.target.get("nazwa") or view.id, "stan": result.get("stan") or "nieznany", "ocena": rate_target(view.target, view.main, view.stale),
                "kod": result.get("kod"), "czas_ms": result.get("czas_ms"), "certyfikat_dni": result.get("certyfikat_dni"), "certyfikat_do": result.get("certyfikat_do"),
                "dostepnosc": _dict(result.get("dostepnosc")), "sprawdzajacy": result.get("sprawdzajacy"), "droga": result.get("droga"), "serwer": view.target.get("serwer"),
                "oczekiwane_kody": _list(view.target.get("kody")), "nieaktualny": view.stale, "powody": [str(p) for p in _list(result.get("powody"))][:3], "port": view.target.get("port"),
            })
        units = [
            {"serwer": server.name, "jednostka": unit["jednostka"], "stan": unit.get("stan"), "ocena": rate_unit(unit)}
            for server in self.servers for unit in _list(server.state and server.state.get("uslugi")) if isinstance(unit, dict) and _matches(service.units, str(unit.get("jednostka")))
        ]
        reasons: list[dict[str, str]] = []
        if not rows:
            reasons.append({"poziom": "unknown", "tekst": "Żaden cel sprawdzania stron nie obejmuje tej usługi."})
        for row in rows:
            if row["ocena"] != "ok":
                fallback = {"critical": "nie odpowiada.", "warning": "wymaga uwagi.", "unknown": "brak wyniku sprawdzenia."}[row["ocena"]]
                reasons.append({"poziom": row["ocena"], "tekst": f"{row['nazwa']}: " + (" ".join(row["powody"]) or fallback)})
        for unit in units:
            if unit["ocena"] in ("critical", "warning"):
                reasons.append({"poziom": unit["ocena"], "tekst": f"Usługa {unit['jednostka']} ({unit['serwer']}) nie działa prawidłowo."})
        certificates = sorted((r for r in rows if isinstance(r["certyfikat_dni"], (int, float))), key=lambda r: r["certyfikat_dni"])
        certificate_level = rate_certificate(certificates[0]["certyfikat_dni"], self.settings.tls_warning_days, self.settings.tls_critical_days) if certificates else "ok"
        if certificate_level != "ok":
            reasons.append({"poziom": certificate_level, "tekst": f"Certyfikat {certificates[0]['nazwa']}: {_days_text(certificates[0]['certyfikat_dni'])}."})
        availability: dict[str, float | None] = {}
        for period in ("h24", "d7", "d30"):
            values = [r["dostepnosc"][period] for r in rows if isinstance(r["dostepnosc"].get(period), (int, float))]
            availability[period] = min(values) if values else None
        times = [r["czas_ms"] for r in rows if isinstance(r["czas_ms"], (int, float))]
        platform = self.catalog.platform(service.platform) if service.platform else None
        levels = [r["ocena"] for r in rows] + [u["ocena"] for u in units if u["ocena"] != NEUTRAL] + [certificate_level] + ([] if rows else ["unknown"])
        return {
            "id": service.id, "nazwa": service.name, "rodzaj": service.kind, "platforma": platform.id if platform else None, "platforma_nazwa": platform.name if platform else None,
            "opis": service.description, "adres": service.address, "protokol": service.protocol, "oczekiwanie": service.expectation, "stan": worst(levels), "powody": sorted(reasons, key=lambda r: -LEVELS[r["poziom"]])[:MAX_REASONS],
            "dostepnosc": availability, "odpowiedz_ms": max(times) if times else None,
            "certyfikat": {"min_dni": certificates[0]["certyfikat_dni"], "do": certificates[0]["certyfikat_do"], "host": certificates[0]["nazwa"], "ocena": certificate_level} if certificates else None,
            "cele": rows, "uslugi": units, "serwery": sorted({r["serwer"] for r in rows if r["serwer"]} | {u["serwer"] for u in units}),
        }


def _target_state_text(result: dict[str, Any] | None) -> str:
    return {"ok": "dziala", "uwaga": "uwaga", "blad": "awaria"}.get(str((result or {}).get("stan")), "nieznany")


def _unique_hosts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[Any] = set()
    unique = []
    for row in rows:
        key = (row["host"], row["certyfikat_do"])
        if key not in seen:
            seen.add(key)
            unique.append(row)
    return unique


def _unit_row(unit: dict[str, Any]) -> dict[str, Any]:
    keys = ("serwer", "jednostka", "stan", "pod_stan", "od", "restarty", "pamiec_b", "waznosc", "ocena", "uwaga", "autostart", "projekt", "dodatkowa")
    return {**{k: unit.get(k) for k in keys}, "opis": unit.get("opis_prosty") or unit.get("opis")}


def _container_row(container: dict[str, Any]) -> dict[str, Any]:
    keys = ("serwer", "nazwa", "obraz", "stan", "zdrowie", "od", "restarty", "pamiec_b", "projekt", "ocena", "restart_polityka", "oom", "porty")
    return {k: container.get(k) for k in keys}


def build(state: dict[str, Any], settings: PlatformsSettings | None = None, now: float | None = None) -> Model:
    """Model platform ze stanu zbiorczego obu serwerów; z niego `listing()`, `detail(id)` i `services()`."""
    return Model(state, settings, now)
