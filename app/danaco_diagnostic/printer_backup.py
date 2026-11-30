# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kopie konfiguracji drukarki HP: utworzenie, lista, przywracanie i usuwanie (część 3 modułu „Drukarka”).

Drukarka zapisuje i czyta plik kopii na udziale SMB komputera biurowego (formularz EWS `BackupAndRestore`), a serwer
przenosi go przez SFTP (`printer_sftp`). Kopie leżą w `backup_dir` (0600), rejestr w `data/printer/backups.json`
(zapis atomowy). Operacje zmieniające są serializowane: jedna naraz w procesie i między procesami (`flock`).
"""

import contextlib
import fcntl
import hashlib
import json
import os
import re
import stat
import threading
import time
import zipfile
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import printer_settings
from .files import zapisz_atomowo
from .printer_ews import EwsClient, PrinterAuthError, PrinterError, PrinterFormError, PrinterUnavailable, login_check
from .printer_ipp import IppClient
from .printer_settings import printer_data_path
from .printer_sftp import SftpClient, SftpError, validate_name

EWS_BACKUP_PAGE = "/hp/device/BackupAndRestore/Index"
REGISTRY_FILE = "backups.json"
LOCK_FILE = "backups.lock"
REGISTRY_VERSION = 1
RETENTION = 10
POLL_INTERVAL_S = 5
BACKUP_WAIT_S = 600
RESTORE_WAIT_S = 600
RESTART_WAIT_S = 120
MAX_ENCRYPTION_KEY = 32
BACKUP_ID = re.compile(r"^\d{8}-\d{6}$")
PRINTER_BACKUP_NAME = re.compile(r"^AdminBackup_[A-Za-z0-9_.-]+\.backup\.zip$")
SOURCES = ("manual", "scheduled", "imported")
IMPORT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.backup\.zip$")
COPY_CHUNK = 1024 * 1024
PUBLIC_FIELDS = ("id", "name", "created_at", "size", "sha256", "source", "actor", "restored_at", "restored_by")
RESOURCES = Path(__file__).resolve().parent / "resources" / "printer"
RESTORE_SCRIPT = "office-computer-restore.ps1"

_lock = threading.Lock()


class BackupError(PrinterError):
    code = "printer_backup"


class BackupIntegrityError(BackupError):
    code = "printer_backup_integrity"


class BackupNotFound(PrinterFormError):
    pass


class BackupBusy(PrinterFormError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _monotonic() -> float:
    return time.monotonic()


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _settings() -> Any:
    return printer_settings.load()


def _sftp(settings: Any) -> SftpClient:
    return SftpClient(settings)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _file_name(backup_id: str) -> str:
    return f"config-backup-{backup_id}.backup.zip"


def _check_id(backup_id: Any) -> str:
    if not isinstance(backup_id, str) or not BACKUP_ID.match(backup_id):
        raise BackupNotFound("Nieprawidłowy identyfikator kopii (oczekiwany format RRRRMMDD-GGMMSS).")
    return backup_id


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _registry_path(settings: Any) -> Path:
    return printer_data_path(settings, REGISTRY_FILE)


def _read_registry(settings: Any) -> list[dict[str, Any]]:
    """Wpisy rejestru; brak pliku to pusty rejestr, plik uszkodzony to błąd (bez nadpisania)."""
    path = _registry_path(settings)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        raise BackupError(f"Rejestr kopii {path} jest nieczytelny albo uszkodzony; popraw go ręcznie.") from error
    entries = data.get("backups") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not all(isinstance(e, dict) and BACKUP_ID.match(str(e.get("id"))) for e in entries):
        raise BackupError(f"Rejestr kopii {path} ma nieprawidłową budowę; popraw go ręcznie.")
    return entries


def _write_registry(settings: Any, entries: list[dict[str, Any]]) -> None:
    entries = sorted(entries, key=lambda e: e["id"], reverse=True)
    text = json.dumps({"version": REGISTRY_VERSION, "backups": entries}, ensure_ascii=False, indent=2) + "\n"
    zapisz_atomowo(_registry_path(settings), text, 0o600)


def _backup_dir(settings: Any) -> Path:
    directory = Path(settings.backup_dir)
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError as error:
        raise BackupError(f"Nie można utworzyć katalogu kopii {directory}: {error.strerror or error}.") from error
    if not os.access(directory, os.W_OK | os.X_OK):
        raise BackupError(f"Brak prawa zapisu do katalogu kopii {directory}.")
    return directory


@contextlib.contextmanager
def _exclusive(settings: Any) -> Iterator[None]:
    """Jedna operacja zmieniająca naraz; druga kończy się od razu błędem zamiast czekać minutami."""
    busy = BackupBusy("Trwa inna operacja na kopiach konfiguracji drukarki. Spróbuj po jej zakończeniu.")
    if not _lock.acquire(blocking=False):
        raise busy
    try:
        path = printer_data_path(settings, LOCK_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise busy from None
            yield
        finally:
            os.close(descriptor)
    finally:
        _lock.release()


exclusive = _exclusive  # publiczna nazwa blokady operacji na kopiach: używa jej też skanowanie (`printer_scan`), żeby nie szło w trakcie przywracania


def _public(entry: dict[str, Any]) -> dict[str, Any]:
    return {key: entry[key] for key in PUBLIC_FIELDS if key in entry}


def _secrets(settings: Any) -> tuple[str, str]:
    """Klucz szyfrowania kopii i hasło konta udziału, czytane przy każdym użyciu."""
    try:
        key = printer_settings.read_secret(settings.backup_encryption_key_file)
        password = printer_settings.read_secret(settings.backup_account_password_file)
    except (OSError, ValueError) as error:
        raise BackupError(f"Brak klucza szyfrowania kopii albo hasła konta udziału kopii: {error}") from None
    if not key or len(key) > MAX_ENCRYPTION_KEY:
        raise BackupError(f"Klucz szyfrowania kopii musi mieć od 1 do {MAX_ENCRYPTION_KEY} znaków.")
    if not password:
        raise BackupError("Plik hasła konta udziału kopii jest pusty.")
    return key, password


def _submit(settings: Any, changes: dict[str, str], operation: str) -> None:
    """Formularz `BackupAndRestore`; sekrety idą w `extra` (bez porównania), skutek sprawdza plik na udziale albo powrót drukarki."""
    key, password = _secrets(settings)
    changes = {**changes, "Domain": settings.backup_unc_domain, "Username": settings.backup_unc_user}
    with EwsClient(settings) as ews:
        result = ews.submit_form(EWS_BACKUP_PAGE, changes, button="FormButtonSubmit", button_value="OK",
                                 extra={"EncryptionKey": key, "Password": password}, verify=False)
    if not result.ok:
        raise PrinterFormError(f"Drukarka odrzuciła polecenie {operation} (HTTP {result.status}): {result.message[:200]}")


def list_backups() -> list[dict[str, Any]]:
    """Kopie z rejestru, od najnowszej."""
    return [_public(e) for e in sorted(_read_registry(_settings()), key=lambda e: e["id"], reverse=True)]


def _wait_for_printer_file(sftp: SftpClient, before: set[str]) -> tuple[str, int]:
    """Nowy plik `AdminBackup_*.backup.zip`, gdy jego rozmiar nie zmienia się między dwoma odczytami."""
    deadline = _monotonic() + BACKUP_WAIT_S
    previous: dict[str, int] = {}
    last_error: SftpError | None = None
    while True:
        try:
            current = {f.name: f.size for f in sftp.list() if PRINTER_BACKUP_NAME.match(f.name) and f.name not in before}
            last_error = None
        except SftpError as error:
            current, last_error = {}, error
        stable = sorted(name for name, size in current.items() if size > 0 and previous.get(name) == size)
        if stable:
            return stable[-1], current[stable[-1]]
        previous = current
        if _monotonic() >= deadline:
            reason = f" Ostatni błąd SFTP: {last_error}" if last_error else ""
            raise BackupError(f"Drukarka nie zapisała pliku kopii na udziale w ciągu {BACKUP_WAIT_S // 60} minut.{reason}")
        _sleep(POLL_INTERVAL_S)


def _download(sftp: SftpClient, directory: Path, remote: str, size: int, backup_id: str) -> tuple[Path, str]:
    """Pobranie do pliku tymczasowego, kontrola rozmiaru i ZIP, podmiana na nazwę docelową, potwierdzenie SHA-256."""
    target = directory / _file_name(backup_id)
    if target.exists():
        raise BackupError(f"Plik kopii {target.name} już istnieje; spróbuj za sekundę.")
    partial = directory / f".{target.name}.part"
    try:
        sftp.download(remote, partial)
        os.chmod(partial, 0o600)
        actual = partial.stat().st_size
        if actual != size:
            raise BackupIntegrityError(f"Pobrany plik ma {actual} B zamiast {size} B; kopia nie została zapisana.")
        if not zipfile.is_zipfile(partial):
            raise BackupIntegrityError("Pobrany plik nie jest archiwum ZIP; kopia nie została zapisana.")
        digest = _sha256(partial)
        os.replace(partial, target)
    finally:
        with contextlib.suppress(FileNotFoundError):
            partial.unlink()
    if _sha256(target) != digest:
        with contextlib.suppress(FileNotFoundError):
            target.unlink()
        raise BackupIntegrityError("Suma SHA-256 zapisanej kopii różni się od pobranej; kopia nie została zapisana.")
    return target, digest


def _save_with_retention(settings: Any, entries: list[dict[str, Any]], directory: Path) -> list[str]:
    """Zapis rejestru z `RETENTION` najnowszymi wpisami, potem usunięcie plików starszych kopii; zwraca ich identyfikatory."""
    entries = sorted(entries, key=lambda e: e["id"], reverse=True)
    _write_registry(settings, entries[:RETENTION])
    removed = [e["id"] for e in entries[RETENTION:]]
    for backup_id in removed:
        with contextlib.suppress(FileNotFoundError):
            (directory / _file_name(backup_id)).unlink()
    return removed


def create_backup(actor: str, source: str = "manual") -> dict[str, Any]:
    """Kopia w drukarce, pobranie przez SFTP, zapis z SHA-256 i wpis w rejestrze, usunięcie z komputera, retencja."""
    if source not in SOURCES:
        raise PrinterFormError(f"Nieznane źródło kopii: {source[:40]!r}.")
    settings = _settings()
    with _exclusive(settings):
        entries = _read_registry(settings)
        directory = _backup_dir(settings)
        _secrets(settings)
        sftp = _sftp(settings)
        before = {f.name for f in sftp.list()}
        _submit(settings, {"BackupRestore": "Backup", "CommonFolderPath": settings.backup_unc}, "utworzenia kopii")
        remote, size = _wait_for_printer_file(sftp, before)
        created = _now()
        backup_id = created.strftime("%Y%m%d-%H%M%S")
        path, digest = _download(sftp, directory, remote, size, backup_id)
        entry = {"id": backup_id, "name": path.name, "created_at": _iso(created), "size": size, "sha256": digest,
                 "source": source, "actor": actor, "printer_file": remote}
        removed = _save_with_retention(settings, [entry, *entries], directory)
        warnings = []
        try:
            sftp.remove(remote)
            remote_removed = True
        except SftpError as error:
            remote_removed = False
            warnings.append(f"Plik {remote} został na komputerze biurowym: {error}")
        return {**_public(entry), "remote_removed": remote_removed, "removed_by_retention": removed, "warnings": warnings}


def _entry(entries: list[dict[str, Any]], backup_id: str) -> dict[str, Any]:
    entry = next((e for e in entries if e["id"] == backup_id), None)
    if entry is None:
        raise BackupNotFound(f"Nie ma kopii {backup_id} w rejestrze.")
    return entry


def _verified_file(settings: Any, entry: dict[str, Any]) -> Path:
    path = Path(settings.backup_dir) / _file_name(entry["id"])
    try:
        digest = _sha256(path)
    except OSError as error:
        raise BackupIntegrityError(f"Brak pliku kopii {path.name} na serwerze ({error.strerror or error}).") from error
    if digest != entry.get("sha256"):
        raise BackupIntegrityError(f"Suma SHA-256 pliku {path.name} nie zgadza się z rejestrem; przywracanie wstrzymane.")
    return path


def _printer_responds(settings: Any) -> bool:
    try:
        IppClient(settings).get_attributes(["printer-state"])
    except PrinterError:
        return False
    return True


def _wait_for_return(settings: Any) -> bool:
    """Czeka na restart (zniknięcie drukarki do `RESTART_WAIT_S`) i powrót z działającym logowaniem; zwraca, czy restart widziano."""
    start = _monotonic()
    restarted = False
    while not restarted and _monotonic() - start < RESTART_WAIT_S:
        restarted = not _printer_responds(settings)
        if not restarted:
            _sleep(POLL_INTERVAL_S)
    while True:
        if _printer_responds(settings):
            try:
                if login_check(settings):
                    return restarted
                raise PrinterAuthError("Drukarka wróciła po przywracaniu, ale logowanie administratora nie działa; "
                                       "hasło z kopii może różnić się od pliku hasła administratora.")
            except PrinterUnavailable:
                pass
        if _monotonic() - start >= RESTORE_WAIT_S:
            raise PrinterUnavailable(f"Drukarka nie wróciła w ciągu {RESTORE_WAIT_S // 60} minut od przywracania; "
                                     "kopia na serwerze jest nienaruszona.")
        _sleep(POLL_INTERVAL_S)


def restore_backup(backup_id: str, actor: str) -> dict[str, Any]:
    """Przywrócenie konfiguracji drukarki z kopii serwera; kopia serwerowa nigdy nie jest usuwana."""
    backup_id = _check_id(backup_id)
    settings = _settings()
    with _exclusive(settings):
        entries = _read_registry(settings)
        entry = _entry(entries, backup_id)
        path = _verified_file(settings, entry)
        remote = validate_name(path.name)
        _secrets(settings)
        sftp = _sftp(settings)
        sftp.upload(path, remote)
        uploaded = next((f.size for f in sftp.list() if f.name == remote), None)
        if uploaded != entry["size"]:
            with contextlib.suppress(SftpError):
                sftp.remove(remote)
            raise BackupIntegrityError(f"Plik na komputerze ma {uploaded} B zamiast {entry['size']} B; przywracanie wstrzymane.")
        unc = str(settings.backup_unc).rstrip("\\")
        try:
            _submit(settings, {"BackupRestore": "Restore", "BackupFileToRestore": f"{unc}\\{remote}"}, "przywracania")
        except PrinterFormError:
            with contextlib.suppress(SftpError):
                sftp.remove(remote)
            raise
        restarted = _wait_for_return(settings)
        warnings = [] if restarted else [f"Nie zaobserwowano restartu drukarki w ciągu {RESTART_WAIT_S} s; sprawdź ustawienia ręcznie."]
        remote_removed = False
        if restarted:
            try:
                sftp.remove(remote)
                remote_removed = True
            except SftpError as error:
                warnings.append(f"Plik {remote} został na komputerze biurowym: {error}")
        else:
            warnings.append(f"Plik {remote} został na komputerze biurowym (drukarka mogła go jeszcze czytać).")
        restored = _iso(_now())
        entry.update(restored_at=restored, restored_by=actor)
        _write_registry(settings, entries)
        return {"ok": True, "id": backup_id, "restored_at": restored, "restart_observed": restarted, "login_ok": True,
                "remote_removed": remote_removed, "warnings": warnings}


def delete_backup(backup_id: str, actor: str) -> None:
    """Usunięcie kopii z rejestru i jej pliku z serwera (najpierw rejestr, żeby nie zostawić wpisu bez pliku)."""
    backup_id = _check_id(backup_id)
    settings = _settings()
    with _exclusive(settings):
        entries = _read_registry(settings)
        _entry(entries, backup_id)
        _write_registry(settings, [e for e in entries if e["id"] != backup_id])
        with contextlib.suppress(FileNotFoundError):
            (Path(settings.backup_dir) / _file_name(backup_id)).unlink()


def import_source(settings: Any, name: Any) -> Path:
    """Plik do importu: sama nazwa pliku w katalogu sekretów drukarki (katalog nadrzędny `backup_dir`), bez ścieżek."""
    if not isinstance(name, str) or not IMPORT_NAME.match(name):
        raise BackupNotFound("Nazwa pliku do importu musi mieć postać <nazwa>.backup.zip, bez katalogów.")
    return Path(settings.backup_dir).parent / name


def _copy_to_partial(source: Path, partial: Path) -> tuple[os.stat_result, str]:
    """Kopia źródła (bez dowiązań, tylko zwykły plik) do pliku tymczasowego 0600 z SHA-256 liczonym w trakcie; źródło tylko czytane."""
    try:
        descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as error:
        raise BackupNotFound(f"Nie można otworzyć pliku {source} ({error.strerror or error}).") from error
    with os.fdopen(descriptor, "rb") as reader:
        info = os.fstat(reader.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size == 0:
            raise BackupNotFound(f"{source} nie jest niepustym zwykłym plikiem.")
        digest = hashlib.sha256()
        output = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(output, "wb") as writer:
            while chunk := reader.read(COPY_CHUNK):
                digest.update(chunk)
                writer.write(chunk)
            writer.flush()
            os.fsync(writer.fileno())
    return info, digest.hexdigest()


def import_backup(name: str, actor: str) -> dict[str, Any]:
    """Dopisanie istniejącego pliku kopii (np. kopii ręcznej sprzed modułu) do `backup_dir` i rejestru; plik źródłowy zostaje bez zmian.

    Identyfikator kopii to czas modyfikacji pliku (UTC); ta sama treść (SHA-256) nie trafia do rejestru drugi raz.
    """
    settings = _settings()
    source = import_source(settings, name)
    with _exclusive(settings):
        entries = _read_registry(settings)
        directory = _backup_dir(settings)
        if source.parent.resolve() == directory.resolve():
            raise BackupNotFound("Plik do importu nie może leżeć w katalogu kopii modułu.")
        partial = directory / f".import-{os.getpid()}-{threading.get_ident()}.backup.zip.part"
        try:
            info, digest = _copy_to_partial(source, partial)
            if partial.stat().st_size != info.st_size:
                raise BackupIntegrityError(f"Kopia pliku ma {partial.stat().st_size} B zamiast {info.st_size} B; import przerwany.")
            if not zipfile.is_zipfile(partial):
                raise BackupIntegrityError(f"{source.name} nie jest archiwum ZIP; import przerwany.")
            same = next((e for e in entries if e.get("sha256") == digest), None)
            if same is not None:
                raise BackupBusy(f"Ta kopia jest już w rejestrze jako {same['id']}.")
            created = datetime.fromtimestamp(info.st_mtime, timezone.utc).replace(microsecond=0)
            backup_id = created.strftime("%Y%m%d-%H%M%S")
            target = directory / _file_name(backup_id)
            if any(e["id"] == backup_id for e in entries) or target.exists():
                raise BackupBusy(f"Kopia o identyfikatorze {backup_id} już istnieje; import przerwany.")
            os.replace(partial, target)
        finally:
            with contextlib.suppress(FileNotFoundError):
                partial.unlink()
        if _sha256(target) != digest:
            with contextlib.suppress(FileNotFoundError):
                target.unlink()
            raise BackupIntegrityError("Suma SHA-256 zapisanej kopii różni się od źródła; import przerwany.")
        entry = {"id": backup_id, "name": target.name, "created_at": _iso(created), "size": info.st_size, "sha256": digest,
                 "source": "imported", "actor": actor, "imported_from": str(source)}
        removed = _save_with_retention(settings, [entry, *entries], directory)
        return {**_public(entry), "imported_from": str(source), "removed_by_retention": removed}


def restore_checklist() -> list[dict[str, Any]]:
    """Kroki odtworzenia komputera biurowego po reinstalacji Windows (dane do wyświetlenia, nic nie wykonuje)."""
    settings = _settings()
    script = RESOURCES / RESTORE_SCRIPT
    try:
        script_sha = _sha256(script)
    except OSError:
        script_sha = None
    tunnel, unc, user = settings.host, settings.backup_unc, settings.backup_unc_user
    share_host = str(unc).strip("\\").split("\\")[0]
    return [
        {"id": "network", "kind": "manual", "title": "Sieć i tunel",
         "description": f"Zainstaluj WireGuard z tunelem danaco-vrack (adres komputera {tunnel}) i OpenSSH Server. "
                        f"Włącz udostępnianie połączenia internetowego (ICS) na karcie drukarki (adres komputera {share_host}), "
                        "profil sieci tej karty: Prywatna."},
        {"id": "secret-files", "kind": "manual", "title": "Pliki z hasłami",
         "description": "W sesji odblokowanej przez Danaco Official skopiuj na komputer: hasło konta udziału kopii "
                        f"({settings.backup_account_password_file}), klucz publiczny SFTP ({settings.backup_sftp_key}.pub) "
                        "oraz plik z nowym hasłem konta skany."},
        {"id": "script", "kind": "script", "title": "Skrypt odtworzenia",
         "description": f"Uruchom w PowerShell jako administrator: konta skany i {user}, udziały Skany i {unc}, "
                        "reguły zapory dla portów 8080 i 631 tylko od serwerów, przekierowania portów do drukarki, SFTP z chroot.",
         "script": {"name": RESTORE_SCRIPT, "path": f"app/danaco_diagnostic/resources/printer/{RESTORE_SCRIPT}", "sha256": script_sha},
         "command": f"powershell -NoProfile -ExecutionPolicy Bypass -File .\\{RESTORE_SCRIPT} -SkanyPasswordFile <plik> "
                    "-BackupPasswordFile <plik> -BackupPublicKeyFile <plik.pub>"},
        {"id": "cleanup", "kind": "manual", "title": "Usunięcie plików z hasłami",
         "description": "Usuń z komputera pliki z hasłami i kluczem publicznym użyte przez skrypt."},
        {"id": "host-key", "kind": "manual", "title": "Klucz hosta SFTP",
         "description": "Reinstalacja zmienia klucz hosta komputera. Sprawdź odcisk nowego klucza na komputerze i dopiero wtedy "
                        f"zapisz go w {settings.backup_sftp_known_hosts}; do tego czasu kopie przez SFTP są wstrzymane."},
        {"id": "scan-quickset", "kind": "manual", "title": "Szybki zestaw skanowania",
         "description": "Wpisz nowe hasło konta skany w drukarce: Skanowanie > Skanuj do folderu sieciowego > "
                        "Szybkie zestawy > „Skan na pulpit”."},
        {"id": "check", "kind": "check", "title": "Sprawdzenie",
         "description": "Diagnostic > Drukarka > Stan pokazuje drukarkę; utwórz nową kopię konfiguracji, żeby sprawdzić SFTP i udział."},
        {"id": "restore", "kind": "manual", "title": "Konfiguracja drukarki",
         "description": "Jeśli drukarka straciła ustawienia, przywróć najnowszą kopię w widoku Kopie konfiguracji."},
    ]
