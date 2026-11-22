# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Odczyty strony „Git” na lokalnych klonach: stan, różnice plików, historia, gałęzie, porównanie gałęzi. Nic nie zmienia repozytorium.

Wszystkie odczyty idą przez `git_runner.Runner` (jako właściciel klonu, bez haków i bez blokad opcjonalnych). Wynik to słowniki JSON z polskimi
nazwami pól: `rewizja` (pełny skrót), `rodzice`, `autor`, `email`, `czas` (ISO), `temat`, `sciezka`, `zmiana`. Różnice plików mają ten sam kształt co w
`git_repozytorium.roznica_tresci` (wiersze `{t, s, n, x}`, bloki zmian), więc widok może pokazać je obok siebie i jako jeden strumień.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import git_repository as git_repozytorium
from .explorer import BladPliku
from .git_clones import Clone
from .git_runner import GitError, Runner
from .git_settings import GitSettings

RS = "\x1e"
US = "\x1f"
LOG_FORMAT = f"--format={RS}%H{US}%P{US}%an{US}%ae{US}%aI{US}%s{US}%D"
REF_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/~^-]{0,99}$")
HASH_PATTERN = re.compile(r"^[0-9a-f]{7,40}$")
MAX_STATUS_ENTRIES = 5000
MAX_HISTORY = 200
DEFAULT_HISTORY = 60
MAX_DIFF_BYTES = 2 * 1024 * 1024
MAX_FILES = 500
MAX_COMPARE_COMMITS = 100
KINDS = {"A": "nowy", "M": "zmieniony", "D": "usuniety", "R": "przeniesiony", "C": "przeniesiony", "T": "zmieniony", "U": "konflikt"}
OPERATIONS = (("MERGE_HEAD", "scalanie"), ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "cofanie"), ("rebase-merge", "rebase"),
              ("rebase-apply", "rebase"), ("BISECT_LOG", "bisect"))


class Repo:
    """Klon z wykonawcą poleceń i ustawieniami."""

    def __init__(self, runner: Runner, settings: GitSettings, clone: Clone) -> None:
        self.runner = runner
        self.settings = settings
        self.clone = clone
        self.root = clone.path

    def git(self, args: list[str], **options: Any) -> Any:
        return self.runner.git(self.root, args, **options)

    def text(self, args: list[str], **options: Any) -> str:
        return self.runner.text(self.root, args, **options)

    def has_ref(self, ref: str) -> bool:
        return self.git(["rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}"], ok=(0, 1)).code == 0

    def resolve(self, ref: object) -> str:
        """Pełny skrót rewizji z nazwy gałęzi albo skrótu; `GitError`, gdy nazwa jest niepoprawna lub nieznana."""
        if not isinstance(ref, str) or not REF_PATTERN.match(ref) or ".." in ref:
            raise GitError("rewizja-niepoprawna", "Niepoprawna nazwa gałęzi albo rewizji.")
        done = self.git(["rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}"], ok=(0, 1))
        value = done.text.strip()
        if done.code != 0 or not re.fullmatch(r"[0-9a-f]{40}", value):
            raise GitError("rewizja-nieznana", f"Nie ma gałęzi ani rewizji „{ref}”.")
        return value

    def base_ref(self) -> str | None:
        """Gałąź główna, względem której liczy się kolejka: `origin/<główna>` (po ostatnim pobraniu), a bez niej lokalna `<główna>`/`master`."""
        names = [self.settings.main_branch, "master"]
        found = set(self.text(["for-each-ref", "--format=%(refname)", *(p for n in names for p in (f"refs/remotes/origin/{n}", f"refs/heads/{n}"))]).splitlines())
        for name in names:
            if f"refs/remotes/origin/{name}" in found:
                return f"origin/{name}"
            if f"refs/heads/{name}" in found:
                return name
        return None

    def current_branch(self) -> str | None:
        done = self.git(["symbolic-ref", "--quiet", "--short", "HEAD"], ok=(0, 1))
        return done.text.strip() if done.code == 0 else None

    def operation(self) -> str | None:
        git_dir = Path(self.text(["rev-parse", "--absolute-git-dir"]))
        return next((name for marker, name in OPERATIONS if (git_dir / marker).exists()), None)


# --- stan roboczy ----------------------------------------------------------------------------------------------------------------

