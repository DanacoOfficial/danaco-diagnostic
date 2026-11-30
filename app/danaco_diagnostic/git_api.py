# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Odczyty strony „Git” w rejestrze odczytów zarządzania (`odczyty_zarzadzania.ODCZYTY`): ten sam kod działa na serwerze strony i, przez SSH, na drugim.

Strona woła `POST /api/zarzadzanie/odczyt` z `serwer`, `odczyt` i `parametry`. Każdy odczyt wymaga sesji (jak pozostałe odczyty zarządzania) i niczego nie zmienia.
Błędy git wracają jako `BladAkcji` z kodem i komunikatem po polsku.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from . import git_queue, git_reads
from .git_runner import GitError
from .git_services import Services, services
from .context import Kontekst
from .authentication import BladAkcji


def _params(parameters: Any) -> dict[str, Any]:
    if parameters is None:
        return {}
    if not isinstance(parameters, dict):
        raise BladAkcji("zle-zadanie", "Parametry odczytu muszą być obiektem JSON.")
    return parameters


def _guard(function: Callable[[Services, dict[str, Any]], dict[str, Any]]) -> Callable[[Kontekst, Any], dict[str, Any]]:
    def read(k: Kontekst, parameters: Any) -> dict[str, Any]:
        try:
            return function(services(k.ustawienia), _params(parameters))
        except GitError as error:
            raise BladAkcji(error.code, error.message) from error
    return read


def _list(s: Services, _: dict[str, Any]) -> dict[str, Any]:
    return {"serwer": s.server, **git_queue.list_repositories(s.runner, s.settings, s.clones(), s.journal)}


def _status(s: Services, p: dict[str, Any]) -> dict[str, Any]:
    repo = s.repo(p.get("repo"))
    return {"serwer": s.server, "repo": repo.clone.id, "klon": repo.clone.public(), **git_reads.status_view(repo)}


def _queue(s: Services, p: dict[str, Any]) -> dict[str, Any]:
    repo = s.repo(p.get("repo"))
    return {"serwer": s.server, "repo": repo.clone.id, "klon": repo.clone.public(), **git_queue.queue_view(repo, s.journal)}


def _simple(function: Callable[..., dict[str, Any]], *, with_params: bool = True) -> Callable[[Services, dict[str, Any]], dict[str, Any]]:
    def read(s: Services, p: dict[str, Any]) -> dict[str, Any]:
        repo = s.repo(p.get("repo"))
        return {"serwer": s.server, "repo": repo.clone.id, **(function(repo, p) if with_params else function(repo))}
    return read


def _actions(s: Services, p: dict[str, Any]) -> dict[str, Any]:
    repo_id = p.get("repo")
    if repo_id is not None:
        s.repo(repo_id)
    limit = p.get("limit", 30)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise GitError("dane-niepoprawne", "Limit historii czynności to liczba od 1 do 100.")
    return {"serwer": s.server, "wpisy": s.journal.recent(repo_id, limit)}


ODCZYTY: dict[str, Callable[[Kontekst, Any], dict[str, Any]]] = {
    "git-repozytoria": _guard(_list),
    "git-status": _guard(_status),
    "git-kolejka": _guard(_queue),
    "git-diff": _guard(_simple(git_reads.diff_view)),
    "git-historia": _guard(_simple(git_reads.history_view)),
    "git-commit": _guard(_simple(git_reads.commit_view)),
    "git-galezie": _guard(_simple(git_reads.branches_view, with_params=False)),
    "git-porownanie": _guard(_simple(git_reads.compare_view)),
    "git-czynnosci": _guard(_actions),
}
