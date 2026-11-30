# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Odczyt usług OVH (API v1, podpis `$1$`): serwery dedykowane i VPS, domeny, udziały NAS-HA, Veeam Cloud Connect, magazyny Public Cloud i rachunki.

Klucze (`OVH_ENDPOINT`, `OVH_AK`, `OVH_AS`, `OVH_CK`) czyta usługa z pliku `ovh.env` przy każdym wywołaniu; do odpowiedzi trafiają tylko dane usług.
Klucz konsumenta ma prawa do wskazanych ścieżek; ścieżka bez prawa daje sekcję ze stanem „brak uprawnień” i nazwą ścieżki, a nie błąd całej strony.
Moduł tylko czyta (GET); nic w OVH nie jest tworzone, odnawiane ani usuwane.
"""

from __future__ import annotations

import hashlib
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

from .cloud_http import CloudError, HttpRequest, Transport, error_from_status, read_env_file, require

ENDPOINTS = {
    "ovh-eu": "https://eu.api.ovh.com/1.0", "ovh-ca": "https://ca.api.ovh.com/1.0", "ovh-us": "https://api.us.ovhcloud.com/1.0",
    "kimsufi-eu": "https://eu.api.kimsufi.com/1.0", "kimsufi-ca": "https://ca.api.kimsufi.com/1.0",
    "soyoustart-eu": "https://eu.api.soyoustart.com/1.0", "soyoustart-ca": "https://ca.api.soyoustart.com/1.0",
}
CENTERS = {
    "gra": "Gravelines", "sbg": "Strasburg", "rbx": "Roubaix", "bhs": "Beauharnois", "fra": "Frankfurt", "waw": "Warszawa", "lon": "Londyn",
    "sgp": "Singapur", "syd": "Sydney", "vin": "Vint Hill", "hil": "Hillsboro", "mum": "Mumbai", "lim": "Limburg", "eri": "Erith", "par": "Paryż",
}
GIB = 1024 ** 3
BILL_WINDOW_DAYS = 190
MAX_BILLS = 24
TIME_REFRESH_S = 600
WORKERS = 4
PATHS = {
    "dedicated": "/dedicated/server", "vps": "/vps", "domain": "/domain", "nasha": "/dedicated/nasha", "veeam": "/veeamCloudConnect",
    "cloud": "/cloud/project", "bills": "/me/bill",
}


def center_label(code: str | None) -> str | None:
    """„sbg3” → „Strasburg (SBG3)”, „Region OpenStack: os-gra3” → „Gravelines (GRA3)”; nieznany kod zostaje dużymi literami."""
    if not code:
        return None
    text = str(code).strip()
    found = re.search(r"\b(" + "|".join(CENTERS) + r")(\d*)\b", text.lower())
    return f"{CENTERS[found.group(1)]} ({found.group(0).upper()})" if found else text.upper()


def _parse_date(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def renewal_view(info: Any, now: float, warn_days: int) -> dict[str, Any]:
    """Odnowienie z `serviceInfos`: data wygaśnięcia, dni do niej, odnowienie automatyczne i ocena (ok / wkrotce / wygasla / brak-daty)."""
    info = info if isinstance(info, dict) else {}
    expires = _parse_date(info.get("expiration"))
    renew = info.get("renew") if isinstance(info.get("renew"), dict) else {}
    days = None if expires is None else int((expires.timestamp() - now) // 86400)
    status = "brak-daty" if days is None else ("wygasla" if days < 0 else ("wkrotce" if days <= warn_days else "ok"))
    return {"wygasa": expires.date().isoformat() if expires else None, "dni_do": days, "ocena": status, "automatyczne": bool(renew.get("automatic")),
            "usun_przy_wygasnieciu": bool(renew.get("deleteAtExpiration")), "stan_uslugi": info.get("status"),
            "utworzono": (_parse_date(info.get("creation")) or datetime.fromtimestamp(0, timezone.utc)).date().isoformat() if info.get("creation") else None}


class OvhClient:
    def __init__(self, env_file: Path, transport: Transport, clock: Callable[[], float] = time.time, timeout_s: float = 20.0,
                 item_limit: int = 60, warn_days: int = 30) -> None:
        self._env_file = env_file
        self._transport = transport
        self._clock = clock
        self._timeout_s = timeout_s
        self._item_limit = item_limit
        self._warn_days = warn_days
        self._delta: tuple[float, float] | None = None  # (czas serwera − czas lokalny, kiedy zmierzono)
        self._lock = threading.Lock()

    # --- zapytania ----------------------------------------------------------------------------------

    def _credentials(self) -> tuple[str, str, str, str]:
        values = read_env_file(self._env_file)
        endpoint, app_key, app_secret, consumer = require(values, ("OVH_ENDPOINT", "OVH_AK", "OVH_AS", "OVH_CK"), self._env_file)
        base = endpoint if endpoint.startswith("https://") else ENDPOINTS.get(endpoint)
        if base is None:
            raise CloudError("chmura-brak-danych", f"OVH_ENDPOINT w {self._env_file} ma nieznaną wartość (oczekiwane: {', '.join(ENDPOINTS)}).")
        return base.rstrip("/"), app_key, app_secret, consumer

    def _server_time(self, base: str) -> int:
        with self._lock:
            now = self._clock()
            if self._delta is None or now - self._delta[1] > TIME_REFRESH_S:
                response = self._transport(HttpRequest("GET", base + "/auth/time", {"Accept": "application/json"}, timeout_s=self._timeout_s))
                if response.status != 200:
                    raise error_from_status("OVH", response.status)
                try:
                    self._delta = (int(response.json()) - now, now)
                except (TypeError, ValueError):
                    raise CloudError("chmura-blad", "OVH zwrócił niepoprawny czas serwera.") from None
            return int(now + self._delta[0])

    def get(self, path: str, query: dict[str, str] | None = None) -> Any:
        base, app_key, app_secret, consumer = self._credentials()
        url = base + path + (("?" + urlencode(query)) if query else "")
        stamp = str(self._server_time(base))
        signature = "$1$" + hashlib.sha1("+".join((app_secret, consumer, "GET", url, "", stamp)).encode()).hexdigest()
        response = self._transport(HttpRequest("GET", url, {
            "Accept": "application/json", "X-Ovh-Application": app_key, "X-Ovh-Consumer": consumer, "X-Ovh-Timestamp": stamp, "X-Ovh-Signature": signature,
        }, timeout_s=self._timeout_s))
        data = response.json()
        if 200 <= response.status < 300:
            return data
        detail = data.get("message") if isinstance(data, dict) and isinstance(data.get("message"), str) else None
        raise error_from_status("OVH", response.status, detail)

    def _section(self, name: str, path: str, loader: Callable[[], Any]) -> dict[str, Any]:
        """Wynik sekcji; brak prawa klucza albo błąd dostawcy dla jednej ścieżki nie psuje pozostałych sekcji."""
        try:
            return {"stan": "ok", **loader()}
        except CloudError as error:
            if error.kod in ("chmura-limit", "chmura-niedostepny", "chmura-brak-danych"):
                raise
            state = "brak-uprawnien" if error.kod == "chmura-odmowa" else ("brak-uslugi" if error.kod == "chmura-nie-ma" else "blad")
            return {"stan": state, "komunikat": error.komunikat, "sciezka": path, "elementy": []}

    def _map(self, function: Callable[[str], Any], names: list[str]) -> list[Any]:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            return list(pool.map(function, names))

    def _names(self, path: str) -> list[str]:
        names = self.get(path)
        return sorted(str(n) for n in names)[:self._item_limit] if isinstance(names, list) else []

    # --- sekcje ---------------------------------------------------------------------------------------

    def _dedicated_item(self, name: str) -> dict[str, Any]:
        detail = self.get(f"/dedicated/server/{quote(name, safe='')}")
        detail = detail if isinstance(detail, dict) else {}
        try:
            renewal = renewal_view(self.get(f"/dedicated/server/{quote(name, safe='')}/serviceInfos"), self._clock(), self._warn_days)
        except CloudError as error:
            if error.kod in ("chmura-limit", "chmura-niedostepny"):
                raise
            renewal = {"ocena": "brak-danych", "blad": error.komunikat}
        return {"rodzaj": "dedykowany", "id": name, "nazwa": detail.get("reverse") or name, "stan": detail.get("state") or "nieznany",
                "centrum": center_label(detail.get("datacenter")), "ip": detail.get("ip"), "system": detail.get("os"),
                "model": detail.get("commercialRange") or detail.get("rack"), "monitoring": detail.get("monitoring"), "odnowienie": renewal}

    def _vps_item(self, name: str) -> dict[str, Any]:
        detail = self.get(f"/vps/{quote(name, safe='')}")
        detail = detail if isinstance(detail, dict) else {}
        try:
            renewal = renewal_view(self.get(f"/vps/{quote(name, safe='')}/serviceInfos"), self._clock(), self._warn_days)
        except CloudError as error:
            if error.kod in ("chmura-limit", "chmura-niedostepny"):
                raise
            renewal = {"ocena": "brak-danych", "blad": error.komunikat}
        model = detail.get("model") if isinstance(detail.get("model"), dict) else {}
        return {"rodzaj": "vps", "id": name, "nazwa": detail.get("displayName") or name, "stan": detail.get("state") or "nieznany",
                "centrum": center_label(detail.get("zone")), "ip": None, "system": detail.get("distribution", {}).get("name") if isinstance(detail.get("distribution"), dict) else None,
                "model": model.get("name") or detail.get("offerType"), "vcore": detail.get("vcore"), "pamiec_mb": detail.get("memoryLimit"), "odnowienie": renewal}

    def servers(self) -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        states: dict[str, Any] = {}
        for key, path, builder in (("dedykowane", PATHS["dedicated"], self._dedicated_item), ("vps", PATHS["vps"], self._vps_item)):
            section = self._section(key, path, lambda path=path, builder=builder: {"elementy": self._map(builder, self._names(path))})
            states[key] = {k: v for k, v in section.items() if k != "elementy"}
            items += section.get("elementy", [])
        return {"elementy": items, "podsekcje": states}

    def _domain_item(self, name: str) -> dict[str, Any]:
        renewal = renewal_view(self.get(f"/domain/{quote(name, safe='')}/serviceInfos"), self._clock(), self._warn_days)
        return {"nazwa": name, "odnowienie": renewal}

    def domains(self) -> dict[str, Any]:
        return self._section("domeny", PATHS["domain"], lambda: {"elementy": sorted(self._map(self._domain_item, self._names(PATHS["domain"])),
                                                                                    key=lambda d: (d["odnowienie"].get("dni_do") is None, d["odnowienie"].get("dni_do") or 0))})

    def _use_view(self, value: Any) -> int | None:
        if isinstance(value, dict) and isinstance(value.get("value"), (int, float)):
            unit = str(value.get("unit") or "GB").upper()
            factor = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": GIB, "TB": 1024 ** 4}.get(unit, GIB)
            return int(value["value"] * factor)
        return None

    def _nasha_item(self, name: str) -> dict[str, Any]:
        quoted = quote(name, safe="")
        detail = self.get(f"/dedicated/nasha/{quoted}")
        detail = detail if isinstance(detail, dict) else {}
        partitions: list[dict[str, Any]] = []
        for partition in sorted(str(p) for p in (self.get(f"/dedicated/nasha/{quoted}/partition") or []))[:self._item_limit]:
            info = self.get(f"/dedicated/nasha/{quoted}/partition/{quote(partition, safe='')}")
            info = info if isinstance(info, dict) else {}
            total = int(info["size"] * GIB) if isinstance(info.get("size"), (int, float)) else None
            used = snapshots = None
            try:
                usage = self.get(f"/dedicated/nasha/{quoted}/partition/{quote(partition, safe='')}/use")
                usage = usage if isinstance(usage, dict) else {}
                used, snapshots = self._use_view(usage.get("used")), self._use_view(usage.get("usedbysnapshots"))
                total = self._use_view(usage.get("size")) or total
            except CloudError as error:
                if error.kod in ("chmura-limit", "chmura-niedostepny"):
                    raise
            occupied = None if used is None else used + (snapshots or 0)
            partitions.append({"nazwa": partition, "opis": info.get("partitionDescription"), "protokol": info.get("protocol"), "rozmiar_b": total,
                               "uzyte_b": occupied, "migawki_b": snapshots,
                               "uzycie_proc": round(occupied * 100 / total, 1) if occupied is not None and total else None})
        size = int(detail["zpoolSize"] * GIB) if isinstance(detail.get("zpoolSize"), (int, float)) else None
        used_total = sum(p["uzyte_b"] or 0 for p in partitions) if any(p["uzyte_b"] is not None for p in partitions) else None
        return {"rodzaj": "nasha", "id": name, "nazwa": detail.get("customName") or name, "centrum": center_label(detail.get("datacenter")),
                "dysk": detail.get("diskType"), "rozmiar_b": size, "uzyte_b": used_total,
                "uzycie_proc": round(used_total * 100 / size, 1) if used_total is not None and size else None, "partycje": partitions}

    def _veeam_item(self, name: str) -> dict[str, Any]:
        quoted = quote(name, safe="")
        detail = self.get(f"/veeamCloudConnect/{quoted}")
        detail = detail if isinstance(detail, dict) else {}
        usage: dict[str, Any] = {}
        try:
            raw = self.get(f"/veeamCloudConnect/{quoted}/usage")
            usage = raw if isinstance(raw, dict) else {}
        except CloudError as error:
            if error.kod in ("chmura-limit", "chmura-niedostepny"):
                raise
        quota = next((v for k, v in usage.items() if "quota" in k.lower() and isinstance(v, (int, float))), None)
        used = next((v for k, v in usage.items() if k.lower() in ("usage", "used", "usedspace") and isinstance(v, (int, float))), None)
        total, occupied = (int(quota * GIB) if quota is not None else None), (int(used * GIB) if used is not None else None)
        return {"rodzaj": "veeam", "id": name, "nazwa": name, "centrum": center_label(detail.get("location") or detail.get("region")),
                "oferta": detail.get("productOffer"), "rozmiar_b": total, "uzyte_b": occupied,
                "uzycie_proc": round(occupied * 100 * 1.0 / total, 1) if occupied is not None and total else None, "partycje": []}

    def _cloud_storage(self, project: str) -> list[dict[str, Any]]:
        quoted = quote(project, safe="")
        out = []
        for container in (self.get(f"/cloud/project/{quoted}/storage") or [])[:self._item_limit]:
            if isinstance(container, dict):
                out.append({"rodzaj": "obiektowy", "id": f"{project}/{container.get('name')}", "nazwa": container.get("name"), "centrum": center_label(container.get("region")),
                            "uzyte_b": container.get("storedBytes") if isinstance(container.get("storedBytes"), int) else None,
                            "obiektow": container.get("storedObjects") if isinstance(container.get("storedObjects"), int) else None, "partycje": []})
        return out

    def storage(self) -> dict[str, Any]:
        """Udziały NAS-HA (zajętość partycji), Veeam Cloud Connect i kontenery Public Cloud; każda rodzina ma własny stan."""
        items: list[dict[str, Any]] = []
        states: dict[str, Any] = {}
        families = (("nas-ha", PATHS["nasha"], lambda: self._map(self._nasha_item, self._names(PATHS["nasha"]))),
                    ("veeam", PATHS["veeam"], lambda: self._map(self._veeam_item, self._names(PATHS["veeam"]))),
                    ("public-cloud", PATHS["cloud"], lambda: [x for p in self._names(PATHS["cloud"])[:3] for x in self._cloud_storage(p)]))
        for key, path, loader in families:
            section = self._section(key, path, lambda loader=loader: {"elementy": loader()})
            states[key] = {k: v for k, v in section.items() if k != "elementy"}
            items += section.get("elementy", [])
        return {"elementy": items, "podsekcje": states}

    def _bill(self, bill_id: str) -> dict[str, Any]:
        bill = self.get(f"/me/bill/{quote(bill_id, safe='')}")
        bill = bill if isinstance(bill, dict) else {}
        price = bill.get("priceWithTax") if isinstance(bill.get("priceWithTax"), dict) else {}
        return {"id": bill_id, "data": (_parse_date(bill.get("date")) or datetime.fromtimestamp(0, timezone.utc)).date().isoformat() if bill.get("date") else None,
                "kwota": price.get("value") if isinstance(price.get("value"), (int, float)) else None, "waluta": price.get("currencyCode"),
                "pdf": bill.get("pdfUrl") if isinstance(bill.get("pdfUrl"), str) and bill["pdfUrl"].startswith("https://") else None}

    def bills(self) -> dict[str, Any]:
        """Rachunki z ostatnich ~6 miesięcy i suma za miesiąc (kwota z VAT, osobno dla każdej waluty)."""
        def load() -> dict[str, Any]:
            since = (datetime.fromtimestamp(self._clock(), timezone.utc) - timedelta(days=BILL_WINDOW_DAYS)).date().isoformat()
            ids = self.get(PATHS["bills"], {"date.from": since})
            ids = sorted(str(i) for i in ids)[-MAX_BILLS:] if isinstance(ids, list) else []
            bills = sorted(self._map(self._bill, ids), key=lambda b: b["data"] or "", reverse=True)
            months: dict[tuple[str, str], dict[str, Any]] = {}
            for bill in bills:
                if bill["data"] and bill["kwota"] is not None:
                    entry = months.setdefault((bill["data"][:7], bill["waluta"] or ""), {"miesiac": bill["data"][:7], "waluta": bill["waluta"], "suma": 0.0, "rachunkow": 0})
                    entry["suma"] = round(entry["suma"] + bill["kwota"], 2)
                    entry["rachunkow"] += 1
            return {"elementy": bills, "miesiecznie": sorted(months.values(), key=lambda m: m["miesiac"], reverse=True)}
        return self._section("rachunki", PATHS["bills"], load)

    def account(self) -> dict[str, Any]:
        me = self.get("/me")
        me = me if isinstance(me, dict) else {}
        return {"nichandle": me.get("nichandle"), "organizacja": me.get("organisation") or None, "kraj": me.get("country"), "waluta": (me.get("currency") or {}).get("code")
                if isinstance(me.get("currency"), dict) else None}

    def overview(self) -> dict[str, Any]:
        """Pełny przegląd OVH do jednej odpowiedzi; brak kluczy albo limit zapytań przerywa całość (pamięć poda ostatni odczyt)."""
        try:
            account = self.account()
        except CloudError as error:
            if error.kod != "chmura-odmowa":
                raise
            account = {"nichandle": None, "komunikat": error.komunikat}
        return {"dostawca": "ovh", "konto": account, "serwery": self.servers(), "domeny": self.domains(), "magazyny": self.storage(), "rachunki": self.bills(),
                "koszty": {"zrodlo": "rachunki", "dostepne": True}}

