# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Ustawienia modułu „Drukarka” (sekcja `printer` pliku ustawień usługi) i odczyt sekretów drukarki.

Drukarka HP stoi za komputerem biurowym: EWS i IPP są osiągalne przez tunel WireGuard pod adresem komputera, a każde żądanie
musi mieć nagłówek `Host` z adresem drukarki w sieci biurowej. Brak sekcji `printer` oznacza moduł wyłączony na tym serwerze.
Moduł nie importuje `settings.py`, żeby uniknąć importu cyklicznego; `settings.py` zamienia `PrinterSettingsError` na
`BladUstawien`.
"""

from __future__ import annotations

import ipaddress
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SECRETS_DIR = Path("/etc/danaco/secrets/hp-printer")
DEFAULT_FORBIDDEN_CONFIG_PATHS = (
    "/hp/device/ResetFactoryDefaults",
    "/hp/device/PageRedirect/Index?id=firmwareupgrade",
    "/hp/device/FirmwareUpgrade",
    "/hp/device/SolutionInstaller",
    "/hp/device/ImportClone",
    "/hp/device/BackupAndRestore",
    "/hp/device/NetworkIdentification",
    "/hp/device/PageRedirect/Index?id=jdi",
    "/network_id.htm",
    "/tcp_param.htm",
    "/tcp_ipv4.htm",
    "/ipv4_config.htm",
    "/ipv6_config.htm",
    "/config_sum.htm",
)
FIELDS = {
    "enabled", "host", "ews_port", "ipp_port", "ipp_path", "host_header", "timeout_s", "admin_password_file", "backup_dir",
    "backup_sftp_key", "backup_sftp_user", "backup_sftp_host", "backup_sftp_known_hosts", "backup_sftp_dir",
    "backup_account_password_file", "backup_encryption_key_file", "backup_unc", "backup_unc_domain", "backup_unc_user",
    "poll_interval_s", "marker_alert_percent", "paper_alert_percent", "offline_alert_s", "forbidden_config_paths", "max_print_bytes",
    "scan_retention_days", "scan_quota_bytes", "scan_job_timeout_s",
    "scan_job_accept_timeout_s",
}
SCANS_DIR_NAME = "scans"
SCAN_QUOTA_MIN = 1024 * 1024
SCAN_QUOTA_MAX = 1024 ** 4
HOST_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$")
ACCOUNT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
UNC_PATH = re.compile(r"^\\\\[A-Za-z0-9.-]+\\[^\\/:*?\"<>|\r\n]+(\\[^\\/:*?\"<>|\r\n]+)*$")
MAX_SECRET_BYTES = 4096


class PrinterSettingsError(ValueError):
    """Niepoprawna wartość w sekcji `printer` albo moduł wyłączony; komunikat po polsku."""


@dataclass(frozen=True)
class PrinterSettings:
    host: str = "10.77.0.10"
    ews_port: int = 8080
    ipp_port: int = 631
    ipp_path: str = "/ipp/print"
    host_header: str = "192.168.137.102"
    timeout_s: float = 10.0
    admin_password_file: Path = SECRETS_DIR / "admin.password"
    backup_dir: Path = SECRETS_DIR / "backups"
    backup_sftp_key: Path = SECRETS_DIR / "backup-sftp.key"
    backup_sftp_user: str = "hpbackup"
    backup_sftp_host: str = "10.77.0.10"
    backup_sftp_known_hosts: Path = SECRETS_DIR / "backup-sftp.known_hosts"
    backup_sftp_dir: str = "files"
    backup_account_password_file: Path = SECRETS_DIR / "backup-account.password"
    backup_encryption_key_file: Path = SECRETS_DIR / "backup-encryption.key"
    backup_unc: str = "\\\\192.168.137.1\\HPBackup"
    backup_unc_domain: str = "DANACO-OFFICIAL"
    backup_unc_user: str = "hpbackup"
    poll_interval_s: int = 60
    marker_alert_percent: int = 15
    paper_alert_percent: int = 10
    offline_alert_s: int = 600
    forbidden_config_paths: tuple[str, ...] = field(default=DEFAULT_FORBIDDEN_CONFIG_PATHS)
    max_print_bytes: int = 50 * 1000 * 1000
    scan_retention_days: int = 90
    scan_quota_bytes: int = 2 * 1024 ** 3
    scan_job_timeout_s: int = 600
    scan_job_accept_timeout_s: int = 120
    enabled: bool = True
    # Katalog danych usługi (`Ustawienia.katalog_danych`), nie pole sekcji `printer`: podaje go `settings.py`.
    data_dir: Path = Path("data")

    @property
    def ews_base(self) -> str:
        return f"http://{self.host}:{self.ews_port}"

    @property
    def ipp_url(self) -> str:
        return f"http://{self.host}:{self.ipp_port}{self.ipp_path}"

    @property
    def scans_dir(self) -> Path:
        """Katalog skanów z eSCL (`<data_dir>/printer/scans`, 0700); zakłada go `printer_scan`."""
        return self.data_dir / "printer" / SCANS_DIR_NAME

    @property
    def printer_uri(self) -> str:
        """Adres drukarki w atrybucie `printer-uri`: z jej adresem w sieci biurowej, bo tak widzi siebie drukarka."""
        return f"ipp://{self.host_header}{self.ipp_path}"

    def is_forbidden_config_path(self, path: str) -> bool:
        """Strona albo akcja formularza zablokowana do edycji z interfejsu (porównanie prefiksów bez rozróżniania wielkości liter)."""
        normalized = path.replace("&#47;", "/").strip().lower()
        return any(normalized.startswith(prefix.lower()) for prefix in self.forbidden_config_paths)


_lock = threading.Lock()
_current: PrinterSettings | None = None


def configure(settings: PrinterSettings | None) -> None:
    """Ustawienia bieżące modułu; wywołuje je usługa przy starcie i po zmianie ustawień (None = moduł wyłączony)."""
    global _current
    with _lock:
        _current = settings


def printer_data_path(settings: PrinterSettings, *parts: str) -> Path:
    """Plik modułu w `<data_dir>/printer/…`; katalog nadrzędny powstaje od razu (0750), żeby zapis atomowy miał gdzie utworzyć plik."""
    if any(not part or part.startswith("/") or ".." in Path(part).parts for part in parts):
        raise PrinterSettingsError("Ścieżka danych drukarki musi składać się z nazw względnych bez „..”.")
    target = settings.data_dir.joinpath("printer", *parts)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o750)
    return target


def load() -> PrinterSettings:
    """Ustawienia bieżące; moduł wyłączony albo nieskonfigurowany kończy się `PrinterSettingsError`."""
    with _lock:
        current = _current
    if current is None or not current.enabled:
        raise PrinterSettingsError("Moduł drukarki nie jest włączony na tym serwerze (brak sekcji printer w ustawieniach).")
    return current


def read_secret(path: Path | str) -> str:
    """Treść pliku sekretu przy każdym wywołaniu, bez końcowego znaku nowej linii; wartość nie trafia do komunikatów ani dziennika."""
    secret_path = Path(path)
    try:
        with secret_path.open("rb") as handle:
            raw = handle.read(MAX_SECRET_BYTES + 1)
    except OSError as error:
        raise PrinterSettingsError(f"Nie można odczytać pliku sekretu {secret_path} ({error.strerror or type(error).__name__}).") from None
    if len(raw) > MAX_SECRET_BYTES:
        raise PrinterSettingsError(f"Plik sekretu {secret_path} jest za duży.")
    try:
        value = raw.decode("utf-8").rstrip("\r\n")
    except UnicodeDecodeError:
        raise PrinterSettingsError(f"Plik sekretu {secret_path} nie jest tekstem UTF-8.") from None
    if not value:
        raise PrinterSettingsError(f"Plik sekretu {secret_path} jest pusty.")
    return value


def _error(name: str, description: str) -> PrinterSettingsError:
    return PrinterSettingsError(f"pole „printer.{name}” {description}")


def _text(data: dict[str, Any], name: str, default: str, pattern: re.Pattern[str] | None = None) -> str:
    value = data.get(name, default)
    if not isinstance(value, str) or not value.strip() or (pattern is not None and not pattern.match(value.strip())):
        raise _error(name, "musi być niepustym tekstem w poprawnym formacie")
    return value.strip()


def _host(data: dict[str, Any], name: str, default: str) -> str:
    value = _text(data, name, default, HOST_NAME)
    if value.replace(".", "").isdigit():
        try:
            ipaddress.IPv4Address(value)
        except ValueError:
            raise _error(name, "musi być poprawnym adresem IPv4 albo nazwą hosta") from None
    return value


def _integer(data: dict[str, Any], name: str, default: int, minimum: int, maximum: int) -> int:
    value = data.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise _error(name, f"musi być liczbą całkowitą od {minimum} do {maximum}")
    return value


def _number(data: dict[str, Any], name: str, default: float, minimum: float, maximum: float) -> float:
    value = data.get(name, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not minimum <= value <= maximum:
        raise _error(name, f"musi być liczbą od {minimum:g} do {maximum:g}")
    return float(value)


def _path(data: dict[str, Any], name: str, default: Path) -> Path:
    value = data.get(name, str(default))
    if not isinstance(value, str) or not value.startswith("/") or "\x00" in value:
        raise _error(name, "musi być ścieżką bezwzględną")
    return Path(value)


def _prefixes(data: dict[str, Any]) -> tuple[str, ...]:
    value = data.get("forbidden_config_paths", list(DEFAULT_FORBIDDEN_CONFIG_PATHS))
    if not isinstance(value, list) or not all(isinstance(p, str) and p.startswith("/") and len(p) <= 300 for p in value):
        raise _error("forbidden_config_paths", "musi być listą ścieżek EWS zaczynających się od /")
    return tuple(p.strip() for p in value)


def from_dict(data: Any, data_dir: Path = PrinterSettings.data_dir) -> PrinterSettings | None:
    """Sekcja `printer` z pliku ustawień; brak sekcji (None) daje None, czyli moduł wyłączony."""
    if data is None:
        return None
    if not isinstance(data, dict):
        raise PrinterSettingsError("pole „printer” musi być obiektem")
    unknown = set(data) - FIELDS
    if unknown:
        raise PrinterSettingsError(f"pole „printer” zawiera nieznane pola: {', '.join(sorted(unknown))}")
    defaults = PrinterSettings()
    enabled = data.get("enabled", True)
    if not isinstance(enabled, bool):
        raise _error("enabled", "musi być wartością true albo false")
    ipp_path = _text(data, "ipp_path", defaults.ipp_path)
    if not ipp_path.startswith("/") or any(c in ipp_path for c in " ?#"):
        raise _error("ipp_path", "musi być ścieżką HTTP zaczynającą się od /")
    backup_unc = _text(data, "backup_unc", defaults.backup_unc)
    if not UNC_PATH.match(backup_unc):
        raise _error("backup_unc", "musi być ścieżką UNC (\\\\serwer\\udział)")
    sftp_dir = _text(data, "backup_sftp_dir", defaults.backup_sftp_dir)
    if sftp_dir.startswith("/") or ".." in sftp_dir.split("/"):
        raise _error("backup_sftp_dir", "musi być ścieżką względną bez „..”")
    return PrinterSettings(
        enabled=enabled,
        host=_host(data, "host", defaults.host),
        ews_port=_integer(data, "ews_port", defaults.ews_port, 1, 65535),
        ipp_port=_integer(data, "ipp_port", defaults.ipp_port, 1, 65535),
        ipp_path=ipp_path,
        host_header=_host(data, "host_header", defaults.host_header),
        timeout_s=_number(data, "timeout_s", defaults.timeout_s, 1, 60),
        admin_password_file=_path(data, "admin_password_file", defaults.admin_password_file),
        backup_dir=_path(data, "backup_dir", defaults.backup_dir),
        backup_sftp_key=_path(data, "backup_sftp_key", defaults.backup_sftp_key),
        backup_sftp_user=_text(data, "backup_sftp_user", defaults.backup_sftp_user, ACCOUNT_NAME),
        backup_sftp_host=_host(data, "backup_sftp_host", defaults.backup_sftp_host),
        backup_sftp_known_hosts=_path(data, "backup_sftp_known_hosts", defaults.backup_sftp_known_hosts),
        backup_sftp_dir=sftp_dir,
        backup_account_password_file=_path(data, "backup_account_password_file", defaults.backup_account_password_file),
        backup_encryption_key_file=_path(data, "backup_encryption_key_file", defaults.backup_encryption_key_file),
        backup_unc=backup_unc,
        backup_unc_domain=_text(data, "backup_unc_domain", defaults.backup_unc_domain, ACCOUNT_NAME),
        backup_unc_user=_text(data, "backup_unc_user", defaults.backup_unc_user, ACCOUNT_NAME),
        poll_interval_s=_integer(data, "poll_interval_s", defaults.poll_interval_s, 15, 3600),
        marker_alert_percent=_integer(data, "marker_alert_percent", defaults.marker_alert_percent, 0, 100),
        paper_alert_percent=_integer(data, "paper_alert_percent", defaults.paper_alert_percent, 0, 100),
        offline_alert_s=_integer(data, "offline_alert_s", defaults.offline_alert_s, 60, 86400),
        forbidden_config_paths=_prefixes(data),
        max_print_bytes=_integer(data, "max_print_bytes", defaults.max_print_bytes, 1, 4 * 1000 * 1000 * 1000),
        scan_retention_days=_integer(data, "scan_retention_days", defaults.scan_retention_days, 1, 3650),
        scan_quota_bytes=_integer(data, "scan_quota_bytes", defaults.scan_quota_bytes, SCAN_QUOTA_MIN, SCAN_QUOTA_MAX),
        scan_job_timeout_s=_integer(data, "scan_job_timeout_s", defaults.scan_job_timeout_s, 60, 3600),
        scan_job_accept_timeout_s=_integer(data, "scan_job_accept_timeout_s", defaults.scan_job_accept_timeout_s, 15, 600),
        data_dir=Path(data_dir),
    )
