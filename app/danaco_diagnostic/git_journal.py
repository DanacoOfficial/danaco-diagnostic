# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Historia czynności strony „Git” i odrzucenia z komentarzem dla agenta (pliki JSON w `<dane usługi>/git/`).

Historia przechowuje to, czego potrzebuje cofnięcie: skrót gałęzi przed i po czynności (commit, scalenie, push, cofnięcie), listę plików i wiadomość.
Odrzucenie jest przypisane do końca gałęzi (skrót): nowy commit agenta zdejmuje odrzucenie, bo to już inna zmiana. Zapis jest atomowy (plik
tymczasowy + `os.replace`) i chroniony blokadą procesu; pliki są prywatne (0600). Pliki nie zawierają sekretów.
"""

from __future__ import annotations

import json
import os
import secrets
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_ENTRIES = 500
MAX_FILES_IN_ENTRY = 50
MAX_COMMENT = 2000
_lock = threading.RLock()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Journal:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.journal_file = directory / "journal.json"
        self.rejection_file = directory / "rejections.json"

    def _read(self, path: Path, default: Any) -> Any:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default
        return data if isinstance(data, type(default)) else default

    def _write(self, path: Path, data: Any) -> None:
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        descriptor, name = tempfile.mkstemp(dir=self.directory, prefix=f".{path.name}.")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=1)
                handle.write("\n")
            os.chmod(name, 0o600)
            os.replace(name, path)
        except BaseException:
            Path(name).unlink(missing_ok=True)
            raise

    # --- historia czynności -----------------------------------------------------------------------------------------------------

    def append(self, entry: dict[str, Any]) -> dict[str, Any]:
        with _lock:
            entries: list[dict[str, Any]] = self._read(self.journal_file, [])
            stamp = _now()
            full = {"id": stamp.replace("-", "").replace(":", "") + "-" + secrets.token_hex(3), "czas": stamp, **entry}
            if isinstance(full.get("pliki"), list):
                full["pliki"] = full["pliki"][:MAX_FILES_IN_ENTRY]
            entries.append(full)
            self._write(self.journal_file, entries[-MAX_ENTRIES:])
            return full

    def recent(self, repo: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        with _lock:
            entries: list[dict[str, Any]] = self._read(self.journal_file, [])
        selected = [e for e in entries if isinstance(e, dict) and (repo is None or e.get("repo") == repo)]
        return list(reversed(selected[-limit:]))

    def get(self, entry_id: str) -> dict[str, Any] | None:
        with _lock:
            entries: list[dict[str, Any]] = self._read(self.journal_file, [])
        return next((e for e in entries if isinstance(e, dict) and e.get("id") == entry_id), None)

    def mark_undone(self, entry_id: str, by: str) -> None:
        with _lock:
            entries: list[dict[str, Any]] = self._read(self.journal_file, [])
            for entry in entries:
                if isinstance(entry, dict) and entry.get("id") == entry_id:
                    entry["cofniete_przez"] = by
            self._write(self.journal_file, entries)

    # --- odrzucenia -------------------------------------------------------------------------------------------------------------

    def rejections(self) -> dict[str, dict[str, Any]]:
        with _lock:
            return self._read(self.rejection_file, {})

    @staticmethod
    def key(repo: str, branch: str) -> str:
        return f"{repo}|{branch}"

    def reject(self, repo: str, branch: str, revision: str, comment: str, who: str) -> dict[str, Any]:
        with _lock:
            data = self._read(self.rejection_file, {})
            record = {"repo": repo, "galaz": branch, "rewizja": revision, "komentarz": comment[:MAX_COMMENT], "czas": _now(), "kto": who}
            data[self.key(repo, branch)] = record
            self._write(self.rejection_file, data)
            return record

    def clear_rejection(self, repo: str, branch: str) -> bool:
        with _lock:
            data = self._read(self.rejection_file, {})
            if data.pop(self.key(repo, branch), None) is None:
                return False
            self._write(self.rejection_file, data)
            return True

    def rejection_for(self, repo: str, branch: str, revision: str) -> dict[str, Any] | None:
        record = self.rejections().get(self.key(repo, branch))
        return record if isinstance(record, dict) and record.get("rewizja") == revision else None