def _kind(index: str, work: str) -> str:
    if "U" in (index, work) or (index, work) in (("A", "A"), ("D", "D")):
        return "konflikt"
    main = work if work not in (" ", ".") else index
    return KINDS.get(main, "zmieniony")


def parse_status(data: bytes) -> dict[str, Any]:
    """Wynik `git status --porcelain=v2 --branch -z`: nagłówki gałęzi i wpisy zmian."""
    fields = data.decode("utf-8", errors="replace").split("\x00")
    header: dict[str, Any] = {"galaz": None, "oid": None, "upstream": None, "przed": None, "za": None}
    entries: list[dict[str, Any]] = []
    position = 0
    while position < len(fields):
        field = fields[position]
        position += 1
        if not field:
            continue
        if field.startswith("# branch.head "):
            value = field[len("# branch.head "):]
            header["galaz"] = None if value == "(detached)" else value
        elif field.startswith("# branch.oid "):
            value = field[len("# branch.oid "):]
            header["oid"] = None if value == "(initial)" else value
        elif field.startswith("# branch.upstream "):
            header["upstream"] = field[len("# branch.upstream "):]
        elif field.startswith("# branch.ab "):
            plus, minus = field[len("# branch.ab "):].split()
            header["przed"], header["za"] = int(plus.lstrip("+")), int(minus.lstrip("-"))
        elif field.startswith("1 "):
            parts = field.split(" ", 8)
            entries.append({"sciezka": parts[8], "indeks": parts[1][0], "robocza": parts[1][1]})
        elif field.startswith("2 "):
            parts = field.split(" ", 9)
            entries.append({"sciezka": parts[9], "poprzednia": fields[position] if position < len(fields) else "", "indeks": parts[1][0], "robocza": parts[1][1]})
            position += 1
        elif field.startswith("u "):
            parts = field.split(" ", 10)
            entries.append({"sciezka": parts[10], "indeks": "U", "robocza": "U"})
        elif field.startswith("? "):
            entries.append({"sciezka": field[2:], "indeks": "?", "robocza": "?"})
    changes = []
    for entry in entries[:MAX_STATUS_ENTRIES]:
        untracked = entry["indeks"] == "?"
        item = {"sciezka": entry["sciezka"], "rodzaj": "nowy" if untracked else _kind(entry["indeks"], entry["robocza"]), "nieslezony": untracked,
                "w_indeksie": entry["indeks"] not in (".", " ", "?")}
        if entry.get("poprzednia"):
            item["poprzednia"] = entry["poprzednia"]
        changes.append(item)
    header["zmiany"] = changes
    header["obcieto"] = len(entries) > MAX_STATUS_ENTRIES
    return header


def count_changes(changes: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"zmienione": 0, "nowe": 0, "usuniete": 0, "przeniesione": 0, "konflikty": 0, "razem": len(changes)}
    names = {"zmieniony": "zmienione", "nowy": "nowe", "usuniety": "usuniete", "przeniesiony": "przeniesione", "konflikt": "konflikty"}
    for change in changes:
        counts[names[change["rodzaj"]]] += 1
    return counts


def read_status(repo: Repo, *, untracked: str = "normal") -> dict[str, Any]:
    done = repo.git(["status", "--porcelain=v2", "--branch", "-z", f"--untracked-files={untracked}"])
    return parse_status(done.out)


def head_info(repo: Repo) -> dict[str, Any] | None:
    done = repo.git(["log", "-1", LOG_FORMAT], ok=(0, 128))
    if done.code != 0:
        return None
    return _commit_record(done.text.strip(RS + "\n")) if done.text.strip() else None


def _commit_record(record: str) -> dict[str, Any]:
    fields = record.split(US)
    if len(fields) < 6:
        raise GitError("git-blad", "Git zwrócił niepoprawny opis rewizji.")
    value = {"rewizja": fields[0], "rodzice": fields[1].split(), "autor": fields[2], "email": fields[3], "czas": fields[4], "temat": fields[5]}
    if len(fields) > 6:
        value["odnosniki"] = _decorations(fields[6])
    return value


