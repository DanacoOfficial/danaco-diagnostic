"""Kopia i przywracanie konfiguracji drukarki (część 3 modułu „Drukarka”); zalążek z sygnaturami kontraktu.

TODO(część 3): kopia przez EWS BackupAndRestore i SFTP, rejestr `data/printer/backups.json`, przywracanie z kontrolą po.
"""

from __future__ import annotations

from typing import Any

from .printer_ews import PrinterNotImplemented

FEATURE = "kopie konfiguracji"


def list_backups() -> list[dict[str, Any]]:
    raise PrinterNotImplemented(FEATURE)


def create_backup(actor: str) -> dict[str, Any]:
    raise PrinterNotImplemented(FEATURE)


def restore_backup(backup_id: str, actor: str) -> dict[str, Any]:
    raise PrinterNotImplemented(FEATURE)


def delete_backup(backup_id: str, actor: str) -> None:
    raise PrinterNotImplemented(FEATURE)


def restore_checklist() -> list[dict[str, Any]]:
    raise PrinterNotImplemented(FEATURE)
