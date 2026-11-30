# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Cloudflare (API v4 i GraphQL Analytics): strefy, rekordy DNS, stan proxy, certyfikaty, workery, ruch i zablokowane żądania; zapis DNS tylko metodami `dns_record_*`.

Tokeny czyta usługa z `cloudflare.env` przy każdym wywołaniu. Plik ma kilka zmiennych (tokeny API, token zarządcy tokenów, identyfikatory konta), a nazwy
mogą się zmieniać, więc wybieramy zmienne z `TOKEN` albo `API_KEY` w nazwie, z pominięciem zarządców tokenów i identyfikatorów; każde zapytanie próbuje kolejnych
tokenów, aż któryś ma uprawnienia, i zapamiętuje nazwę (bez wartości) działającego tokenu dla danego rodzaju. Token zarządcy tokenów nie jest nigdy używany.
Zapis DNS (`dns_record_add`, `dns_record_change`, `dns_record_remove`) woła wyłącznie moduł akcji `cloud_dns_actions` po potwierdzeniu w oknie i haśle Danaco Official.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

from .cloud_http import CloudError, HttpRequest, Transport, error_from_status, read_env_file

API = "https://api.cloudflare.com/client/v4"
GRAPHQL = API + "/graphql"
TOKEN_NAME = re.compile(r"TOKEN|API_KEY", re.IGNORECASE)
MANAGER_NAME = re.compile(r"MANAGER|ZARZ|CREATOR|MINT|GLOBAL|ADMIN", re.IGNORECASE)
ACCOUNT_NAME = re.compile(r"ACCOUNT|KONT[AO]", re.IGNORECASE)
IDENTIFIER_NAME = re.compile(r"(?:^|_)ID(?:_|$)", re.IGNORECASE)
DENIED_CODES = {9109, 10000, 10001, 9106, 6003, 6102}
PAGE_SIZE = 100
MAX_PAGES = 5
WORKERS = 4
RECORD_LIMIT = 400
BLOCK_ACTIONS = ["block", "challenge", "jschallenge", "managed_challenge"]
STATUS_GROUPS = ("2xx", "3xx", "4xx", "5xx")
E_KANCELARIA = re.compile(r"kancelaria", re.IGNORECASE)


def status_group(code: Any) -> str | None:
    try:
        number = int(code)
    except (TypeError, ValueError):
        return None
    return f"{number // 100}xx" if 100 <= number < 600 else None


