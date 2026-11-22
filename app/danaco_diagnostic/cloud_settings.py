# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Ustawienia strony „Chmura” (sekcja `cloud` pliku ustawień usługi); wszystkie pola mają wartości domyślne w kodzie.

Sekcja jest opcjonalna: bez niej obowiązują ścieżki sekretów i limity z `CloudSettings`. Plik z kluczami czyta wyłącznie usługa
(`cloud_http.read_env_file`); wartości nie trafiają do odpowiedzi API, dziennika ani komunikatów błędów.
Moduł nie importuje `settings.py` (import cykliczny): `settings.py` zamienia `CloudSettingsError` na `BladUstawien`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SECRETS_API_DIR = Path("/etc/danaco/secrets/api")
FIELDS = {
    "enabled", "ovh_file", "cloudflare_file", "huggingface_s3_file", "cache_ttl_s", "analytics_ttl_s", "objects_ttl_s",
    "requests_per_minute", "request_timeout_s", "max_download_bytes", "max_upload_bytes", "max_objects_counted",
    "mount_roots", "disk_warn_percent", "disk_critical_percent", "rclone_config_files", "rclone_log_file", "rclone_rc_url",
    "upload_roots", "renewal_warn_days", "cloudflare_zone_limit", "ovh_item_limit", "s3_buckets",
    "dns_edit", "dns_resolvers", "dns_history_limit",
}
MIB = 1024 * 1024


class CloudSettingsError(ValueError):
    """Niepoprawna wartość w sekcji `cloud`; komunikat po polsku."""


@dataclass(frozen=True)
class CloudSettings:
    enabled: bool = True
    ovh_file: Path = SECRETS_API_DIR / "ovh.env"
    cloudflare_file: Path = SECRETS_API_DIR / "cloudflare.env"
    huggingface_s3_file: Path = SECRETS_API_DIR / "huggingface-s3.env"
    # Pamięć podręczna odczytów: usługi, analityka (droższe zapytania GraphQL) i listy obiektów w zasobnikach.
    cache_ttl_s: int = 300
    analytics_ttl_s: int = 900
    objects_ttl_s: int = 60
    # Limit zapytań do API każdego dostawcy na minutę (okno przesuwne); po przekroczeniu strona pokazuje ostatni odczyt.
    requests_per_minute: int = 60
    request_timeout_s: float = 20.0
    max_download_bytes: int = 512 * MIB
    max_upload_bytes: int = 256 * MIB
    # Zasobnik z większą liczbą obiektów jest liczony do tego progu i oznaczany „co najmniej”.
    max_objects_counted: int = 20000
    # Punkty montowania sieciowych magazynów: pod tymi katalogami szukamy udziałów (oprócz systemów plików sieciowych z /proc/mounts).
    mount_roots: tuple[str, ...] = ("/mnt",)
    disk_warn_percent: int = 85
    disk_critical_percent: int = 90
    rclone_config_files: tuple[Path, ...] = (Path("/etc/rclone/rclone.conf"),)
    rclone_log_file: Path | None = None
    # Adres zdalnego sterowania rclone (`rclone rcd`) na pętli zwrotnej; szybkość transferów z `core/stats`.
    rclone_rc_url: str | None = None
    # Katalogi, z których wolno wysyłać pliki do chmury (czynność z potwierdzeniem); plik spoza nich jest odrzucany.
    upload_roots: tuple[Path, ...] = (Path("/danaco-server/danaco-cloud"),)
    renewal_warn_days: int = 30
    cloudflare_zone_limit: int = 40
    ovh_item_limit: int = 60
    # Zasobniki S3 do pokazania, gdy punkt końcowy nie udostępnia listy zasobników (ListBuckets odmówiony).
    s3_buckets: tuple[str, ...] = ()
    # Edycja DNS w Cloudflare (akcje `cloud.dns.*`, zawsze z potwierdzeniem i hasłem); `False` wyłącza ją w całości (przyciski znikają, akcje odmawiają).
    dns_edit: bool = True
    # Resolwery do sprawdzenia skutku zmiany DNS (publiczne, bez lokalnego resolwera i /etc/hosts).
    dns_resolvers: tuple[str, ...] = ("1.1.1.1",)
    dns_history_limit: int = 500


