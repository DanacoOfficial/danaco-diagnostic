# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Lista lokalnych klonów git strony „Git”: ustawienia + wykrycie w `danaco-projects/*/repository` i `<konto>/tmp/*-repo/r`.

Klon ma stabilny identyfikator (`projekt-<nazwa>`, `robocze-<funkcja>`, `jawne-<człony ścieżki>`; małe litery, cyfry i myślniki), po którym strona i akcje
go wskazują — ścieżek z przeglądarki serwer nie przyjmuje. Wykrywanie czyta tylko nazwy katalogów (bez uruchamiania git).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from .git_runner import GitError
from .git_settings import GitSettings

ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,99}$")
KIND_LABELS = {"project": "Repozytorium projektu", "work": "Klon roboczy", "explicit": "Z ustawień"}


@dataclass(frozen=True)
class Clone:
    id: str
    name: str
    kind: str
    path: Path
    account: str | None = None

    def public(self) -> dict[str, str | None]:
        return {"id": self.id, "nazwa": self.name, "rodzaj": self.kind, "rodzaj_opis": KIND_LABELS[self.kind], "sciezka": str(self.path), "konto": self.account}


def slug(text: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return value[:80] or "repozytorium"


def _is_repository(path: Path) -> bool:
    return (path / ".git").exists()


def _children(directory: Path) -> list[Path]:
    try:
        with os.scandir(directory) as entries:
            return sorted((Path(e.path) for e in entries if e.is_dir(follow_symlinks=False)), key=lambda p: p.name)
    except OSError:
        return []


def discover(settings: GitSettings, server: str) -> list[Clone]:
    """Wszystkie klony serwera: z ustawień, projekty i klony robocze (bez duplikatów po rzeczywistej ścieżce)."""
    found: list[Clone] = []
    seen_paths: set[str] = set()
    used_ids: set[str] = set()

    def add(clone_id: str, name: str, kind: str, path: Path, account: str | None = None) -> None:
        try:
            real = str(path.resolve())
        except OSError:
            return
        if real in seen_paths or len(found) >= settings.max_repositories or not _is_repository(path):
            return
        candidate, number = clone_id, 2
        while candidate in used_ids:
            candidate = f"{clone_id}-{number}"
            number += 1
        seen_paths.add(real)
        used_ids.add(candidate)
        found.append(Clone(candidate, name, kind, path, account))

    for path in settings.repositories:
        add("jawne-" + slug("-".join(path.parts[-2:])), path.name, "explicit", path)
    if settings.detect:
        for project in _children(settings.projects_root_for(server)):
            add("projekt-" + slug(project.name), project.name, "project", project / "repository")
        roots: list[tuple[Path, str | None]] = [(root, None) for root in settings.work_roots]
        if not settings.work_roots:
            roots = [(account / "tmp", account.name) for account in _children(settings.accounts_root_for(server))]
        for root, account in roots:
            for entry in _children(root):
                if entry.name.endswith("-repo"):
                    feature = entry.name[: -len("-repo")]
                    add("robocze-" + slug(feature), feature, "work", entry / "r", account)
    return found


def find(settings: GitSettings, server: str, clone_id: object) -> Clone:
    """Klon o danym identyfikatorze albo `GitError("repo-nieznane")`."""
    if not isinstance(clone_id, str) or not ID_PATTERN.match(clone_id):
        raise GitError("repo-niepoprawne", "Niepoprawny identyfikator repozytorium.")
    for clone in discover(settings, server):
        if clone.id == clone_id:
            return clone
    raise GitError("repo-nieznane", f"Nie ma na tym serwerze repozytorium {clone_id}. Odśwież listę.")