def _decorations(text: str) -> list[dict[str, str]]:
    refs = []
    for part in (p.strip() for p in text.split(",") if p.strip()):
        if part.startswith("HEAD -> "):
            refs.append({"nazwa": part[len("HEAD -> "):], "rodzaj": "biezaca"})
            refs.append({"nazwa": "HEAD", "rodzaj": "head"})
        elif part == "HEAD":
            refs.append({"nazwa": "HEAD", "rodzaj": "head"})
        elif part.startswith("tag: "):
            refs.append({"nazwa": part[5:], "rodzaj": "tag"})
        elif part.startswith("origin/"):
            refs.append({"nazwa": part, "rodzaj": "zdalna"})
        else:
            refs.append({"nazwa": part, "rodzaj": "lokalna"})
    return refs


def refs_with_counts(repo: Repo, base: str | None) -> list[dict[str, Any]]:
    """Gałęzie lokalne i `origin/*` z ostatnią rewizją oraz liczbą rewizji przed i za gałęzią `base` (atom `ahead-behind`, git ≥ 2.41; starszy git liczy osobno)."""
    atoms = f"%(refname){US}%(objectname){US}%(HEAD){US}%(upstream:short){US}%(authorname){US}%(committerdate:iso-strict){US}%(contents:subject)"
    fmt = f"--format={atoms}{US}%(ahead-behind:{base})" if base else f"--format={atoms}"
    done = repo.git(["for-each-ref", fmt, "refs/heads", "refs/remotes/origin"], ok=(0, 128))
    with_counts = bool(base) and done.code == 0
    if done.code != 0:
        done = repo.git(["for-each-ref", f"--format={atoms}", "refs/heads", "refs/remotes/origin"])
    refs = []
    for line in done.text.splitlines():
        fields = line.split(US)
        if len(fields) < 7 or fields[0] == "refs/remotes/origin/HEAD":
            continue
        local = fields[0].startswith("refs/heads/")
        name = fields[0].removeprefix("refs/heads/") if local else fields[0].removeprefix("refs/remotes/")
        item = {"galaz": name, "lokalna": local, "rewizja": fields[1], "biezaca": fields[2] == "*", "upstream": fields[3] or None, "autor": fields[4], "czas": fields[5], "temat": fields[6],
                "przed": None, "za": None}
        if with_counts and len(fields) > 7 and fields[7].strip():
            ahead, behind = fields[7].split()
            item["przed"], item["za"] = int(ahead), int(behind)
        elif base:
            counts = repo.git(["rev-list", "--left-right", "--count", f"{fields[1]}...{base}"], ok=(0, 128)).text.split()
            if len(counts) == 2:
                item["przed"], item["za"] = int(counts[0]), int(counts[1])
        refs.append(item)
    return refs


# --- szczegóły klonu -------------------------------------------------------------------------------------------------------------

def status_view(repo: Repo) -> dict[str, Any]:
    status = read_status(repo, untracked="all")
    numstat: dict[str, tuple[int | None, int | None]] = {}
    if status["oid"]:
        done = repo.git(["diff", "--numstat", "-z", "--no-ext-diff", "--no-textconv", "-M", "HEAD"], ok=(0, 1, 128))
        parts = done.text.split("\x00")
        index = 0
        while index < len(parts) and parts[index]:
            added, removed, path = (parts[index].split("\t", 2) + ["", "", ""])[:3]
            index += 1
            if not path:
                path = parts[index + 1] if index + 1 < len(parts) else ""
                index += 2
            numstat[path] = (int(added) if added.isdigit() else None, int(removed) if removed.isdigit() else None)
    for change in status["zmiany"]:
        added, removed = numstat.get(change["sciezka"], (None, None))
        change["dodane"], change["usuniete"] = added, removed
    return {"galaz": status["galaz"], "upstream": status["upstream"], "przed_upstream": status["przed"], "za_upstream": status["za"], "zmiany": status["zmiany"],
            "liczby": count_changes(status["zmiany"]), "obcieto": status["obcieto"], "glowa": head_info(repo) if status["oid"] else None, "operacja": repo.operation(),
            "baza": repo.base_ref()}


def path_param(value: object) -> str:
    try:
        return git_repozytorium.sciezka_repozytorium(value)
    except BladPliku as error:
        raise GitError("sciezka-niepoprawna", error.komunikat) from error


def _diff_kind(header: str, text: str, added: int, removed: int) -> str:
    if "\nBinary files" in text or text.startswith("Binary files") or "GIT binary patch" in text:
        return "binarny"
    if "new file mode" in header:
        return "dodany"
    if "deleted file mode" in header:
        return "usuniety"
    if "rename from" in header:
        return "przeniesiony"
    return "zmieniony" if added or removed else "bez-zmian"


