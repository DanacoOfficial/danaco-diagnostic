# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Mock API GitHub dla testów stron „Projekty” i „Repozytoria”: transport w pamięci (`KlientGitHub(transport=…)`), bez sieci i bez tokenu.

Konto `DanacoGroup` ma trzy repozytoria: `danaco-app` (CI przechodzi, jeden PR), `danaco-api` (CI nie przechodzi, brak PR) i `danaco-lib` (bez workflow, bez commitów
CI). Ścieżki odpowiadają prawdziwemu API: `/user/repos`, `/repos/<r>`, `/repos/<r>/commits/<ref>`, `/repos/<r>/commits?sha=`, `/repos/<r>/commits/<sha>/status`,
`/repos/<r>/pulls`, `/repos/<r>/actions/runs`. Uprawnienie `checks` jest celowo niedostępne (403), jak w tokenie drobnoziarnistym serwera.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlsplit

TOKEN_PROBNY = "github_pat_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
SHA = {"danaco-app": "a" * 40, "danaco-api": "b" * 40, "danaco-lib": "c" * 40}
SHA_PR = "d" * 40


def _repo(nazwa: str, **dodatkowe: Any) -> dict[str, Any]:
    return {"name": nazwa, "full_name": f"DanacoGroup/{nazwa}", "owner": {"login": "DanacoGroup"}, "private": True, "archived": False, "default_branch": "main",
            "pushed_at": "2026-10-20T10:00:00Z", "html_url": f"https://github.com/DanacoGroup/{nazwa}", "description": f"Repozytorium {nazwa}", "language": "Python", **dodatkowe}


REPOZYTORIA = [_repo("danaco-app"), _repo("danaco-api"), _repo("danaco-lib", language=None),
               {**_repo("obce-repo"), "owner": {"login": "ktos-inny"}}]


class MockGitHub:
    """Transport `(metoda, sciezka, naglowki) → (status, naglowki, dane)` z licznikiem wywołań i możliwością wymuszenia błędu."""

    def __init__(self, blad: int | None = None, rzuc: Exception | None = None) -> None:
        self.wywolania: list[str] = []
        self.naglowki: list[dict[str, str]] = []
        self.blad = blad
        self.rzuc = rzuc

    def __call__(self, metoda: str, sciezka: str, naglowki: dict[str, str]) -> tuple[int, dict[str, str], Any]:
        self.wywolania.append(sciezka)
        self.naglowki.append(dict(naglowki))
        if self.rzuc is not None:
            raise self.rzuc
        odpowiedz = {"x-ratelimit-remaining": "4990"}
        if self.blad is not None:
            return self.blad, odpowiedz, {"message": "blad"}
        adres = urlsplit(sciezka)
        zapytanie = {k: v[0] for k, v in parse_qs(adres.query).items()}
        czesci = [c for c in adres.path.split("/") if c]
        if czesci == ["user", "repos"]:
            strona = int(zapytanie.get("page", "1"))
            return 200, odpowiedz, REPOZYTORIA if strona == 1 else []
        if len(czesci) >= 3 and czesci[0] == "repos":
            nazwa = czesci[2]
            reszta = czesci[3:]
            repo = next((r for r in REPOZYTORIA if r["name"] == nazwa and r["owner"]["login"] == "DanacoGroup"), None)
            if repo is None:
                return 404, odpowiedz, {"message": "Not Found"}
            return self._repo(nazwa, repo, reszta, zapytanie, odpowiedz)
        return 404, odpowiedz, {"message": "Not Found"}

    def _repo(self, nazwa: str, repo: dict[str, Any], reszta: list[str], zapytanie: dict[str, str], odpowiedz: dict[str, str]) -> tuple[int, dict[str, str], Any]:
        if not reszta:
            return 200, odpowiedz, repo
        if reszta[0] == "commits" and len(reszta) == 1:
            return 200, odpowiedz, [self._commit(nazwa, SHA[nazwa], f"Commit {i} w {nazwa}") for i in range(3)]
        if reszta[0] == "commits" and len(reszta) == 2:
            return 200, odpowiedz, self._commit(nazwa, SHA[nazwa], f"Ostatni commit w {nazwa}")
        if reszta[0] == "commits" and len(reszta) == 3 and reszta[2] == "check-runs":
            return 403, odpowiedz, {"message": "Resource not accessible by personal access token"}
        if reszta[0] == "commits" and len(reszta) == 3 and reszta[2] == "status":
            return 200, odpowiedz, {"state": "pending", "statuses": []}
        if reszta[0] == "pulls":
            if nazwa == "danaco-app":
                return 200, odpowiedz, [{"number": 7, "title": "Dodaj widok projektów", "user": {"login": "danaco-nexus-agent"}, "draft": False, "head": {"ref": "feature/projects", "sha": SHA_PR},
                                         "base": {"ref": "main"}, "updated_at": "2026-10-20T12:00:00Z", "html_url": "https://github.com/DanacoGroup/danaco-app/pull/7"}]
            return 200, odpowiedz, []
        if reszta[0] == "actions" and reszta[1] == "runs":
            sha = zapytanie.get("head_sha")
            if nazwa == "danaco-lib":
                return 200, odpowiedz, {"workflow_runs": []}
            if sha == SHA_PR:
                return 200, odpowiedz, {"workflow_runs": [self._przebieg(1, "Testy", "in_progress", None, "feature/projects", SHA_PR)]}
            wynik = "success" if nazwa == "danaco-app" else "failure"
            przebiegi = [self._przebieg(2, "Testy", "completed", wynik, "main", SHA[nazwa]), self._przebieg(3, "Lint", "completed", "success", "main", SHA[nazwa])]
            return 200, odpowiedz, {"workflow_runs": przebiegi}
        return 404, odpowiedz, {"message": "Not Found"}

    @staticmethod
    def _commit(nazwa: str, sha: str, temat: str) -> dict[str, Any]:
        return {"sha": sha, "html_url": f"https://github.com/DanacoGroup/{nazwa}/commit/{sha}",
                "commit": {"message": temat + "\n\nOpis dłuższy", "author": {"name": "Danaco Agent", "date": "2026-10-20T09:00:00Z"}}}

    @staticmethod
    def _przebieg(identyfikator: int, nazwa: str, stan: str, wynik: str | None, galaz: str, sha: str) -> dict[str, Any]:
        return {"id": identyfikator, "name": nazwa, "status": stan, "conclusion": wynik, "head_branch": galaz, "head_sha": sha, "event": "push", "created_at": "2026-10-20T09:05:00Z",
                "html_url": f"https://github.com/DanacoGroup/actions/runs/{identyfikator}"}
