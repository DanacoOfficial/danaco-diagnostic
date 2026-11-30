# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pomoce testów strony „Git”: tymczasowe repozytoria git (zdalne repozytorium gołe + klon), bez sieci i bez prawdziwych repozytoriów."""

from __future__ import annotations

import os
import pwd
import subprocess
from pathlib import Path
from typing import Any

from danaco_diagnostic import git_settings
from danaco_diagnostic.git_runner import Runner
from danaco_diagnostic.git_settings import GitSettings
from danaco_diagnostic.settings import Ustawienia

from .base import PrzypadekZKatalogiem, ustawienia_probne

ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C.UTF-8", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
       "GIT_AUTHOR_NAME": "Agent", "GIT_AUTHOR_EMAIL": "agent@example.com", "GIT_COMMITTER_NAME": "Agent", "GIT_COMMITTER_EMAIL": "agent@example.com"}


def git(katalog: Path, *argumenty: str, wejscie: bytes | None = None) -> str:
    """Polecenie git w katalogu testu (jako bieżące konto); błąd to wyjątek."""
    wynik = subprocess.run(["git", "-C", str(katalog), "-c", "init.defaultBranch=main", *argumenty], input=wejscie, capture_output=True, env=ENV, check=False)
    if wynik.returncode != 0:
        raise AssertionError(f"git {' '.join(argumenty)} nie powiodło się: {wynik.stderr.decode(errors='replace')}")
    return wynik.stdout.decode("utf-8", errors="replace").strip()


def zapisz(katalog: Path, sciezka: str, tresc: str) -> None:
    plik = katalog / sciezka
    plik.parent.mkdir(parents=True, exist_ok=True)
    plik.write_text(tresc, encoding="utf-8")


def zatwierdz(katalog: Path, komunikat: str, **pliki: str) -> str:
    """Zapisuje pliki (nazwa z `__` zamiast `/`), dodaje wszystko i zatwierdza; zwraca skrót."""
    for nazwa, tresc in pliki.items():
        zapisz(katalog, nazwa.replace("__", "/"), tresc)
    git(katalog, "add", "-A")
    git(katalog, "commit", "-q", "-m", komunikat)
    return git(katalog, "rev-parse", "HEAD")


def konto_biezace() -> str:
    return pwd.getpwuid(os.getuid()).pw_name


class PrzypadekGit(PrzypadekZKatalogiem):
    """Zdalne repozytorium gołe `zdalne.git` i klon `klon` (gałąź `main` z dwoma commitami wypchniętymi do zdalnego)."""

    def setUp(self) -> None:
        super().setUp()
        self.zdalne = self.katalog / "zdalne.git"
        self.klon = self.katalog / "robocze" / "funkcja-repo" / "r"
        self.klon.parent.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.zdalne)], check=True, env=ENV)
        subprocess.run(["git", "clone", "-q", str(self.zdalne), str(self.klon)], check=True, env=ENV, capture_output=True)
        git(self.klon, "checkout", "-q", "-B", "main")
        zatwierdz(self.klon, "Pierwszy", **{"README.md": "# Projekt\n", "app__a.py": "x = 1\nprint(x)\n"})
        zatwierdz(self.klon, "Drugi", **{"app__b.py": "y = 2\n"})
        git(self.klon, "push", "-q", "origin", "main")
        git(self.klon, "fetch", "-q", "origin")

    def surowe(self, **pola: Any) -> dict[str, Any]:
        dane: dict[str, Any] = {"repositories": [str(self.klon)], "detect": False, "owner": konto_biezace(), "ssh_key_dir": str(self.katalog / "klucze")}
        dane.update(pola)
        return dane

    def ustawienia_git(self, **pola: Any) -> GitSettings:
        return git_settings.from_dict(self.surowe(**pola))

    def ustawienia(self, **pola: Any) -> Ustawienia:
        return ustawienia_probne(self.katalog, git_repositories=self.surowe(**pola))

    def runner(self, **pola: Any) -> Runner:
        return Runner(self.ustawienia_git(**pola), "danaco-nexus")
