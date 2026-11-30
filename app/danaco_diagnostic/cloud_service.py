# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Usługa strony „Chmura”: klienci dostawców, pamięć podręczna odczytów, limity zapytań, alarmy i jednorazowe tokeny pobierania.

Jedna instancja na usługę (`cloud_routes.service`). Każdy odczyt wraca w kopercie z czasem odczytu (`odczytano`, `wiek_s`, `nieaktualne`) i stanem limitu zapytań
dostawcy; po błędzie dostawcy albo przekroczeniu limitu wraca ostatni znany odczyt z dopiskiem `blad`. Zmiany w chmurze (wysłanie, usunięcie obiektu) nie mają
tu własnych metod wołanych z tras: przechodzą przez akcje z potwierdzeniem (`cloud_actions`), które używają `s3()` i `check_upload_source`.
"""

from __future__ import annotations

import os
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .cloud_cache import ReadCache, RequestGate, gated
from .cloud_cloudflare import CloudflareClient
from .cloud_dns import DnsHistory, Lookup, protected_hosts
from .cloud_http import CloudError, Transport, http_transport
from .public_dns import Resolwer
from .cloud_ovh import OvhClient
from .cloud_s3 import S3Client, check_bucket, check_key
from .cloud_settings import CloudSettings
from .cloud_storage import backups_from_state, local_mounts, merge_mounts, rclone_remotes, rclone_transfers, state_mounts
from .context import iso
from .authentication import BladAkcji

PROVIDERS = ("ovh", "cloudflare", "huggingface", "magazyny")
DOWNLOAD_TOKEN_TTL_S = 120
MAX_DOWNLOAD_TOKENS = 50
OK_SERVER_STATES = {"ok", "running", "active"}
LEVEL_ORDER = {"krytyczny": 0, "ostrzezenie": 1, "informacja": 2}


def alert(alert_id: str, level: str, provider: str, text: str, target: str | None = None) -> dict[str, Any]:
    return {"id": alert_id, "poziom": level, "dostawca": provider, "tekst": text, "cel": target}


def _pl(number: Any) -> str:
    """Liczba z przecinkiem dziesiętnym do tekstów dla właściciela."""
    return str(number).replace(".", ",")


def _sorted_alerts(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(alerts, key=lambda a: (LEVEL_ORDER.get(a["poziom"], 9), a["id"]))


def _renewal_alert(prefix: str, provider: str, name: str, renewal: dict[str, Any], target: str) -> dict[str, Any] | None:
    grade, days = renewal.get("ocena"), renewal.get("dni_do")
    if grade == "wygasla":
        return alert(f"{prefix}:wygasla", "krytyczny", provider, f"{name}: usługa wygasła {abs(days or 0)} dni temu ({renewal.get('wygasa')}).", target)
    if grade == "wkrotce":
        auto = renewal.get("automatyczne")
        return alert(f"{prefix}:wkrotce", "informacja" if auto else "ostrzezenie", provider,
                     f"{name}: wygasa {renewal.get('wygasa')} (za {days} dni); odnowienie {'automatyczne' if auto else 'ręczne — nie jest włączone automatyczne'}.", target)
    return None


def ovh_alerts(data: dict[str, Any], settings: CloudSettings) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for item in data.get("serwery", {}).get("elementy", []):
        name = item.get("nazwa") or item.get("id")
        if str(item.get("stan")).lower() not in OK_SERVER_STATES:
            alerts.append(alert(f"ovh:serwer:{item.get('id')}:stan", "krytyczny", "ovh", f"Serwer OVH {name} ma stan „{item.get('stan')}”.", "ovh"))
        found = _renewal_alert(f"ovh:serwer:{item.get('id')}", "ovh", f"Serwer OVH {name}", item.get("odnowienie") or {}, "ovh")
        if found:
            alerts.append(found)
    for item in data.get("domeny", {}).get("elementy", []):
        found = _renewal_alert(f"ovh:domena:{item['nazwa']}", "ovh", f"Domena {item['nazwa']}", item.get("odnowienie") or {}, "ovh")
        if found:
            alerts.append(found)
    for item in data.get("magazyny", {}).get("elementy", []):
        percent = item.get("uzycie_proc")
        if percent is not None and percent >= settings.disk_warn_percent:
            level = "krytyczny" if percent >= settings.disk_critical_percent else "ostrzezenie"
            alerts.append(alert(f"ovh:magazyn:{item.get('id')}", level, "ovh", f"Magazyn OVH {item.get('nazwa')} jest zapełniony w {_pl(percent)}%.", "ovh"))
    for section in ("serwery", "domeny", "magazyny", "rachunki"):
        part = data.get(section, {})
        states = part.get("podsekcje", {"": part}).values()
        for state in states:
            if state.get("stan") in ("brak-uprawnien", "blad"):
                alerts.append(alert(f"ovh:sekcja:{section}:{state.get('sciezka')}", "informacja", "ovh", state.get("komunikat") or f"Brak odczytu: {section}.", "ovh"))
    return _sorted_alerts(alerts)


def cloudflare_alerts(data: dict[str, Any]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for zone in data.get("strefy", []):
        if zone.get("stan") != "active":
            alerts.append(alert(f"cloudflare:strefa:{zone['nazwa']}", "ostrzezenie", "cloudflare", f"Strefa {zone['nazwa']} ma stan „{zone.get('stan')}”.", "cloudflare"))
        dns = zone.get("dns") or {}
        if dns.get("blad"):
            alerts.append(alert(f"cloudflare:dns:{zone['nazwa']}", "informacja", "cloudflare", f"Strefa {zone['nazwa']}: {dns['blad']}", "cloudflare"))
    blocked = (data.get("analityka") or {}).get("zablokowane") or {}
    if blocked.get("stan") == "ok" and blocked.get("liczba"):
        alerts.append(alert("cloudflare:zablokowane", "informacja", "cloudflare", f"Cloudflare zablokował {blocked['liczba']} żądań w ostatniej dobie.", "cloudflare"))
    for key, label in (("workery", "workerów"), ("koszty", "kosztów")):
        part = data.get(key) or {}
        if part.get("stan") in ("brak-uprawnien", "blad"):
            alerts.append(alert(f"cloudflare:sekcja:{key}", "informacja", "cloudflare", part.get("komunikat") or f"Brak odczytu {label}.", "cloudflare"))
    analytics = data.get("analityka") or {}
    if analytics.get("stan") in ("brak-uprawnien", "blad"):
        alerts.append(alert("cloudflare:sekcja:analityka", "informacja", "cloudflare", analytics.get("komunikat") or "Brak odczytu analityki.", "cloudflare"))
    dns_edit = data.get("dns_edycja") or {}
    days = dns_edit.get("dni_do_wygasniecia")
    if isinstance(days, int) and days <= 14:
        level = "krytyczny" if days <= 3 else "ostrzezenie"
        text = f"Token Cloudflare ({dns_edit.get('token')}) wygasa {dns_edit.get('wygasa')} (za {days} dni); po wygaśnięciu strona straci odczyt i edycję DNS." if days >= 0 \
            else f"Token Cloudflare ({dns_edit.get('token')}) wygasł {dns_edit.get('wygasa')}."
        alerts.append(alert("cloudflare:token:wygasa", level, "cloudflare", text, "cloudflare"))
    return _sorted_alerts(alerts)


def storage_alerts(items: list[dict[str, Any]], backups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for item in items:
        if item.get("blad"):
            alerts.append(alert(f"magazyny:{item['serwer']}:{item['punkt']}:blad", "ostrzezenie", "magazyny", f"{item['punkt']} ({item['serwer']}): {item['blad']}", "magazyny"))
        elif item.get("poziom") in ("ostrzezenie", "krytyczny"):
            alerts.append(alert(f"magazyny:{item['serwer']}:{item['punkt']}", item["poziom"], "magazyny",
                                f"Udział {item['punkt']} na serwerze {item['serwer']} jest zapełniony w {_pl(item['uzycie_proc'])}%.", "magazyny"))
    for backup in backups:
        if backup.get("ostatni_stan") == "failed":
            alerts.append(alert(f"magazyny:kopie:{backup['serwer']}", "ostrzezenie", "magazyny", f"Ostatni przebieg kopii na serwerze {backup['serwer']} zakończył się błędem.", "magazyny"))
    return _sorted_alerts(alerts)


def check_upload_source(path: Any, settings: CloudSettings) -> tuple[Path, int]:
    """Plik do wysłania: bezwzględna ścieżka rzeczywista (bez dowiązań wychodzących), zwykły plik, niepusty, w katalogach `upload_roots`, w limicie rozmiaru."""
    if not isinstance(path, str) or not path.startswith("/") or "\x00" in path or len(path) > 4096:
        raise BladAkcji("sciezka-niepoprawna", "Podaj bezwzględną ścieżkę pliku na serwerze.")
    real = Path(os.path.realpath(path))
    roots = [Path(os.path.realpath(r)) for r in settings.upload_roots]
    if not any(real == root or root in real.parents for root in roots):
        raise BladAkcji("sciezka-chroniona", "Wysyłać do chmury wolno tylko pliki z katalogów: " + ", ".join(str(r) for r in settings.upload_roots) + ".")
    try:
        stat = real.stat()
    except FileNotFoundError:
        raise BladAkcji("nie-ma", "Nie ma takiego pliku na serwerze.") from None
    except OSError as error:
        raise BladAkcji("brak-dostepu", f"Usługa nie może odczytać pliku ({error.strerror or type(error).__name__}).") from None
    if not real.is_file():
        raise BladAkcji("nie-plik", "Wskazana ścieżka nie jest zwykłym plikiem.")
    if stat.st_size == 0:
        raise BladAkcji("dane-niepoprawne", "Plik jest pusty.")
    if stat.st_size > settings.max_upload_bytes:
        raise BladAkcji("za-duzy", f"Plik jest większy niż dopuszczalne {settings.max_upload_bytes // (1024 * 1024)} MiB jednorazowego wysłania.")
    return real, stat.st_size


_SERVICES: dict[int, CloudService] = {}
_SERVICES_LOCK = threading.Lock()


def service_for(settings_owner: Any, state_source: Callable[[], dict[str, Any] | None] | None = None) -> CloudService:
    """Usługa chmury dla danej instancji ustawień usługi (jedna na proces); trasy podają źródło stanu, akcje biorą gotową usługę."""
    with _SERVICES_LOCK:
        service = _SERVICES.get(id(settings_owner))
        if service is None:
            service = CloudService(settings_owner.cloud, state_source or (lambda: None), settings_owner.serwer,
                                   history_path=Path(settings_owner.katalog_danych) / "cloud-dns-historia.jsonl")
            _SERVICES[id(settings_owner)] = service
        elif state_source is not None:
            service.bind_state(state_source)
        return service


def register_service(settings_owner: Any, service: CloudService) -> None:
    """Podmiana usługi (testy podają usługę z mockiem transportu)."""
    with _SERVICES_LOCK:
        _SERVICES[id(settings_owner)] = service


class CloudService:
    def __init__(self, settings: CloudSettings, state_source: Callable[[], dict[str, Any] | None], server: str, *, transport: Transport = http_transport,
                 clock: Callable[[], float] = time.time, mounts_text: Callable[[], str] | None = None, statvfs: Callable[[str], Any] = os.statvfs,
                 history_path: Path | None = None, lookup: Lookup | None = None) -> None:
        self.settings = settings
        self.dns_history = DnsHistory(history_path, settings.dns_history_limit)
        self.lookup: Lookup | None = lookup or (lambda name, kind: Resolwer(settings.dns_resolvers).rozwiaz(name, kind))
        self._state_source = state_source
        self._server = server
        self._clock = clock
        self._transport = transport
        self._mounts_text = mounts_text or (lambda: Path("/proc/mounts").read_text(encoding="utf-8", errors="replace"))
        self._statvfs = statvfs
        self.gate = RequestGate(settings.requests_per_minute, clock)
        self.cache = ReadCache(clock)
        self._tokens: dict[str, dict[str, Any]] = {}
        self._tokens_lock = threading.Lock()
        timeout = settings.request_timeout_s
        self._ovh = OvhClient(settings.ovh_file, gated(transport, self.gate, "ovh"), clock, timeout, settings.ovh_item_limit, settings.renewal_warn_days)
        self._cloudflare = CloudflareClient(settings.cloudflare_file, gated(transport, self.gate, "cloudflare"), clock, timeout, settings.cloudflare_zone_limit, settings.renewal_warn_days)
        self._cloudflare_actions = CloudflareClient(settings.cloudflare_file, gated(transport, self.gate, "cloudflare-akcje"), clock, 30.0, settings.cloudflare_zone_limit, settings.renewal_warn_days)
        self._s3 = S3Client(settings.huggingface_s3_file, gated(transport, self.gate, "huggingface"), clock, timeout, settings.max_objects_counted, settings.s3_buckets)
        self._s3_actions = S3Client(settings.huggingface_s3_file, gated(transport, self.gate, "huggingface-akcje"), clock, 60.0, settings.max_objects_counted, settings.s3_buckets)

    def s3(self) -> S3Client:
        return self._s3

    def s3_actions(self) -> S3Client:
        """Klient akcji z potwierdzeniem: osobny limit zapytań (`huggingface-akcje`), żeby odczyty strony nie blokowały wysłania ani usunięcia."""
        return self._s3_actions

    def bind_state(self, state_source: Callable[[], dict[str, Any] | None]) -> None:
        self._state_source = state_source

    # --- koperta odczytu ---------------------------------------------------------------------------------

    def _envelope(self, provider: str, view: dict[str, Any], alerts: list[dict[str, Any]]) -> dict[str, Any]:
        return {"ok": True, "dostawca": provider, **view, "alarmy": alerts, "limity": self.gate.status(provider)}

    def ovh(self, force: bool = False) -> dict[str, Any]:
        view = self.cache.get("ovh", self._ovh.overview, self.settings.cache_ttl_s, force)
        return self._envelope("ovh", view, ovh_alerts(view["dane"], self.settings))

    def cloudflare(self, force: bool = False) -> dict[str, Any]:
        base = self.cache.get("cloudflare:strefy", self._cloudflare.base_overview, self.settings.cache_ttl_s, force)
        zones = base["dane"]["strefy"]

        def analytics() -> dict[str, Any]:
            return self._cloudflare.analytics([z["id"] for z in zones], {z["id"]: z["nazwa"] for z in zones}) if zones else {"stan": "ok", "okres": "7 dni (UTC)", "ruch": None, "zablokowane": None}
        extra = self.cache.get("cloudflare:analityka", analytics, self.settings.analytics_ttl_s, force)
        data = {**base["dane"], "analityka": extra["dane"], "dns_edycja": self.dns_capability(force)}
        view = {**base, "dane": data, "analityka_odczytano": extra["odczytano"], "analityka_wiek_s": extra["wiek_s"], "analityka_wazne_s": extra["wazne_s"]}
        if extra.get("blad") and not view.get("blad"):
            view["blad"], view["nieaktualne"] = extra["blad"], True
        return self._envelope("cloudflare", view, cloudflare_alerts(data))

    def cloudflare_actions(self) -> CloudflareClient:
        """Klient Cloudflare dla akcji z potwierdzeniem: osobny limit zapytań (`cloudflare-akcje`), żeby odczyty strony nie blokowały zapisu DNS."""
        return self._cloudflare_actions

    def protected_hosts(self) -> dict[str, str]:
        return protected_hosts(self._state_source())

    def dns_capability(self, force: bool = False) -> dict[str, Any]:
        """Prawo edycji DNS (token, data ważności) z pamięcią podręczną; wyłączone ustawieniem, brak odczytu lub limit to stan „nieznane” z powodem."""
        if not self.settings.dns_edit:
            return {"stan": "wylaczone", "powod": "Edycja DNS jest wyłączona w ustawieniach usługi (cloud.dns_edit).", "token": None, "wygasa": None, "dni_do_wygasniecia": None}
        try:
            return self.cache.get("cloudflare:dns-prawo", self._cloudflare_actions.dns_capability, self.settings.cache_ttl_s, force)["dane"]
        except CloudError as error:
            return {"stan": "nieznane", "powod": error.komunikat, "token": None, "wygasa": None, "dni_do_wygasniecia": None}

    def refresh_dns_capability(self) -> None:
        self.cache.invalidate("cloudflare:dns-prawo")

    def dns_history_view(self, zone_id: Any = None, limit: int = 50) -> dict[str, Any]:
        if zone_id is not None and (not isinstance(zone_id, str) or not zone_id.isalnum() or len(zone_id) > 64):
            raise CloudError("dane-niepoprawne", "Identyfikator strefy jest niepoprawny.")
        return {"ok": True, "wpisy": self.dns_history.list(max(1, min(limit, 200)), zone_id)}

    def cloudflare_zone(self, zone_id: Any, force: bool = False) -> dict[str, Any]:
        if not isinstance(zone_id, str) or not zone_id.isalnum() or len(zone_id) > 64:
            raise CloudError("dane-niepoprawne", "Identyfikator strefy jest niepoprawny.")
        view = self.cache.get(f"cloudflare:strefa:{zone_id}", lambda: self._cloudflare.zone_detail(zone_id), self.settings.cache_ttl_s, force)
        return self._envelope("cloudflare", view, [])

    def _huggingface_load(self) -> dict[str, Any]:
        client = self._s3
        buckets = client.list_buckets()
        items = []
        for bucket in buckets:
            entry: dict[str, Any] = {"nazwa": bucket["nazwa"], "utworzono": bucket["utworzono"]}
            try:
                entry.update(client.bucket_stats(bucket["nazwa"]))
                entry["stan"] = "ok"
            except CloudError as error:
                if error.kod in ("chmura-limit", "chmura-niedostepny", "chmura-brak-danych"):
                    raise
                entry.update({"stan": "brak-uprawnien" if error.kod == "chmura-odmowa" else "blad", "komunikat": error.komunikat})
            items.append(entry)
        return {"dostawca": "huggingface", "punkt_koncowy": client.host(), "zasobniki": sorted(items, key=lambda b: b["nazwa"]),
                "suma_b": sum(b.get("rozmiar_b") or 0 for b in items), "obiektow": sum(b.get("liczba") or 0 for b in items),
                "koszty": {"dostepne": False, "komunikat": "Magazyn S3 Hugging Face nie podaje kosztów przez API."}}

    def huggingface(self, force: bool = False) -> dict[str, Any]:
        view = self.cache.get("huggingface", self._huggingface_load, self.settings.cache_ttl_s, force)
        alerts = [alert(f"huggingface:{b['nazwa']}", "informacja", "huggingface", f"Zasobnik {b['nazwa']}: {b.get('komunikat')}", "huggingface")
                  for b in view["dane"]["zasobniki"] if b.get("stan") != "ok"]
        return self._envelope("huggingface", view, _sorted_alerts(alerts))

    def objects(self, bucket: Any, prefix: str = "", token: str | None = None, force: bool = False) -> dict[str, Any]:
        name = check_bucket(bucket)
        prefix = check_key(prefix, allow_prefix=True) if prefix else ""
        if token is not None and (not isinstance(token, str) or len(token) > 2048):
            raise CloudError("dane-niepoprawne", "Token strony listy jest niepoprawny.")
        view = self.cache.get(f"huggingface:obiekty:{name}:{prefix}:{token or ''}", lambda: self._s3.list_objects(name, prefix, token), self.settings.objects_ttl_s, force)
        return self._envelope("huggingface", view, [])

    def storage(self, force: bool = False) -> dict[str, Any]:
        def load() -> dict[str, Any]:
            state = self._state_source() or {}
            servers = state.get("serwery") if isinstance(state.get("serwery"), dict) else {}
            groups = [state_mounts(self.settings, name, data) for name, data in servers.items() if isinstance(data, dict)]
            try:
                groups.append(local_mounts(self.settings, self._mounts_text(), self._server, self._statvfs))
            except OSError:
                pass
            items = merge_mounts(*groups)
            backups = [b for name, data in servers.items() if isinstance(data, dict) and (b := backups_from_state(name, data))]
            return {"magazyny": items, "kopie": backups, "rclone": {**rclone_remotes(self.settings.rclone_config_files),
                                                                   "transfery": rclone_transfers(self.settings, self._transport, self._clock())},
                    "serwery": sorted(servers), "progi": {"ostrzezenie": self.settings.disk_warn_percent, "krytyczny": self.settings.disk_critical_percent}}
        view = self.cache.get("magazyny", load, min(self.settings.cache_ttl_s, 60), force)
        return self._envelope("magazyny", view, storage_alerts(view["dane"]["magazyny"], view["dane"]["kopie"]))

    def limits(self) -> dict[str, Any]:
        s = self.settings
        return {"ok": True, "limity": {name: self.gate.status(name) for name in ("ovh", "cloudflare", "huggingface")},
                "pamiec": {"uslugi_s": s.cache_ttl_s, "analityka_s": s.analytics_ttl_s, "obiekty_s": s.objects_ttl_s},
                "ostatnie_odczyty": {name: iso(self.cache.last_read(name)) for name in PROVIDERS}}

    def refresh(self, provider: str) -> int:
        """Zapomina odczyty dostawcy; następne otwarcie strony pyta API (w granicach limitu)."""
        return self.cache.invalidate(provider)

    # --- pobieranie obiektu (jednorazowy token) -----------------------------------------------------------------

    def issue_download(self, bucket: Any, key: Any, source: str) -> dict[str, Any]:
        name, object_key = check_bucket(bucket), check_key(key)
        head = self._s3.head(name, object_key)
        if head is None:
            raise CloudError("chmura-nie-ma", "Nie ma takiego obiektu w zasobniku.")
        if head["rozmiar_b"] > self.settings.max_download_bytes:
            raise CloudError("za-duzy", f"Obiekt ma {head['rozmiar_b']} B, a limit pobrania z tej strony to {self.settings.max_download_bytes // (1024 * 1024)} MiB.")
        token = secrets.token_urlsafe(24)
        now = self._clock()
        with self._tokens_lock:
            for old in [t for t, v in self._tokens.items() if v["wygasa"] < now]:
                del self._tokens[old]
            if len(self._tokens) >= MAX_DOWNLOAD_TOKENS:
                raise CloudError("limit-wpisow", "Zbyt wiele niewykorzystanych pobrań. Poczekaj chwilę.")
            self._tokens[token] = {"zasobnik": name, "klucz": object_key, "wygasa": now + DOWNLOAD_TOKEN_TTL_S, "zrodlo": source}
        return {"token": token, "wygasa_s": DOWNLOAD_TOKEN_TTL_S, "rozmiar_b": head["rozmiar_b"], "nazwa": object_key.rsplit("/", 1)[-1] or object_key}

    def consume_download(self, token: Any, source: str) -> dict[str, Any]:
        with self._tokens_lock:
            entry = self._tokens.pop(token, None) if isinstance(token, str) else None
        if entry is None or entry["wygasa"] < self._clock() or entry["zrodlo"] != source:
            raise CloudError("bilet-niewazny", "Link do pobrania wygasł albo został już użyty. Wybierz „Pobierz” jeszcze raz.")
        return entry