class CloudflareClient:
    def __init__(self, env_file: Path, transport: Transport, clock: Callable[[], float] = time.time, timeout_s: float = 20.0,
                 zone_limit: int = 40, warn_days: int = 30) -> None:
        self._env_file = env_file
        self._transport = transport
        self._clock = clock
        self._timeout_s = timeout_s
        self._zone_limit = zone_limit
        self._warn_days = warn_days
        self._good: dict[str, str] = {}
        self._dns_denied = False

    # --- tokeny i zapytania -----------------------------------------------------------------------------

    def _tokens(self) -> tuple[list[tuple[str, str]], list[str]]:
        values = read_env_file(self._env_file)
        tokens = [(name, value) for name, value in values.items()
                  if value and TOKEN_NAME.search(name) and not MANAGER_NAME.search(name) and not ACCOUNT_NAME.search(name) and not IDENTIFIER_NAME.search(name)]
        accounts = [value for name, value in values.items() if value and ACCOUNT_NAME.search(name) and re.fullmatch(r"[0-9a-f]{32}", value)]
        if not tokens:
            raise CloudError("chmura-brak-danych", f"W pliku {self._env_file} nie ma zmiennej z tokenem do odczytu (nazwa z TOKEN albo API_KEY, poza zarządcami tokenów).")
        return tokens, accounts

    def _send(self, method: str, url: str, token: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
        """Jedno zapytanie; `method` jest jawna (GET, POST, PATCH, PUT, DELETE), treść JSON tylko gdy `body` nie jest `None`."""
        headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        response = self._transport(HttpRequest(method, url, headers, data, timeout_s=self._timeout_s))
        return response.status, response.json()

    @staticmethod
    def _failure(status: int, data: Any) -> CloudError:
        errors = data.get("errors") if isinstance(data, dict) and isinstance(data.get("errors"), list) else []
        codes = {e.get("code") for e in errors if isinstance(e, dict)}
        message = next((str(e.get("message")) for e in errors if isinstance(e, dict) and e.get("message")), None)
        if status in (401, 403) or codes & DENIED_CODES:
            return error_from_status("Cloudflare", 403, message)
        return error_from_status("Cloudflare", status if status >= 400 else 502, message)

    def _request(self, kind: str, path: str, query: dict[str, str] | None = None, body: dict[str, Any] | None = None, method: str | None = None) -> Any:
        """Zapytanie z doborem tokenu: najpierw token zapamiętany dla `kind`, potem pozostałe; odmowa uprawnień przechodzi do następnego tokenu.
        Odmowa (403) niczego nie zmienia po stronie Cloudflare, więc próba kolejnego tokenu jest bezpieczna także przy zapisie; błąd inny niż odmowa kończy próby."""
        tokens, _ = self._tokens()
        first = self._good.get(kind)
        tokens.sort(key=lambda item: item[0] != first)
        verb = method or ("POST" if body is not None else "GET")
        url = (path if path.startswith("https://") else API + path) + (("?" + urlencode(query)) if query else "")
        denied: CloudError | None = None
        for name, token in tokens:
            status, data = self._send(verb, url, token, body)
            ok = isinstance(data, dict) and data.get("success") is True or (body is not None and isinstance(data, dict) and data.get("data") is not None)
            if 200 <= status < 300 and ok:
                self._good[kind] = name
                return data
            error = self._failure(status, data)
            if error.kod != "chmura-odmowa":
                raise error
            denied = error
        action = "zapisu" if verb != "GET" and path != GRAPHQL else "odczytu"
        raise CloudError("chmura-odmowa", f"Żaden token z {self._env_file.name} nie ma uprawnień do {action} „{kind}”. "
                         + (denied.komunikat if denied else ""), http=403)

    def _pages(self, kind: str, path: str, query: dict[str, str] | None = None, max_pages: int = MAX_PAGES) -> tuple[list[Any], int]:
        """Wszystkie strony wyniku (po 100) do `max_pages`; zwraca listę i łączną liczbę pozycji z `result_info`."""
        out: list[Any] = []
        total = 0
        for page in range(1, max_pages + 1):
            data = self._request(kind, path, {**(query or {}), "per_page": str(PAGE_SIZE), "page": str(page)})
            result = data.get("result")
            out += result if isinstance(result, list) else []
            info = data.get("result_info") if isinstance(data.get("result_info"), dict) else {}
            total = int(info.get("total_count") or len(out))
            if page >= int(info.get("total_pages") or 1):
                break
        return out, total

    def _section(self, loader: Callable[[], dict[str, Any]], path: str) -> dict[str, Any]:
        try:
            return {"stan": "ok", **loader()}
        except CloudError as error:
            if error.kod in ("chmura-limit", "chmura-niedostepny", "chmura-brak-danych"):
                raise
            return {"stan": "brak-uprawnien" if error.kod == "chmura-odmowa" else "blad", "komunikat": error.komunikat, "sciezka": path, "elementy": []}

    # --- strefy i rekordy -------------------------------------------------------------------------------

    @staticmethod
    def _zone_view(zone: dict[str, Any]) -> dict[str, Any]:
        account = zone.get("account") if isinstance(zone.get("account"), dict) else {}
        plan = zone.get("plan") if isinstance(zone.get("plan"), dict) else {}
        return {"id": zone.get("id"), "nazwa": zone.get("name"), "stan": zone.get("status"), "wstrzymana": bool(zone.get("paused")), "plan": plan.get("name"),
                "typ": zone.get("type"), "ns": zone.get("name_servers") if isinstance(zone.get("name_servers"), list) else [],
                "konto_id": account.get("id"), "konto": account.get("name"), "utworzono": (zone.get("created_on") or "")[:10] or None}

    def zones(self) -> list[dict[str, Any]]:
        listed, _ = self._pages("strefy", "/zones")
        return sorted((self._zone_view(z) for z in listed if isinstance(z, dict) and z.get("id")), key=lambda z: z["nazwa"] or "")[:self._zone_limit]

    @staticmethod
    def _record_view(record: dict[str, Any]) -> dict[str, Any]:
        kind = record.get("type")
        proxiable = kind in ("A", "AAAA", "CNAME")
        ttl = record.get("ttl")
        return {"id": record.get("id"), "typ": kind, "nazwa": record.get("name"), "wartosc": str(record.get("content") or "")[:2048], "proxy": bool(record.get("proxied")) if proxiable else None,
                "ttl": "auto" if ttl == 1 else ttl, "priorytet": record.get("priority"), "komentarz": (record.get("comment") or "")[:120] or None}

    def records(self, zone_id: str, full: bool = False) -> dict[str, Any]:
        """Rekordy DNS strefy (tylko odczyt): pierwsza strona dla przeglądu, do 500 rekordów dla widoku strefy; z nich stan proxy."""
        listed, total = self._pages("dns", f"/zones/{quote(zone_id, safe='')}/dns_records", max_pages=MAX_PAGES if full else 1)
        views = [self._record_view(r) for r in listed if isinstance(r, dict)]
        by_type: dict[str, int] = {}
        for view in views:
            by_type[view["typ"]] = by_type.get(view["typ"], 0) + 1
        proxiable = [v for v in views if v["proxy"] is not None]
        return {"liczba": total, "wczytano": len(views), "obciete": total > len(views), "wg_typu": dict(sorted(by_type.items())),
                "proxy": {"wlaczone": sum(1 for v in proxiable if v["proxy"]), "wylaczone": sum(1 for v in proxiable if not v["proxy"])},
                "rekordy": views[:RECORD_LIMIT] if full else []}

    def certificates(self, zone_id: str) -> list[dict[str, Any]]:
        packs, _ = self._pages("certyfikaty", f"/zones/{quote(zone_id, safe='')}/ssl/certificate_packs", {"status": "all"}, max_pages=1)
        now = self._clock()
        out = []
        for pack in packs:
            if not isinstance(pack, dict):
                continue
            expiries = []
            for cert in pack.get("certificates") or []:
                if isinstance(cert, dict) and isinstance(cert.get("expires_on"), str):
                    try:
                        expiries.append(datetime.fromisoformat(cert["expires_on"].replace("Z", "+00:00")))
                    except ValueError:
                        pass
            expires = min(expiries) if expiries else None
            days = None if expires is None else int((expires.timestamp() - now) // 86400)
            out.append({"id": pack.get("id"), "typ": pack.get("type"), "hosty": [str(h) for h in (pack.get("hosts") or [])][:12], "stan": pack.get("status"),
                        "ca": pack.get("certificate_authority"), "wygasa": expires.date().isoformat() if expires else None, "dni_do": days,
                        "ocena": "brak-daty" if days is None else ("wygasl" if days < 0 else ("wkrotce" if days <= self._warn_days else "ok"))})
        return out

    def ssl_settings(self, zone_id: str) -> dict[str, Any]:
        settings: dict[str, Any] = {}
        for key in ("ssl", "always_use_https", "min_tls_version"):
            try:
                result = self._request("ustawienia", f"/zones/{quote(zone_id, safe='')}/settings/{key}").get("result")
                settings[key] = result.get("value") if isinstance(result, dict) else None
            except CloudError as error:
                if error.kod in ("chmura-limit", "chmura-niedostepny", "chmura-brak-danych"):
                    raise
                settings[key] = None
        return settings

    def routes(self, zone_id: str) -> list[dict[str, Any]]:
        routes, _ = self._pages("workery", f"/zones/{quote(zone_id, safe='')}/workers/routes", max_pages=1)
        return [{"wzorzec": r.get("pattern"), "worker": r.get("script")} for r in routes if isinstance(r, dict)]

    # --- workery, analityka, koszty -------------------------------------------------------------------

    def workers(self, account_ids: list[str]) -> dict[str, Any]:
        def load() -> dict[str, Any]:
            items: list[dict[str, Any]] = []
            for account in account_ids[:3]:
                scripts, _ = self._pages("workery", f"/accounts/{quote(account, safe='')}/workers/scripts", max_pages=1)
                for script in scripts:
                    if isinstance(script, dict) and script.get("id"):
                        items.append({"nazwa": script["id"], "konto_id": account, "zmieniono": (script.get("modified_on") or "")[:19] or None,
                                      "utworzono": (script.get("created_on") or "")[:10] or None, "model": script.get("usage_model"),
                                      "e_kancelaria": bool(E_KANCELARIA.search(str(script["id"])))})
            return {"elementy": sorted(items, key=lambda w: w["nazwa"])}
        return self._section(load, "/accounts/*/workers/scripts")

    def _graphql(self, query: str, variables: dict[str, Any]) -> Any:
        data = self._request("analityka", GRAPHQL, body={"query": query, "variables": variables})
        errors = data.get("errors") if isinstance(data, dict) else None
        if errors and not (data.get("data") or {}).get("viewer"):
            message = next((str(e.get("message")) for e in errors if isinstance(e, dict) and e.get("message")), "błąd zapytania")
            if "authz" in message.lower() or "permission" in message.lower() or "not authorized" in message.lower():
                raise error_from_status("Cloudflare Analytics", 403, message)
            raise CloudError("chmura-blad", f"Cloudflare Analytics: {message[:160]}.")
        return (data.get("data") or {}).get("viewer") or {}

    def analytics(self, zone_ids: list[str], names: dict[str, str]) -> dict[str, Any]:
        """Ruch (dziś i 7 dni, z kodami odpowiedzi) i żądania zablokowane w ostatniej dobie; jedno zapytanie GraphQL na rodzaj danych dla wszystkich stref."""
        def load() -> dict[str, Any]:
            now = datetime.fromtimestamp(self._clock(), timezone.utc)
            today = now.date()
            traffic_query = ("query Traffic($zones: [string!], $from: Date!, $to: Date!) { viewer { zones(filter: {zoneTag_in: $zones}) { zoneTag "
                             "httpRequests1dGroups(limit: 10, filter: {date_geq: $from, date_leq: $to}, orderBy: [date_ASC]) { dimensions { date } "
                             "sum { requests cachedRequests bytes cachedBytes threats responseStatusMap { edgeResponseStatus requests } } } } } }")
            viewer = self._graphql(traffic_query, {"zones": zone_ids, "from": (today - timedelta(days=6)).isoformat(), "to": today.isoformat()})
            zones: dict[str, dict[str, Any]] = {}
            total = {"zapytania": 0, "z_pamieci": 0, "bajty": 0, "zagrozenia": 0, "kody": dict.fromkeys(STATUS_GROUPS, 0)}
            today_sum = {"zapytania": 0, "z_pamieci": 0, "bajty": 0, "zagrozenia": 0}
            for zone in viewer.get("zones") or []:
                zone_total = {"zapytania": 0, "z_pamieci": 0, "bajty": 0, "zagrozenia": 0}
                for group in zone.get("httpRequests1dGroups") or []:
                    sums = group.get("sum") or {}
                    row = {"zapytania": sums.get("requests") or 0, "z_pamieci": sums.get("cachedRequests") or 0, "bajty": sums.get("bytes") or 0, "zagrozenia": sums.get("threats") or 0}
                    for key, value in row.items():
                        zone_total[key] += value
                        total[key] += value
                        if (group.get("dimensions") or {}).get("date") == today.isoformat():
                            today_sum[key] += value
                    for status in sums.get("responseStatusMap") or []:
                        bucket = status_group(status.get("edgeResponseStatus"))
                        if bucket in total["kody"]:
                            total["kody"][bucket] += status.get("requests") or 0
                zones[zone.get("zoneTag")] = zone_total
            blocked_query = ("query Blocked($zones: [string!], $from: Time!, $to: Time!, $actions: [string!]) { viewer { zones(filter: {zoneTag_in: $zones}) { zoneTag "
                             "firewallEventsAdaptiveGroups(limit: 50, filter: {datetime_geq: $from, datetime_leq: $to, action_in: $actions}, orderBy: [count_DESC]) "
                             "{ count dimensions { action source } } } } }")
            blocked: dict[str, Any]
            try:
                viewer = self._graphql(blocked_query, {"zones": zone_ids, "from": (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                     "to": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "actions": BLOCK_ACTIONS})
                by_action: dict[str, int] = {}
                by_source: dict[str, int] = {}
                per_zone: list[dict[str, Any]] = []
                for zone in viewer.get("zones") or []:
                    count = 0
                    for group in zone.get("firewallEventsAdaptiveGroups") or []:
                        number = int(group.get("count") or 0)
                        count += number
                        dims = group.get("dimensions") or {}
                        by_action[str(dims.get("action"))] = by_action.get(str(dims.get("action")), 0) + number
                        by_source[str(dims.get("source"))] = by_source.get(str(dims.get("source")), 0) + number
                    per_zone.append({"strefa": names.get(zone.get("zoneTag"), zone.get("zoneTag")), "liczba": count})
                blocked = {"stan": "ok", "okres": "24 h", "liczba": sum(by_action.values()), "wg_akcji": [{"dzialanie": k, "liczba": v} for k, v in sorted(by_action.items(), key=lambda x: -x[1])],
                           "wg_zrodla": [{"zrodlo": k, "liczba": v} for k, v in sorted(by_source.items(), key=lambda x: -x[1])[:6]],
                           "wg_stref": sorted(per_zone, key=lambda z: -z["liczba"])}
            except CloudError as error:
                if error.kod in ("chmura-limit", "chmura-niedostepny", "chmura-brak-danych"):
                    raise
                blocked = {"stan": "brak-uprawnien" if error.kod == "chmura-odmowa" else "blad", "komunikat": error.komunikat}
            per_zone_traffic = [{"strefa": names.get(tag, tag), **values} for tag, values in sorted(zones.items(), key=lambda x: -x[1]["zapytania"])]
            return {"okres": "7 dni (UTC)", "ruch": {"dzisiaj": today_sum, "siedem_dni": total, "wg_stref": per_zone_traffic}, "zablokowane": blocked}
        return self._section(load, "graphql")

    def costs(self, account_ids: list[str]) -> dict[str, Any]:
        """Koszty z subskrypcji konta (cena planu w walucie dostawcy, przeliczona na miesiąc); bez uprawnień sekcja mówi, że API ich nie podaje."""
        def load() -> dict[str, Any]:
            items: list[dict[str, Any]] = []
            for account in account_ids[:3]:
                subscriptions = self._request("koszty", f"/accounts/{quote(account, safe='')}/subscriptions").get("result") or []
                for sub in subscriptions:
                    if not isinstance(sub, dict) or sub.get("state") not in (None, "Paid", "Trial", "Provisioned"):
                        continue
                    price = sub.get("price")
                    if not isinstance(price, (int, float)):
                        continue
                    frequency = str(sub.get("frequency") or "monthly").lower()
                    monthly = {"yearly": price / 12, "quarterly": price / 3, "weekly": price * 52 / 12}.get(frequency, price)
                    plan = sub.get("rate_plan") if isinstance(sub.get("rate_plan"), dict) else {}
                    items.append({"pozycja": plan.get("public_name") or (sub.get("product") or {}).get("name") or sub.get("id"), "kwota": round(float(monthly), 2),
                                  "waluta": sub.get("currency") or plan.get("currency"), "okres": frequency})
            return {"elementy": items, "suma": round(sum(i["kwota"] for i in items), 2) if items else 0.0}
        return self._section(load, "/accounts/*/subscriptions")

    # --- przeglądy ---------------------------------------------------------------------------------------------

    def overview(self) -> dict[str, Any]:
        """Przegląd razem z analityką (testy i proste wywołania); strona składa je osobno, żeby analityka miała własny czas ważności."""
        base = self.base_overview()
        zones = base["strefy"]
        base["analityka"] = self.analytics([z["id"] for z in zones], {z["id"]: z["nazwa"] for z in zones}) if zones else {"stan": "ok", "okres": "7 dni (UTC)", "ruch": None, "zablokowane": None}
        return base

    def base_overview(self) -> dict[str, Any]:
        _, env_accounts = self._tokens()
        zones = self.zones()

        def zone_records(zone: dict[str, Any]) -> dict[str, Any] | None:
            try:
                return self.records(zone["id"])
            except CloudError as error:
                if error.kod in ("chmura-limit", "chmura-niedostepny", "chmura-brak-danych"):
                    raise
                return {"blad": error.komunikat}

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for zone, records in zip(zones, pool.map(zone_records, zones), strict=True):
                zone["dns"] = records
        accounts = list(dict.fromkeys([z["konto_id"] for z in zones if z["konto_id"]] + env_accounts))
        return {"dostawca": "cloudflare", "zapis_dns": "za-zgoda", "strefy": zones, "workery": self.workers(accounts), "koszty": self.costs(accounts),
                "konta": [{"id": a, "nazwa": next((z["konto"] for z in zones if z["konto_id"] == a), None)} for a in accounts]}

    def zone_detail(self, zone_id: str) -> dict[str, Any]:
        """Widok jednej strefy: wszystkie rekordy DNS (do 500), certyfikaty, ustawienia SSL i trasy workerów."""
        zone = next((z for z in self.zones() if z["id"] == zone_id), None)
        if zone is None:
            raise CloudError("chmura-nie-ma", "Nie ma takiej strefy w koncie Cloudflare.")

        def part(loader: Callable[[], Any], empty: Any) -> dict[str, Any]:
            try:
                return {"stan": "ok", "dane": loader()}
            except CloudError as error:
                if error.kod in ("chmura-limit", "chmura-niedostepny", "chmura-brak-danych"):
                    raise
                return {"stan": "brak-uprawnien" if error.kod == "chmura-odmowa" else "blad", "komunikat": error.komunikat, "dane": empty}

        return {"strefa": zone, "dns": part(lambda: self.records(zone_id, full=True), {}), "certyfikaty": part(lambda: self.certificates(zone_id), []),
                "ustawienia": part(lambda: self.ssl_settings(zone_id), {}), "trasy": part(lambda: self.routes(zone_id), []), "zapis_dns": "za-zgoda"}

    # --- zapis DNS: tylko przez akcje z potwierdzeniem i hasłem (`cloud_dns_actions`); strona nie ma innej drogi do zapisu --------------

    record_view = staticmethod(_record_view)

    def dns_capability(self) -> dict[str, Any]:
        """Czy któryś token z pliku ma prawo edycji DNS: `GET /user/tokens/verify` (stan i data ważności) i, jeśli token może czytać własne polityki,
        nazwy grup uprawnień (szukamy „DNS Write”). Tylko odczyt; nazwy zmiennych tak, wartości nigdy. Stany: `tak`, `nie`, `nieznane` (uprawnień tokenu nie da się odczytać;
        pierwsza odmowa przy zapisie przestawia stan na `nie`)."""
        tokens, _ = self._tokens()
        found: list[dict[str, Any]] = []
        for name, token in tokens:
            status, data = self._send("GET", API + "/user/tokens/verify", token)
            result = data.get("result") if isinstance(data, dict) else None
            if status != 200 or not isinstance(result, dict) or result.get("status") != "active":
                continue
            expires = str(result.get("expires_on") or "")[:10] or None
            days = None
            if expires:
                try:
                    days = int((datetime.fromisoformat(expires).replace(tzinfo=timezone.utc).timestamp() - self._clock()) // 86400)
                except ValueError:
                    days = None
            groups: list[str] | None = None
            if isinstance(result.get("id"), str):
                status2, details = self._send("GET", API + "/user/tokens/" + quote(result["id"], safe=""), token)
                policies = (details.get("result") or {}).get("policies") if status2 == 200 and isinstance(details, dict) else None
                if isinstance(policies, list):
                    groups = [str(g.get("name")) for p in policies if isinstance(p, dict) for g in p.get("permission_groups") or [] if isinstance(g, dict)]
            found.append({"token": name, "wygasa": expires, "dni_do_wygasniecia": days, "grupy": groups})
        if self._dns_denied:
            return {"stan": "nie", "powod": "Token bez prawa edycji DNS: Cloudflare odmówił ostatniego zapisu.", "token": None, "wygasa": None, "dni_do_wygasniecia": None}
        if not found:
            return {"stan": "nie", "powod": "Żaden token z pliku kluczy nie jest aktywny.", "token": None, "wygasa": None, "dni_do_wygasniecia": None}
        with_dns = [f for f in found if f["grupy"] is not None and any("DNS" in g and "Write" in g for g in f["grupy"])]
        if with_dns:
            best = with_dns[0]
            return {"stan": "tak", "powod": None, "token": best["token"], "wygasa": best["wygasa"], "dni_do_wygasniecia": best["dni_do_wygasniecia"]}
        if all(f["grupy"] is not None for f in found):
            return {"stan": "nie", "powod": "Token bez prawa edycji DNS (brak uprawnienia „DNS Write”).", "token": None, "wygasa": None, "dni_do_wygasniecia": None}
        first = found[0]
        return {"stan": "nieznane", "powod": "Nie da się odczytać uprawnień tokenu; prawo edycji DNS wyjdzie przy pierwszym zapisie.", "token": first["token"],
                "wygasa": first["wygasa"], "dni_do_wygasniecia": first["dni_do_wygasniecia"]}

    def zone_name(self, zone_id: str) -> str:
        result = self._request("strefy", f"/zones/{quote(zone_id, safe='')}").get("result")
        if not isinstance(result, dict) or not result.get("name"):
            raise CloudError("chmura-nie-ma", "Nie ma takiej strefy w koncie Cloudflare.")
        return str(result["name"])

    def dns_record_get(self, zone_id: str, record_id: str) -> dict[str, Any]:
        """Rekord DNS po identyfikatorze (surowa odpowiedź Cloudflare bez ścinania wartości); brak rekordu to `chmura-nie-ma`."""
        result = self._request("dns", f"/zones/{quote(zone_id, safe='')}/dns_records/{quote(record_id, safe='')}").get("result")
        if not isinstance(result, dict) or not result.get("id"):
            raise CloudError("chmura-nie-ma", "Nie ma takiego rekordu DNS w tej strefie.")
        return result

    def _dns_write(self, method: str, path: str, body: dict[str, Any] | None) -> dict[str, Any]:
        try:
            data = self._request("dns-zapis", path, body=body, method=method)
        except CloudError as error:
            if error.kod == "chmura-odmowa":
                self._dns_denied = True
                raise CloudError("chmura-odmowa", "Token bez prawa edycji DNS: Cloudflare odmówił zapisu. Utwórz token z uprawnieniem „Zone → DNS → Edit” i wpisz go w pliku kluczy.", http=403) from None
            raise
        self._dns_denied = False
        result = data.get("result")
        return result if isinstance(result, dict) else {}

    def dns_record_add(self, zone_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._dns_write("POST", f"/zones/{quote(zone_id, safe='')}/dns_records", payload)

    def dns_record_change(self, zone_id: str, record_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._dns_write("PATCH", f"/zones/{quote(zone_id, safe='')}/dns_records/{quote(record_id, safe='')}", payload)

    def dns_record_remove(self, zone_id: str, record_id: str) -> dict[str, Any]:
        return self._dns_write("DELETE", f"/zones/{quote(zone_id, safe='')}/dns_records/{quote(record_id, safe='')}", None)
