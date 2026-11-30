# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Ustawienia strony „Git” (sekcja `git_repositories` w `settings.json`; brak sekcji = wartości domyślne z tego modułu).

Strona pokazuje lokalne klony git tego serwera: repozytoria projektów (`<serwer>/danaco-projects/*/repository`), klony robocze agentów
(`<serwer>/danaco-cache/accounts/*/tmp/*-repo/r`) oraz ścieżki podane jawnie. Operacje git idą jako konto właściciela klonów (`sudo -u`), a klucz
SSH GitHuba czyta tylko backend z katalogu sekretów — jego ścieżka nigdy nie trafia do odpowiedzi API.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FIELDS = {
    "repositories", "detect", "projects_root", "work_roots", "owner", "ssh_key_dir", "ssh_key_prefix", "protected_branches", "main_branch",
    "author_name", "author_email", "max_repositories",
}
NAME = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
EMAIL = re.compile(r"^[^@\s<>]{1,64}@[^@\s<>]{1,200}$")
BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")
DEFAULT_OWNER = "danaco-official"
DEFAULT_KEY_DIR = Path("/etc/danaco/secrets/servers")
DEFAULT_AUTHOR_NAME = "danaco-official"
DEFAULT_AUTHOR_EMAIL = "support@danaco-group.pl"
DEFAULT_MAX_REPOSITORIES = 200


class GitSettingsError(ValueError):
    """Niepoprawna sekcja `git_repositories`."""


@dataclass(frozen=True)
class GitSettings:
    repositories: tuple[Path, ...] = ()
    detect: bool = True
    projects_root: Path | None = None
    work_roots: tuple[Path, ...] = ()
    owner: str = DEFAULT_OWNER
    ssh_key_dir: Path = DEFAULT_KEY_DIR
    ssh_key_prefix: str | None = None
    protected_branches: tuple[str, ...] = ("main", "master")
    main_branch: str = "main"
    author_name: str = DEFAULT_AUTHOR_NAME
    author_email: str = DEFAULT_AUTHOR_EMAIL
    max_repositories: int = DEFAULT_MAX_REPOSITORIES

    def projects_root_for(self, server: str) -> Path:
        return self.projects_root or Path("/") / server / "danaco-projects"

    def accounts_root_for(self, server: str) -> Path:
        """Katalog kont serwera: klony robocze leżą w `<konto>/tmp/<funkcja>-repo/r` (gdy `work_roots` nie podaje własnych katalogów)."""
        return Path("/") / server / "danaco-cache" / "accounts"

    def key_prefix_for(self, server: str) -> str:
        return self.ssh_key_prefix if self.ssh_key_prefix is not None else f"{self.owner}-{server}-github-"


def _path(value: Any, name: str) -> Path:
    if not isinstance(value, str) or not value.startswith("/") or "\x00" in value or len(value) > 1024:
        raise GitSettingsError(f"Ustawienia: pole „git_repositories.{name}” musi być ścieżką bezwzględną")
    return Path(value)


def _paths(value: Any, name: str) -> tuple[Path, ...]:
    if not isinstance(value, list) or len(value) > 500:
        raise GitSettingsError(f"Ustawienia: pole „git_repositories.{name}” musi być listą ścieżek")
    return tuple(_path(item, name) for item in value)


def from_dict(data: Any) -> GitSettings:
    if data is None:
        return GitSettings()
    if not isinstance(data, dict):
        raise GitSettingsError("Ustawienia: pole „git_repositories” musi być obiektem")
    unknown = set(data) - FIELDS
    if unknown:
        raise GitSettingsError(f"Ustawienia: pole „git_repositories” zawiera nieznane pola: {', '.join(sorted(unknown))}")
    owner = data.get("owner", DEFAULT_OWNER)
    if not isinstance(owner, str) or not NAME.match(owner):
        raise GitSettingsError("Ustawienia: pole „git_repositories.owner” musi być nazwą konta systemowego")
    detect = data.get("detect", True)
    if not isinstance(detect, bool):
        raise GitSettingsError("Ustawienia: pole „git_repositories.detect” musi być wartością logiczną")
    protected = data.get("protected_branches", ["main", "master"])
    if not isinstance(protected, list) or not protected or any(not isinstance(b, str) or not BRANCH.match(b) for b in protected):
        raise GitSettingsError("Ustawienia: pole „git_repositories.protected_branches” musi być niepustą listą nazw gałęzi")
    main = data.get("main_branch", "main")
    if not isinstance(main, str) or not BRANCH.match(main):
        raise GitSettingsError("Ustawienia: pole „git_repositories.main_branch” musi być nazwą gałęzi")
    name = data.get("author_name", DEFAULT_AUTHOR_NAME)
    email = data.get("author_email", DEFAULT_AUTHOR_EMAIL)
    if not isinstance(name, str) or not name or len(name) > 100 or any(c in name for c in "<>\n\r\x00"):
        raise GitSettingsError("Ustawienia: pole „git_repositories.author_name” musi być krótką nazwą bez znaków <, > i nowego wiersza")
    if not isinstance(email, str) or not EMAIL.match(email):
        raise GitSettingsError("Ustawienia: pole „git_repositories.author_email” musi być adresem e-mail")
    limit = data.get("max_repositories", DEFAULT_MAX_REPOSITORIES)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 2000:
        raise GitSettingsError("Ustawienia: pole „git_repositories.max_repositories” musi być liczbą od 1 do 2000")
    prefix = data.get("ssh_key_prefix")
    if prefix is not None and (not isinstance(prefix, str) or not re.fullmatch(r"[A-Za-z0-9._-]{0,100}", prefix)):
        raise GitSettingsError("Ustawienia: pole „git_repositories.ssh_key_prefix” musi być przedrostkiem nazwy pliku klucza")
    return GitSettings(
        repositories=_paths(data.get("repositories", []), "repositories"), detect=detect,
        projects_root=_path(data["projects_root"], "projects_root") if data.get("projects_root") is not None else None,
        work_roots=_paths(data.get("work_roots", []), "work_roots"), owner=owner,
        ssh_key_dir=_path(data["ssh_key_dir"], "ssh_key_dir") if data.get("ssh_key_dir") is not None else DEFAULT_KEY_DIR,
        ssh_key_prefix=prefix, protected_branches=tuple(protected), main_branch=main, author_name=name, author_email=email, max_repositories=limit,
    )
