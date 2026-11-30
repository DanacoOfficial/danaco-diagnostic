# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kolejka „Oczekuje na zatwierdzenie” i lista klonów strony „Git”.

Pozycja kolejki to coś, co agent zostawił w klonie, a Danaco Official jeszcze nie zatwierdził:
- `zmiany` — niezatwierdzone zmiany w drzewie roboczym (do zatwierdzenia commitem z wybranych plików),
- `galaz` — gałąź lokalna albo zdalna `origin/*` z commitami, których nie ma w `origin/<główna>` (do scalenia fast-forward do głównej i wypchnięcia),
- `glowna` — lokalna gałąź główna z commitami, których nie ma jeszcze na GitHubie (do wypchnięcia).
Gałąź już scalona lokalnie do głównej nie jest osobną pozycją (pokrywa ją pozycja `glowna`). Odrzucenie jest przypisane do skrótu końca gałęzi.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .git_clones import Clone
from .git_journal import Journal
from .git_reads import Repo, count_changes, head_info, read_status, refs_with_counts
from .git_runner import GitError, Runner
from .git_settings import GitSettings


def _short(ref: dict[str, Any]) -> str:
    return ref["galaz"] if ref["lokalna"] else ref["galaz"].removeprefix("origin/")


def build_items(repo: Repo, status: dict[str, Any], refs: list[dict[str, Any]], journal: Journal) -> list[dict[str, Any]]:
    main_names = (repo.settings.main_branch, "master")
    local = {r["galaz"]: r for r in refs if r["lokalna"]}
    local_main = next((local[n] for n in main_names if n in local), None)
    remote = {r["galaz"]: r for r in refs if not r["lokalna"]}
    items: list[dict[str, Any]] = []
    if status["zmiany"]:
        counts = count_changes(status["zmiany"])
        items.append({"id": "zmiany", "typ": "zmiany", "galaz": status["galaz"], "liczby": counts, "pliki": counts["razem"], "stan": "gotowa",
                      "temat": f"Niezatwierdzone zmiany: {counts['razem']}", "czas": None, "autor": None, "rewizja": status["oid"], "komentarz": None})
    candidates = []
    for ref in refs:
        short = _short(ref)
        ahead = ref["przed"] or 0
        if ahead <= 0:
            continue
        if short in main_names:
            if ref["lokalna"]:
                items.append({"id": f"glowna:{short}", "typ": "glowna", "galaz": short, "ref": short, "lokalna": True, "rewizja": ref["rewizja"], "commity": ahead,
                              "za_baza": ref["za"], "ff": True, "wypchnieta": False, "przed_zdalna": ahead, "biezaca": ref["biezaca"], "autor": ref["autor"],
                              "czas": ref["czas"], "temat": ref["temat"], "stan": "gotowa", "komentarz": None})
            continue
        if not ref["lokalna"] and short in local:
            continue
        candidates.append((short, ref))
    for short, ref in candidates:
        if local_main is not None and (local_main["przed"] or 0) > 0 and repo.git(["merge-base", "--is-ancestor", ref["rewizja"], local_main["rewizja"]], ok=(0, 1)).code == 0:
            continue
        counterpart = remote.get(f"origin/{short}") if ref["lokalna"] else ref
        pushed = counterpart is not None and counterpart["rewizja"] == ref["rewizja"]
        ahead_remote = ref["przed"]
        if ref["lokalna"] and counterpart is not None and not pushed:
            ahead_remote = int(repo.text(["rev-list", "--count", f"{counterpart['rewizja']}..{ref['rewizja']}"]) or 0)
        elif pushed:
            ahead_remote = 0
        rejection = journal.rejection_for(repo.clone.id, short, ref["rewizja"])
        state = "odrzucona" if rejection else ("wymaga-rebase" if (ref["za"] or 0) > 0 else "gotowa")
        items.append({"id": f"galaz:{ref['galaz']}", "typ": "galaz", "galaz": short, "ref": ref["galaz"], "lokalna": ref["lokalna"], "rewizja": ref["rewizja"],
                      "commity": ref["przed"], "za_baza": ref["za"], "ff": (ref["za"] or 0) == 0, "wypchnieta": pushed, "przed_zdalna": ahead_remote,
                      "biezaca": ref["biezaca"], "autor": ref["autor"], "czas": ref["czas"], "temat": ref["temat"], "stan": state,
                      "komentarz": rejection["komentarz"] if rejection else None, "odrzucono": rejection["czas"] if rejection else None})
    items.sort(key=lambda i: (i["typ"] != "zmiany", -(_epoch(i.get("czas")))))
    return items


def _epoch(text: str | None) -> float:
    if not text:
        return 0.0
    from datetime import datetime
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return 0.0


def queue_view(repo: Repo, journal: Journal) -> dict[str, Any]:
    status = read_status(repo, untracked="normal")
    base = repo.base_ref()
    refs = refs_with_counts(repo, base) if status["oid"] else []
    return {"baza": base, "pozycje": build_items(repo, status, refs, journal), "galaz": status["galaz"], "operacja": repo.operation()}


def summarize(repo: Repo, journal: Journal) -> dict[str, Any]:
    """Wiersz listy klonów: gałąź, ostatnia rewizja, liczby zmian, rozjazd z upstream i liczba pozycji kolejki."""
    status = read_status(repo)
    base = repo.base_ref()
    refs = refs_with_counts(repo, base) if status["oid"] else []
    items = build_items(repo, status, refs, journal)
    return {**repo.clone.public(), "galaz": status["galaz"], "upstream": status["upstream"], "przed_upstream": status["przed"], "za_upstream": status["za"],
            "zmiany": count_changes(status["zmiany"]), "czysto": not status["zmiany"], "glowa": head_info(repo) if status["oid"] else None, "baza": base,
            "oczekuje": len(items), "oczekuje_rodzaje": sorted({i["typ"] for i in items}), "operacja": repo.operation(), "blad": None}


def list_repositories(runner: Runner, settings: GitSettings, clones: list[Clone], journal: Journal) -> dict[str, Any]:
    def one(clone: Clone) -> dict[str, Any]:
        try:
            return summarize(Repo(runner, settings, clone), journal)
        except GitError as error:
            return {**clone.public(), "galaz": None, "upstream": None, "przed_upstream": None, "za_upstream": None, "zmiany": None, "czysto": None, "glowa": None,
                    "baza": None, "oczekuje": 0, "oczekuje_rodzaje": [], "operacja": None, "blad": error.message}
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, clones))
    return {"repozytoria": rows, "razem": len(rows), "oczekuje": sum(r["oczekuje"] for r in rows), "ze_zmianami": sum(1 for r in rows if r["czysto"] is False)}