def diff_view(repo: Repo, params: dict[str, Any]) -> dict[str, Any]:
    """Różnica jednego pliku: robocza (względem HEAD, także plik nowy), w rewizji albo między gałęziami (`baza...glowa`)."""
    path = path_param(params.get("sciezka"))
    source = params.get("zrodlo", "robocze")
    context = params.get("kontekst")
    if context is not None and (isinstance(context, bool) or not isinstance(context, int) or not 0 <= context <= 50):
        raise GitError("dane-niepoprawne", "Kontekst różnicy to liczba od 0 do 50.")
    common = ["--no-color", "--no-ext-diff", "--no-textconv", "-M", "--unified=100000"]
    ok: tuple[int, ...] = (0,)
    if source == "robocze":
        status = read_status(repo, untracked="all")
        entry = next((c for c in status["zmiany"] if c["sciezka"] == path), None)
        if entry is None:
            return {"sciezka": path, "rodzaj": "bez-zmian", "dodane": 0, "usuniete": 0, "wiersze": [], "bloki": []}
        if entry["nieslezony"]:
            args, ok = ["diff", "--no-index", *common, "--", "/dev/null", path], (0, 1)
        elif status["oid"] is None:
            args = ["diff", "--cached", *common, "--", path]
        else:
            args = ["diff", *common, "HEAD", "--", path]
            if entry.get("poprzednia"):
                args = ["diff", *common, "HEAD", "--", entry["poprzednia"], path]
    elif source == "commit":
        revision = repo.resolve(params.get("rewizja"))
        args = ["show", "--format=", "--root", *common, revision, "--", path]
    elif source == "zakres":
        args = ["diff", *common, f"{repo.resolve(params.get('baza'))}...{repo.resolve(params.get('glowa'))}", "--", path]
    else:
        raise GitError("dane-niepoprawne", "Nieznane źródło różnicy.")
    done = repo.git(args, ok=ok, timeout=60)
    if len(done.out) > MAX_DIFF_BYTES:
        raise GitError("za-duzy", "Różnica pliku jest za duża do pokazania na stronie (limit 2 MiB).")
    text = done.text
    header = text.split("@@", 1)[0]
    lines = git_repozytorium._wiersze_z_fragmentu(text)
    added = sum(1 for line in lines if line["t"] == "+")
    removed = sum(1 for line in lines if line["t"] == "-")
    kind = _diff_kind(header, text, added, removed)
    if kind == "binarny":
        return {"sciezka": path, "rodzaj": "binarny", "dodane": 0, "usuniete": 0, "wiersze": [], "bloki": []}
    if context is not None:
        lines, blocks = git_repozytorium._przytnij(lines, context)
    else:
        blocks = git_repozytorium._poczatki_blokow(lines)
    rename = re.search(r"^rename from (.+)$", header, re.M)
    result = {"sciezka": path, "rodzaj": kind, "dodane": added, "usuniete": removed, "wiersze": lines, "bloki": blocks}
    if rename:
        result["poprzednia"] = rename.group(1)
    return result


def history_view(repo: Repo, params: dict[str, Any]) -> dict[str, Any]:
    limit, skip = params.get("limit", DEFAULT_HISTORY), params.get("pomin", 0)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_HISTORY or isinstance(skip, bool) or not isinstance(skip, int) or skip < 0:
        raise GitError("dane-niepoprawne", "Niepoprawny zakres historii.")
    scope = params.get("zakres", "wszystkie")
    args = ["log", LOG_FORMAT, "--topo-order", "--decorate=short", f"--max-count={limit + 1}", f"--skip={skip}"]
    if scope == "wszystkie":
        args.append("--all")
    else:
        args.append(repo.resolve(scope))
    if params.get("sciezka") is not None:
        args += ["--", path_param(params["sciezka"])]
    done = repo.git(args, ok=(0, 128), timeout=60)
    records = [_commit_record(block) for block in done.text.split(RS) if block.strip()]
    return {"zakres": scope, "wpisy": records[:limit], "wiecej": len(records) > limit}


