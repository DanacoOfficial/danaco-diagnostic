"""Drukowanie z wariantami przez IPP (część 4 modułu „Drukarka”); zalążek z sygnaturami kontraktu.

TODO(część 4): presety, Validate-Job, Print-Job z oknem potwierdzenia, audyt `data/printer/print-audit.jsonl`.
"""

from __future__ import annotations

from typing import Any

from .printer_ews import PrinterNotImplemented

FEATURE = "drukowanie"


def list_presets() -> list[dict[str, Any]]:
    raise PrinterNotImplemented(FEATURE)


def validate_print(file_path: str, preset: str, copies: int) -> dict[str, Any]:
    raise PrinterNotImplemented(FEATURE)


def submit_print(file_path: str, preset: str, copies: int, actor: str) -> dict[str, Any]:
    raise PrinterNotImplemented(FEATURE)


def job_status(job_id: int) -> dict[str, Any]:
    raise PrinterNotImplemented(FEATURE)