def _number(data: dict[str, Any], name: str, default: float, low: float, high: float) -> float:
    value = data.get(name, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise CloudSettingsError(f"cloud.{name}: musi być liczbą od {low} do {high}")
    return value


def _paths(data: dict[str, Any], name: str, default: tuple[Path, ...]) -> tuple[Path, ...]:
    value = data.get(name)
    if value is None:
        return default
    if not isinstance(value, list) or not all(isinstance(x, str) and x.startswith("/") and "\x00" not in x for x in value):
        raise CloudSettingsError(f"cloud.{name}: musi być listą ścieżek bezwzględnych")
    return tuple(Path(x) for x in value)


def _path(data: dict[str, Any], name: str, default: Path | None) -> Path | None:
    value = data.get(name)
    if value is None:
        return default
    if not isinstance(value, str) or not value.startswith("/") or "\x00" in value:
        raise CloudSettingsError(f"cloud.{name}: musi być ścieżką bezwzględną")
    return Path(value)


def from_dict(data: Any) -> CloudSettings:
    """Ustawienia z sekcji `cloud`; `None` oznacza same wartości domyślne."""
    if data is None:
        return CloudSettings()
    if not isinstance(data, dict):
        raise CloudSettingsError("cloud: musi być obiektem")
    unknown = set(data) - FIELDS
    if unknown:
        raise CloudSettingsError("cloud: nieznane pola: " + ", ".join(sorted(unknown)))
    default = CloudSettings()
    rc_url = data.get("rclone_rc_url")
    if rc_url is not None and (not isinstance(rc_url, str) or not rc_url.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]"))):
        raise CloudSettingsError("cloud.rclone_rc_url: musi wskazywać pętlę zwrotną (http://127.0.0.1:port)")
    roots = data.get("mount_roots")
    if roots is not None and (not isinstance(roots, list) or not all(isinstance(x, str) and x.startswith("/") for x in roots)):
        raise CloudSettingsError("cloud.mount_roots: musi być listą katalogów bezwzględnych")
    raw_buckets = data.get("s3_buckets", [])
    if not isinstance(raw_buckets, list) or not all(isinstance(x, str) and re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]", x) for x in raw_buckets):
        raise CloudSettingsError("cloud.s3_buckets: musi być listą nazw zasobników")
    buckets = tuple(raw_buckets)
    dns_edit = data.get("dns_edit", True)
    if not isinstance(dns_edit, bool):
        raise CloudSettingsError("cloud.dns_edit: musi być wartością logiczną")
    raw_resolvers = data.get("dns_resolvers", list(default.dns_resolvers))
    if not isinstance(raw_resolvers, list) or not raw_resolvers or len(raw_resolvers) > 3 or not all(isinstance(x, str) and re.fullmatch(r"[0-9a-fA-F:.]{3,45}", x) for x in raw_resolvers):
        raise CloudSettingsError("cloud.dns_resolvers: musi być listą 1–3 adresów IP resolwerów")
    resolvers = tuple(raw_resolvers)
    enabled = data.get("enabled", True)
    if not isinstance(enabled, bool):
        raise CloudSettingsError("cloud.enabled: musi być wartością logiczną")
    warn = int(_number(data, "disk_warn_percent", default.disk_warn_percent, 1, 99))
    critical = int(_number(data, "disk_critical_percent", default.disk_critical_percent, 2, 100))
    if warn >= critical:
        raise CloudSettingsError("cloud.disk_warn_percent: musi być mniejsze od disk_critical_percent")
    return CloudSettings(
        enabled=enabled,
        ovh_file=_path(data, "ovh_file", default.ovh_file) or default.ovh_file,
        cloudflare_file=_path(data, "cloudflare_file", default.cloudflare_file) or default.cloudflare_file,
        huggingface_s3_file=_path(data, "huggingface_s3_file", default.huggingface_s3_file) or default.huggingface_s3_file,
        cache_ttl_s=int(_number(data, "cache_ttl_s", default.cache_ttl_s, 5, 86400)),
        analytics_ttl_s=int(_number(data, "analytics_ttl_s", default.analytics_ttl_s, 30, 86400)),
        objects_ttl_s=int(_number(data, "objects_ttl_s", default.objects_ttl_s, 5, 86400)),
        requests_per_minute=int(_number(data, "requests_per_minute", default.requests_per_minute, 5, 1200)),
        request_timeout_s=float(_number(data, "request_timeout_s", default.request_timeout_s, 2, 120)),
        max_download_bytes=int(_number(data, "max_download_bytes", default.max_download_bytes, MIB, 10 * 1024 * MIB)),
        max_upload_bytes=int(_number(data, "max_upload_bytes", default.max_upload_bytes, 1, 5 * 1024 * MIB)),
        max_objects_counted=int(_number(data, "max_objects_counted", default.max_objects_counted, 100, 1_000_000)),
        mount_roots=tuple(roots) if roots is not None else default.mount_roots,
        disk_warn_percent=warn,
        disk_critical_percent=critical,
        rclone_config_files=_paths(data, "rclone_config_files", default.rclone_config_files),
        rclone_log_file=_path(data, "rclone_log_file", None),
        rclone_rc_url=rc_url,
        upload_roots=_paths(data, "upload_roots", default.upload_roots),
        renewal_warn_days=int(_number(data, "renewal_warn_days", default.renewal_warn_days, 1, 365)),
        cloudflare_zone_limit=int(_number(data, "cloudflare_zone_limit", default.cloudflare_zone_limit, 1, 200)),
        ovh_item_limit=int(_number(data, "ovh_item_limit", default.ovh_item_limit, 1, 500)),
        s3_buckets=buckets,
        dns_edit=dns_edit,
        dns_resolvers=resolvers,
        dns_history_limit=int(_number(data, "dns_history_limit", default.dns_history_limit, 10, 5000)),
    )