def commit_view(repo: Repo, params: dict[str, Any]) -> dict[str, Any]:
    revision = repo.resolve(params.get("rewizja"))
    done = repo.git(["log", "-1", LOG_FORMAT, "--decorate=short", revision, "--"])
    record = _commit_record(done.text.strip(RS + "\n"))
    record["komunikat"] = repo.text(["log", "-1", "--format=%B", revision, "--"])
    record["pliki"] = files_between(repo, f"{revision}^" if record["rodzice"] else None, revision, merge_base=False)
    return record


def files_between(repo: Repo, base: str | None, head: str, *, merge_base: bool) -> list[dict[str, Any]]:
    """Pliki zmienione między rewizjami z rodzajem zmiany i liczbą wierszy; `merge_base` liczy od wspólnego przodka (`base...head`)."""
    spec = [f"{base}...{head}"] if (base and merge_base) else ([base, head] if base else ["--root", head])
    flags = ["-M", "-z", "--no-ext-diff", "--no-textconv"]
    if base:
        statuses = repo.git(["diff", *flags, "--name-status", *spec], timeout=60).text.split("\x00")
        numbers = repo.git(["diff", *flags, "--numstat", *spec], timeout=60).text.split("\x00")
    else:
        statuses = repo.git(["diff-tree", "-r", "--root", "--no-commit-id", *flags, "--name-status", head], timeout=60).text.split("\x00")
        numbers = repo.git(["diff-tree", "-r", "--root", "--no-commit-id", *flags, "--numstat", head], timeout=60).text.split("\x00")
    files: dict[str, dict[str, Any]] = {}
    index = 0
    while index < len(statuses) and statuses[index]:
        code = statuses[index]
        index += 1
        paths = statuses[index:index + (2 if code[0] in "RC" else 1)]
        index += len(paths)
        if not paths:
            break
        entry: dict[str, Any] = {"sciezka": paths[-1], "zmiana": {"A": "dodany", "D": "usuniety", "R": "przeniesiony", "C": "skopiowany"}.get(code[0], "zmieniony"), "dodane": None, "usuniete": None}
        if len(paths) == 2:
            entry["poprzednia"] = paths[0]
        files[entry["sciezka"]] = entry
    index = 0
    while index < len(numbers) and numbers[index]:
        added, removed, path = (numbers[index].split("\t", 2) + ["", "", ""])[:3]
        index += 1
        if not path:
            path = numbers[index + 1] if index + 1 < len(numbers) else ""
            index += 2
        if path in files and added.isdigit() and removed.isdigit():
            files[path]["dodane"], files[path]["usuniete"] = int(added), int(removed)
    return list(files.values())[:MAX_FILES]


def branches_view(repo: Repo) -> dict[str, Any]:
    base = repo.base_ref()
    refs = refs_with_counts(repo, base)
    main = repo.settings.main_branch
    for ref in refs:
        ref["scalona"] = ref["przed"] == 0 if ref["przed"] is not None else None
        ref["glowna"] = ref["galaz"] in (main, "master", f"origin/{main}", "origin/master")
    refs.sort(key=lambda r: (not r["lokalna"], r["galaz"]))
    return {"baza": base, "galezie": refs, "biezaca": repo.current_branch()}


def compare_view(repo: Repo, params: dict[str, Any]) -> dict[str, Any]:
    base_ref, head_ref = params.get("baza"), params.get("glowa")
    base, head = repo.resolve(base_ref), repo.resolve(head_ref)
    counts = repo.text(["rev-list", "--left-right", "--count", f"{head}...{base}"]).split()
    ahead, behind = int(counts[0]), int(counts[1])
    log = repo.git(["log", LOG_FORMAT, "--topo-order", f"--max-count={MAX_COMPARE_COMMITS}", f"{base}..{head}", "--"], timeout=60)
    commits = [_commit_record(block) for block in log.text.split(RS) if block.strip()]
    files = files_between(repo, base, head, merge_base=True)
    ancestor = repo.git(["merge-base", "--is-ancestor", base, head], ok=(0, 1)).code == 0
    return {"baza": {"galaz": base_ref, "rewizja": base}, "glowa": {"galaz": head_ref, "rewizja": head}, "przed": ahead, "za": behind, "ff_mozliwe": ancestor,
            "commity": commits, "pliki": files, "dodane": sum(f["dodane"] or 0 for f in files), "usuniete": sum(f["usuniete"] or 0 for f in files),
            "commity_obcieto": ahead > MAX_COMPARE_COMMITS}
