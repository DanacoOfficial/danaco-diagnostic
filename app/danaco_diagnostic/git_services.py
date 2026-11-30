# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Usługi wspólne odczytów i akcji strony „Git”: ustawienia, wykonawca git, historia czynności i wyszukiwanie klonu po identyfikatorze."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import git_clones
from .git_journal import Journal
from .git_reads import Repo
from .git_runner import Runner
from .git_settings import GitSettings
from .settings import Ustawienia


@dataclass(frozen=True)
class Services:
    settings: GitSettings
    server: str
    runner: Runner
    journal: Journal

    def clones(self) -> list[git_clones.Clone]:
        return git_clones.discover(self.settings, self.server)

    def repo(self, repo_id: Any) -> Repo:
        return Repo(self.runner, self.settings, git_clones.find(self.settings, self.server, repo_id))


def services(ustawienia: Ustawienia) -> Services:
    settings: GitSettings = ustawienia.git_repositories
    return Services(settings, ustawienia.serwer, Runner(settings, ustawienia.serwer), Journal(Path(ustawienia.katalog_danych) / "git"))
