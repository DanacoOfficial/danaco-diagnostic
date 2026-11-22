# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Akcje strony „Git” w oknie potwierdzenia (`akcje/przygotuj` → `akcje/wykonaj`): zatwierdzanie commitów agentów przez Danaco Official.

Zatwierdzenie to trzy osobne czynności, każda przygotowana (opis skutków bez zmian w repozytorium) i wykonana dopiero po potwierdzeniu:
- `git-commit` — commit zaznaczonych plików z wiadomością (kończy się wierszem `Co-Authored-By: Danaco Code CLI <support@danaco-group.pl>`),
- `git-merge` — scalenie fast-forward gałęzi do gałęzi głównej klonu (lokalnie, bez sieci),
- `git-push` — wypchnięcie gałęzi do `origin` bez wymuszania; push do gałęzi chronionej (`main`) wymaga hasła i panelu tego serwera.
Pomocnicze: `git-fetch` (pobranie odnośników zdalnych), `git-revert` (commit odwracający), `git-reset` (cofnięcie własnej czynności z historii: lokalna gałąź
wraca do zapisanego skrótu, o ile nie została wypchnięta i nie ruszono jej od czynności), `git-reject` i `git-unreject` (oznaczenie z komentarzem dla agenta).
Po każdej czynności moduł sprawdza skutek (`rev-parse`, `ls-remote`) i zapisuje wpis w historii czynności (`git_journal`); dziennik akcji panelu
zapisuje przygotowanie i wykonanie. Polecenia git idą jako właściciel klonu (`git_runner`); klucz SSH nie opuszcza backendu.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

from .git_reads import Repo, files_between, path_param, read_status
from .git_runner import GitError
from .git_services import Services, services
from .context import Kontekst
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

COMMIT = "git-commit"
MERGE = "git-merge"
PUSH = "git-push"
REVERT = "git-revert"
RESET = "git-reset"
REJECT = "git-reject"
UNREJECT = "git-unreject"
FETCH = "git-fetch"
AKCJE = (COMMIT, MERGE, PUSH, REVERT, RESET, REJECT, UNREJECT, FETCH)
TRAILER = "Co-Authored-By: Danaco Code CLI <support@danaco-group.pl>"
MAX_FILES = 200
MAX_MESSAGE = 4000
MAX_COMMENT = 2000
SHOWN_FILES = 12
SHOWN_COMMITS = 8
OWNER = "danaco-official"
REPO_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,99}$")
BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")
REVISION = re.compile(r"^[0-9a-f]{7,40}$")
ENTRY_ID = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{6}$")
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _bad(message: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", message)


def _refuse(message: str, code: str = "cel-niedozwolony") -> BladAkcji:
    return BladAkcji(code, message)


def with_trailer(message: Any) -> str:
    """Wiadomość commitu zakończona dokładnie jednym wierszem `Co-Authored-By: Danaco Code CLI …` (po pustym wierszu), zawsze z końcem wiersza."""
    if not isinstance(message, str):
        raise _bad("Wiadomość commitu musi być tekstem.")
    text = message.replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = text.split("\n")
    if lines and lines[-1].strip() == TRAILER:
        lines = lines[:-1]
    body = "\n".join(lines).rstrip()
    if not body or "\x00" in body:
        raise _bad("Podaj wiadomość commitu (opis zmiany).")
    final = body + "\n\n" + TRAILER + "\n"
    if len(final) > MAX_MESSAGE:
        raise _bad(f"Wiadomość commitu jest za długa (limit {MAX_MESSAGE} znaków).")
    return final


def _only(cel: Any, allowed: set[str], required: set[str]) -> dict[str, Any]:
    if not isinstance(cel, dict) or not required <= set(cel) <= allowed:
        raise _bad("Niepoprawny cel akcji Git (dozwolone pola: " + ", ".join(sorted(allowed)) + ").")
    return cel


def _repo_id(value: Any) -> str:
    if not isinstance(value, str) or not REPO_ID.match(value):
        raise _bad("Repozytorium wskazuje identyfikator z listy klonów.")
    return value


def _branch(value: Any, name: str = "galaz") -> str:
    if not isinstance(value, str) or not BRANCH.match(value) or ".." in value or value.endswith(("/", ".lock")):
        raise _bad(f"Pole {name} musi być nazwą gałęzi.")
    return value


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == FETCH:
        return {"repo": _repo_id(_only(cel, {"repo"}, {"repo"})["repo"])}
    if akcja == COMMIT:
        cel = _only(cel, {"repo", "pliki", "wiadomosc"}, {"repo", "pliki", "wiadomosc"})
        files = cel["pliki"]
        if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
            raise _bad(f"Wskaż od 1 do {MAX_FILES} plików do zatwierdzenia.")
        try:
            paths = sorted({path_param(f) for f in files})
        except GitError as error:
            raise _bad(error.message) from error
        return {"repo": _repo_id(cel["repo"]), "pliki": paths, "wiadomosc": with_trailer(cel["wiadomosc"])}
    if akcja in (MERGE, PUSH):
        cel = _only(cel, {"repo", "galaz"}, {"repo", "galaz"})
        return {"repo": _repo_id(cel["repo"]), "galaz": _branch(cel["galaz"])}
    if akcja == REVERT:
        cel = _only(cel, {"repo", "rewizja"}, {"repo", "rewizja"})
        if not isinstance(cel["rewizja"], str) or not REVISION.match(cel["rewizja"]):
            raise _bad("Rewizja to skrót commita (7–40 znaków szesnastkowych).")
        return {"repo": _repo_id(cel["repo"]), "rewizja": cel["rewizja"]}
    if akcja == RESET:
        cel = _only(cel, {"repo", "czynnosc"}, {"repo", "czynnosc"})
        if not isinstance(cel["czynnosc"], str) or not ENTRY_ID.match(cel["czynnosc"]):
            raise _bad("Czynność wskazuje identyfikator z historii czynności.")
        return {"repo": _repo_id(cel["repo"]), "czynnosc": cel["czynnosc"]}
    if akcja == UNREJECT:
        cel = _only(cel, {"repo", "galaz"}, {"repo", "galaz"})
        return {"repo": _repo_id(cel["repo"]), "galaz": _branch(cel["galaz"])}
    cel = _only(cel, {"repo", "galaz", "rewizja", "komentarz"}, {"repo", "galaz", "rewizja", "komentarz"})
    comment = cel["komentarz"]
    if not isinstance(comment, str) or not comment.strip() or len(comment) > MAX_COMMENT or "\x00" in comment:
        raise _bad(f"Komentarz dla agenta musi mieć od 1 do {MAX_COMMENT} znaków.")
    if not isinstance(cel["rewizja"], str) or not REVISION.match(cel["rewizja"]):
        raise _bad("Rewizja to skrót końca gałęzi (7–40 znaków szesnastkowych).")
    return {"repo": _repo_id(cel["repo"]), "galaz": _branch(cel["galaz"]), "rewizja": cel["rewizja"], "komentarz": comment.strip()}


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    """Push do gałęzi chronionej (`main`) wymaga ponownego hasła Danaco Official także w zalogowanej sesji."""
    return akcja == PUSH and cel.get("galaz") in ustawienia.git_repositories.protected_branches


# --- wspólne --------------------------------------------------------------------------------------------------------------------

def _services(ustawienia: Ustawienia) -> Services:
    return services(ustawienia)


def _repo(s: Services, cel: dict[str, Any]) -> Repo:
    try:
        return s.repo(cel["repo"])
    except GitError as error:
        raise _refuse(error.message, error.code) from error


def _error(error: GitError) -> BladAkcji:
    return BladAkcji(error.code if error.code != "git-blad" else "blad-wykonania", error.message)


def _who(k: Kontekst) -> str:
    source = getattr(k, "zrodlo_zadania", None)
    return f"{OWNER}@{source}"[:64] if isinstance(source, str) and source else OWNER


def _short(revision: str | None) -> str:
    return revision[:8] if revision else "—"


def _lock(repo: Repo) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(str(repo.root), threading.Lock())


def _ready(repo: Repo, *, need_branch: bool = False) -> str | None:
    operation = repo.operation()
    if operation is not None:
        raise _refuse(f"W klonie trwa operacja git ({operation}). Dokończ ją albo przerwij, zanim zatwierdzisz zmiany.")
    branch = repo.current_branch()
    if need_branch and branch is None:
        raise _refuse("Klon nie jest na żadnej gałęzi (głowa odłączona), więc zmiana nie zostanie zapisana.")
    return branch


def _clean_tracked(repo: Repo) -> bool:
    return not repo.text(["status", "--porcelain", "--untracked-files=no"])


def _masked_url(repo: Repo) -> str:
    done = repo.git(["config", "--get", "remote.origin.url"], ok=(0, 1))
    url = done.text.strip()
    return re.sub(r"(://)[^/@]+@", r"\1", url) if url else ""


def _origin_url(repo: Repo) -> str:
    url = repo.text(["config", "--get", "remote.origin.url"], ok=(0, 1))
    if not url:
        raise _refuse("Klon nie ma zdalnego repozytorium origin, więc nie ma dokąd wypchnąć ani skąd pobrać zmian.")
    return url


def _local_tip(repo: Repo, branch: str) -> str | None:
    done = repo.git(["rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], ok=(0, 1))
    return done.text.strip() or None if done.code == 0 else None


def _remote_tip(repo: Repo, branch: str) -> str | None:
    done = repo.git(["rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}"], ok=(0, 1))
    return done.text.strip() or None if done.code == 0 else None


def _subjects(repo: Repo, spec: str, limit: int = SHOWN_COMMITS) -> list[str]:
    lines = repo.text(["log", "--format=%h %s", f"--max-count={limit}", spec, "--"]).splitlines()
    return lines


def _count(repo: Repo, spec: str) -> int:
    return int(repo.text(["rev-list", "--count", spec, "--"]) or 0)


def _file_facts(paths: list[str], statuses: dict[str, str]) -> list[tuple[str, str]]:
    shown = paths[:SHOWN_FILES]
    facts = [(f"Plik {i}", f"{statuses.get(p, '')} {p}".strip()) for i, p in enumerate(shown, 1)]
    if len(paths) > len(shown):
        facts.append(("Pozostałe pliki", f"i {len(paths) - len(shown)} innych"))
    return facts


def _message_facts(message: str) -> list[tuple[str, str]]:
    lines = [line for line in message.rstrip("\n").split("\n")]
    subject = lines[0]
    body = [line for line in lines[1:-1] if line.strip()]
    facts = [("Temat", subject)]
    if body:
        facts.append(("Opis", " / ".join(body)[:600]))
    facts.append(("Stopka", lines[-1]))
    return facts


def _journal(s: Services, k: Kontekst, repo: Repo, action: str, branch: str | None, before: str | None, after: str | None, **extra: Any) -> dict[str, Any]:
    return s.journal.append({"serwer": s.server, "repo": repo.clone.id, "akcja": action, "galaz": branch, "przed": before, "po": after, "kto": _who(k), **extra})


KINDS = {"zmieniony": "M", "nowy": "A", "usuniety": "D", "przeniesiony": "R", "konflikt": "U"}


# --- przygotowanie --------------------------------------------------------------------------------------------------------------

def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    s = _services(ustawienia)
    repo = _repo(s, cel)
    target = [("Serwer", s.server), ("Repozytorium", repo.clone.name), ("Ścieżka", str(repo.root))]
    try:
        if akcja == FETCH:
            return _describe_fetch(repo, target)
        if akcja == COMMIT:
            return _describe_commit(repo, cel, target)
        if akcja == MERGE:
            return _describe_merge(repo, cel, target)
        if akcja == PUSH:
            return _describe_push(repo, ustawienia, cel, target)
        if akcja == REVERT:
            return _describe_revert(repo, cel, target)
        if akcja == RESET:
            return _describe_reset(s, repo, cel, target)
        if akcja == REJECT:
            return _describe_reject(repo, cel, target)
        return _describe_unreject(s, repo, cel, target)
    except GitError as error:
        raise _error(error) from error


def _describe_fetch(repo: Repo, target: list[tuple[str, str]]) -> OpisAkcji:
    return OpisAkcji(
        "Pobrać zmiany z GitHuba do klonu?", ["Git pobierze nowe commity i gałęzie z origin oraz usunie odnośniki do gałęzi skasowanych na GitHubie. Lokalne gałęzie i drzewo robocze zostają bez zmian."],
        "niskie", "pobranie tylko dopisuje odnośniki zdalne (origin/*) w klonie.", "tak", "Pobranych odnośników nie trzeba cofać; kolejka przeliczy się względem aktualnego origin/main.",
        [*target, ("Zdalne repozytorium", _masked_url(repo)), ("Połączenie", "klucz SSH tego repozytorium z sekretów serwera (nie jest pokazywany)")])


def _commit_selection(repo: Repo, cel: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    status = read_status(repo, untracked="all")
    changes = {c["sciezka"]: c for c in status["zmiany"]}
    selected = []
    for path in cel["pliki"]:
        change = changes.get(path)
        if change is None:
            raise _refuse(f"Plik {path} nie ma już niezatwierdzonych zmian. Odśwież widok.", "cel-zmienil-sie")
        if change["rodzaj"] == "konflikt":
            raise _refuse(f"Plik {path} ma nierozwiązany konflikt, więc nie można go zatwierdzić.")
        selected.append(change)
    return selected, {c["sciezka"]: KINDS[c["rodzaj"]] for c in selected}


def _describe_commit(repo: Repo, cel: dict[str, Any], target: list[tuple[str, str]]) -> OpisAkcji:
    branch = _ready(repo, need_branch=True)
    selected, kinds = _commit_selection(repo, cel)
    protected = branch in repo.settings.protected_branches
    warnings = [f"Do commitu trafi {len(selected)} z zaznaczonych plików; pozostałe zmiany w klonie zostają niezatwierdzone."]
    if protected:
        warnings.append(f"Commit powstanie bezpośrednio na gałęzi chronionej {branch}. Zwykle agenci pracują na własnych gałęziach.")
    return OpisAkcji(
        "Zatwierdzić zaznaczone pliki commitem?", warnings, "srednie" if protected else "niskie",
        "commit zapisuje zmiany w historii lokalnej gałęzi (bez wysyłania na GitHub)." if not protected else "zmienia gałąź chronioną, z której powstają wydania.",
        "tak", "Przycisk „Cofnij” w historii czynności przywraca gałąź do poprzedniej rewizji, dopóki commit nie został wypchnięty.",
        [*target, ("Gałąź", branch or "—"), *_file_facts([c["sciezka"] for c in selected], kinds), *_message_facts(cel["wiadomosc"]),
         ("Autor", f"{repo.settings.author_name} <{repo.settings.author_email}>")])


def _describe_merge(repo: Repo, cel: dict[str, Any], target: list[tuple[str, str]]) -> OpisAkcji:
    main, tip, old_main = _merge_plan(repo, cel["galaz"])
    count = _count(repo, f"{old_main}..{tip}")
    files = files_between(repo, old_main, tip, merge_base=False)
    current = repo.current_branch()
    warnings = [f"Gałąź {main} przesunie się do końca gałęzi {cel['galaz']} (fast-forward, bez commitu scalającego). Nic nie jest wysyłane na GitHub."]
    if current == main:
        warnings.append(f"Klon jest na gałęzi {main}, więc zmieni się też drzewo robocze (pliki zostaną zaktualizowane).")
    facts = [*target, ("Źródło", cel["galaz"]), ("Cel", f"{main}: {_short(old_main)} → {_short(tip)}"), ("Commity", str(count)), ("Pliki", f"{len(files)} (+{sum(f['dodane'] or 0 for f in files)} −{sum(f['usuniete'] or 0 for f in files)})")]
    facts += [(f"Commit {i}", line) for i, line in enumerate(_subjects(repo, f"{old_main}..{tip}"), 1)]
    return OpisAkcji(
        f"Scalić {cel['galaz']} do {main} (fast-forward)?", warnings, "srednie", f"zmienia lokalną gałąź {main}, z której powstają wydania po wypchnięciu.", "tak",
        "Przycisk „Cofnij” w historii czynności przywraca lokalną gałąź główną do poprzedniej rewizji, dopóki nie została wypchnięta.", facts)


def _merge_plan(repo: Repo, branch: str) -> tuple[str, str, str]:
    """Nazwa gałęzi głównej, koniec scalanej gałęzi i bieżący koniec gałęzi głównej; odmowa, gdy scalenie nie byłoby fast-forward."""
    _ready(repo)
    main = repo.settings.main_branch
    old_main = _local_tip(repo, main)
    if old_main is None:
        raise _refuse(f"W klonie nie ma lokalnej gałęzi {main}, do której można scalić zmiany.")
    if branch in repo.settings.protected_branches:
        raise _refuse(f"Gałąź {branch} jest gałęzią główną — nie ma czego scalać.")
    tip = repo.resolve(f"refs/heads/{branch}" if _local_tip(repo, branch) else branch)
    if repo.git(["merge-base", "--is-ancestor", old_main, tip], ok=(0, 1)).code != 0:
        raise _refuse(f"Gałąź {branch} nie zawiera najnowszego stanu {main}, więc scalenie nie byłoby fast-forward. Agent musi najpierw zaktualizować gałąź (rebase).")
    remote_main = _remote_tip(repo, main)
    if remote_main is not None and repo.git(["merge-base", "--is-ancestor", remote_main, tip], ok=(0, 1)).code != 0:
        raise _refuse(f"Gałąź {branch} nie zawiera najnowszego origin/{main}. Pobierz zmiany z GitHuba i poproś agenta o aktualizację gałęzi.")
    if old_main == tip:
        raise _refuse(f"Gałąź {main} już wskazuje koniec gałęzi {branch} — nie ma czego scalać.", "cel-zmienil-sie")
    if repo.current_branch() == main and not _clean_tracked(repo):
        raise _refuse(f"Klon jest na gałęzi {main} i ma niezatwierdzone zmiany śledzonych plików. Zatwierdź je albo odrzuć, zanim scalisz.")
    return main, tip, old_main


def _push_plan(repo: Repo, ustawienia: Ustawienia, branch: str) -> tuple[str, str | None, list[str]]:
    _ready(repo)
    tip = _local_tip(repo, branch)
    if tip is None:
        raise _refuse(f"W klonie nie ma lokalnej gałęzi {branch}.")
    _origin_url(repo)
    remote = _remote_tip(repo, branch)
    if remote == tip:
        raise _refuse(f"Gałąź {branch} jest już na GitHubie w tym samym stanie — nie ma czego wypychać.", "cel-zmienil-sie")
    if remote is not None and repo.git(["merge-base", "--is-ancestor", remote, tip], ok=(0, 1)).code != 0:
        raise _refuse(f"Gałąź {branch} rozjechała się z origin/{branch} (na GitHubie są commity, których tu nie ma). Wypchnięcie bez wymuszenia nie przejdzie; pobierz zmiany i zaktualizuj gałąź.")
    spec = f"{remote}..{tip}" if remote else (f"origin/{repo.settings.main_branch}..{tip}" if _remote_tip(repo, repo.settings.main_branch) else tip)
    protected = branch in repo.settings.protected_branches
    if protected and not ustawienia.serwer_wydaje_polecenia:
        raise _refuse(f"Push do gałęzi chronionej {branch} wykonuje się w panelu serwera {ustawienia.serwer_akcji}, który sprawdza hasło Danaco Official.")
    return tip, remote, _subjects(repo, spec, SHOWN_COMMITS)


def _describe_push(repo: Repo, ustawienia: Ustawienia, cel: dict[str, Any], target: list[tuple[str, str]]) -> OpisAkcji:
    branch = cel["galaz"]
    tip, remote, subjects = _push_plan(repo, ustawienia, branch)
    protected = branch in repo.settings.protected_branches
    count = _count(repo, f"{remote}..{tip}") if remote else len(subjects)
    warnings = ["Push dodaje commity do zdalnego repozytorium bez nadpisywania historii (bez --force)."]
    if protected:
        warnings.append(f"To gałąź chroniona {branch}: z niej powstają wydania. Potwierdzenie wymaga hasła Danaco Official.")
    facts = [*target, ("Gałąź", f"{branch}: {_short(remote)} → {_short(tip)}"), ("Zdalne repozytorium", _masked_url(repo)),
             ("Commity do wysłania", str(count) + ("+" if not remote and len(subjects) >= SHOWN_COMMITS else "")),
             ("Połączenie", "klucz SSH tego repozytorium z sekretów serwera (nie jest pokazywany)")]
    facts += [(f"Commit {i}", line) for i, line in enumerate(subjects, 1)]
    return OpisAkcji(
        f"Wypchnąć {branch} do GitHuba?", warnings, "wysokie" if protected else "niskie",
        "wypchnięte commity są od razu widoczne na GitHubie i poza panelem." if protected else "push tylko dodaje gałąź albo commity do zdalnego repozytorium.", "nie",
        "Nie przez panel: wysłanych commitów nie usuwa się z GitHuba. Błąd poprawia się nowym commitem odwracającym („Cofnij commit”).", facts, None, protected)


def _describe_revert(repo: Repo, cel: dict[str, Any], target: list[tuple[str, str]]) -> OpisAkcji:
    commit = _revert_plan(repo, cel["rewizja"])
    files = files_between(repo, f"{commit['full']}^", commit["full"], merge_base=False)
    branch = repo.current_branch()
    facts = [*target, ("Gałąź", branch or "—"), ("Cofany commit", f"{_short(commit['full'])} {commit['subject']}"), ("Pliki", str(len(files)))]
    facts += _file_facts([f["sciezka"] for f in files], {f["sciezka"]: {"dodany": "A", "usuniety": "D", "przeniesiony": "R"}.get(f["zmiana"], "M") for f in files})
    return OpisAkcji(
        "Cofnąć commit nowym commitem?", [f"Na gałęzi {branch} powstanie nowy commit odwracający zmiany commita {_short(commit['full'])}. Historia nie jest przepisywana."], "niskie",
        "cofnięcie dodaje commit, nie zmienia istniejących.", "tak", "Przycisk „Cofnij” przy tym wpisie w historii czynności przywróci gałąź sprzed cofnięcia (dopóki nie zostanie wypchnięta).", facts)


def _revert_plan(repo: Repo, revision: str) -> dict[str, Any]:
    branch = _ready(repo, need_branch=True)
    full = repo.resolve(revision)
    parents = repo.text(["rev-list", "--parents", "-n", "1", full]).split()
    if len(parents) > 2:
        raise _refuse("Wskazany commit jest scaleniem, więc nie da się go cofnąć jednym krokiem.")
    if len(parents) < 2:
        raise _refuse("To pierwszy commit repozytorium — nie ma do czego go cofnąć.")
    if repo.git(["merge-base", "--is-ancestor", full, "HEAD"], ok=(0, 1)).code != 0:
        raise _refuse(f"Commit nie należy do historii bieżącej gałęzi {branch}.")
    if not _clean_tracked(repo):
        raise _refuse("W klonie są niezatwierdzone zmiany śledzonych plików. Zatwierdź je albo odrzuć, zanim cofniesz commit.")
    return {"full": full, "subject": repo.text(["log", "-1", "--format=%s", full, "--"])}


def _reset_plan(s: Services, repo: Repo, cel: dict[str, Any]) -> dict[str, Any]:
    entry = s.journal.get(cel["czynnosc"])
    if entry is None or entry.get("repo") != repo.clone.id or entry.get("serwer") != s.server:
        raise _refuse("Nie ma takiej czynności w historii tego klonu. Odśwież historię.", "cel-zmienil-sie")
    if entry.get("akcja") not in ("commit", "merge", "revert"):
        raise _refuse("Cofnąć w ten sposób można tylko commit, scalenie albo commit odwracający.")
    if entry.get("cofniete_przez"):
        raise _refuse("Ta czynność została już cofnięta.", "cel-zmienil-sie")
    branch, before, after = entry.get("galaz"), entry.get("przed"), entry.get("po")
    if not branch or not before or not after:
        raise _refuse("Wpis nie ma zapisanych rewizji potrzebnych do cofnięcia (np. pierwszy commit repozytorium).")
    tip = _local_tip(repo, branch)
    if tip != after:
        raise _refuse(f"Gałąź {branch} zmieniła się od tej czynności (jest na {_short(tip)}, a czynność zostawiła ją na {_short(after)}). Cofnij późniejsze czynności najpierw.", "cel-zmienil-sie")
    remote = _remote_tip(repo, branch)
    if remote is not None and repo.git(["merge-base", "--is-ancestor", after, remote], ok=(0, 1)).code == 0:
        raise _refuse("Ta rewizja jest już wypchnięta na GitHub — nie cofa się jej resetem. Użyj „Cofnij commit” (commit odwracający).")
    # Cofnięcie commitu i commitu odwracającego zostawia pliki bez zmian (zmiany wracają do indeksu jako niezatwierdzone); cofnięcie scalenia na bieżącej gałęzi
    # przywraca też pliki, więc wymaga czystych śledzonych plików.
    if entry["akcja"] == "merge" and repo.current_branch() == branch and not _clean_tracked(repo):
        raise _refuse(f"Klon jest na gałęzi {branch} i ma niezatwierdzone zmiany śledzonych plików. Zatwierdź je albo odrzuć, zanim cofniesz scalenie.")
    return {"entry": entry, "branch": branch, "before": before, "after": after}


def _describe_reset(s: Services, repo: Repo, cel: dict[str, Any], target: list[tuple[str, str]]) -> OpisAkcji:
    plan = _reset_plan(s, repo, cel)
    lost = _subjects(repo, f"{plan['before']}..{plan['after']}")
    facts = [*target, ("Gałąź", f"{plan['branch']}: {_short(plan['after'])} → {_short(plan['before'])}"), ("Cofana czynność", f"{plan['entry']['akcja']} z {plan['entry']['czas']}")]
    facts += [(f"Commit {i}", line) for i, line in enumerate(lost, 1)]
    return OpisAkcji(
        f"Cofnąć czynność i przywrócić gałąź {plan['branch']}?", [f"Lokalna gałąź {plan['branch']} wróci do rewizji {_short(plan['before'])}; commity powyżej zostaną odłączone od gałęzi (zostają w reflogu klonu).",
                                                                  "Pliki w klonie zostają bez zmian, a zmiany z cofniętego commitu wracają do indeksu jako niezatwierdzone." if plan["entry"]["akcja"] != "merge"
                                                                  else "Scalenie zostaje cofnięte też w plikach klonu, jeśli gałąź jest bieżąca."],
        "srednie", "przesuwa lokalną gałąź wstecz.", "częściowo", "Odłączone commity można odzyskać z reflogu klonu; panel nie ma na to przycisku.", facts)


def _rejection_tip(repo: Repo, cel: dict[str, Any]) -> str:
    """Pełny skrót końca gałęzi (lokalnej albo `origin/*`), o ile zgadza się z tym, który widział właściciel; odrzucenie dotyczy dokładnie tego końca."""
    tip = _local_tip(repo, cel["galaz"]) or _remote_tip(repo, cel["galaz"])
    if tip is None or not tip.startswith(cel["rewizja"]):
        raise _refuse("Koniec gałęzi zmienił się od otwarcia widoku. Odśwież kolejkę.", "cel-zmienil-sie")
    return tip


def _describe_reject(repo: Repo, cel: dict[str, Any], target: list[tuple[str, str]]) -> OpisAkcji:
    tip = _rejection_tip(repo, cel)
    return OpisAkcji(
        f"Odrzucić gałąź {cel['galaz']}?", ["Gałąź dostanie oznaczenie „odrzucona” z komentarzem dla agenta. Commity i gałąź zostają w klonie bez zmian; nowy commit agenta zdejmie odrzucenie.",
                                    f"Komentarz trafi też do pliku .git/{REVIEW_FILE} klonu (poza drzewem roboczym, nie wchodzi do commitów), skąd agent może go przeczytać."],
        "niskie", "to tylko oznaczenie w panelu i plik w katalogu .git klonu.", "tak", "Przycisk „Cofnij odrzucenie” zdejmuje oznaczenie.", [*target, ("Gałąź", cel["galaz"]), ("Koniec gałęzi", _short(tip)), ("Komentarz dla agenta", cel["komentarz"][:600])])


def _describe_unreject(s: Services, repo: Repo, cel: dict[str, Any], target: list[tuple[str, str]]) -> OpisAkcji:
    record = s.journal.rejections().get(s.journal.key(repo.clone.id, cel["galaz"]))
    if record is None:
        raise _refuse("Ta gałąź nie jest oznaczona jako odrzucona.", "cel-zmienil-sie")
    return OpisAkcji(f"Cofnąć odrzucenie gałęzi {cel['galaz']}?", ["Oznaczenie „odrzucona” i komentarz dla agenta zostaną usunięte."], "niskie", "to tylko oznaczenie w panelu.", "tak",
                     "Gałąź można odrzucić ponownie z nowym komentarzem.", [*target, ("Gałąź", cel["galaz"]), ("Komentarz", str(record.get("komentarz", ""))[:600])])


REVIEW_FILE = "danaco-review.json"


def _publish_review(s: Services, repo: Repo) -> str:
    """Odrzucenia klonu z komentarzami w `<katalog .git>/danaco-review.json` (poza drzewem roboczym, nie trafia do commitów), zapisane jako właściciel klonu,
    żeby agent pracujący w klonie mógł je przeczytać. Błąd zapisu nie cofa odrzucenia: wynik mówi, czy plik powstał."""
    records = [r for r in s.journal.rejections().values() if isinstance(r, dict) and r.get("repo") == repo.clone.id]
    data = json.dumps({"odrzucone_galezie": sorted(({k: r.get(k) for k in ("galaz", "rewizja", "komentarz", "czas", "kto")} for r in records), key=lambda r: str(r["galaz"]))},
                      ensure_ascii=False, indent=1) + "\n"
    try:
        path = Path(repo.text(["rev-parse", "--absolute-git-dir"])) / REVIEW_FILE
        s.runner.write_file(path, data.encode("utf-8"))
    except GitError as error:
        return "nie zapisano: " + error.message
    return f".git/{REVIEW_FILE}"


# --- wykonanie ------------------------------------------------------------------------------------------------------------------

def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    s = _services(ustawienia)
    repo = _repo(s, cel)
    lock = _lock(repo)
    if not lock.acquire(blocking=False):
        raise _refuse("Inna czynność w tym repozytorium właśnie trwa. Poczekaj na jej koniec.")
    try:
        if akcja == FETCH:
            return _do_fetch(s, k, repo)
        if akcja == COMMIT:
            return _do_commit(s, k, repo, cel)
        if akcja == MERGE:
            return _do_merge(s, k, repo, cel)
        if akcja == PUSH:
            return _do_push(s, k, ustawienia, repo, cel)
        if akcja == REVERT:
            return _do_revert(s, k, repo, cel)
        if akcja == RESET:
            return _do_reset(s, k, repo, cel)
        if akcja == REJECT:
            tip = _rejection_tip(repo, cel)
            record = s.journal.reject(repo.clone.id, cel["galaz"], tip, cel["komentarz"], _who(k))
            _journal(s, k, repo, "reject", cel["galaz"], None, tip, komunikat=cel["komentarz"][:300])
            return {"komunikat": f"Gałąź {cel['galaz']} oznaczona jako odrzucona.",
                    "szczegoly": {"galaz": cel["galaz"], "komentarz": record["komentarz"][:200], "plik_dla_agenta": _publish_review(s, repo)}}
        s.journal.clear_rejection(repo.clone.id, cel["galaz"])
        _journal(s, k, repo, "unreject", cel["galaz"], None, None)
        return {"komunikat": f"Odrzucenie gałęzi {cel['galaz']} cofnięte.", "szczegoly": {"galaz": cel["galaz"], "plik_dla_agenta": _publish_review(s, repo)}}
    except GitError as error:
        raise _error(error) from error
    finally:
        lock.release()


def _do_fetch(s: Services, k: Kontekst, repo: Repo) -> dict[str, Any]:
    url = _origin_url(repo)
    def remote_refs() -> dict[str, str]:
        lines = repo.text(["for-each-ref", "--format=%(refname) %(objectname)", "refs/remotes/origin"]).splitlines()
        return dict(line.split(" ", 1) for line in lines if not line.startswith("refs/remotes/origin/HEAD "))
    before = remote_refs()
    repo.git(["fetch", "--prune", "origin"], network_url=url, timeout=120, read_only=False)
    after = remote_refs()
    changed = sum(1 for name in set(before) | set(after) if before.get(name) != after.get(name))
    _journal(s, k, repo, "fetch", None, None, None, komunikat=f"zmienione odnośniki: {changed}")
    return {"komunikat": "Pobrano zmiany z GitHuba." if changed else "Klon ma już aktualne odnośniki zdalne.", "szczegoly": {"zmienione_odnosniki": changed}}


def _do_commit(s: Services, k: Kontekst, repo: Repo, cel: dict[str, Any]) -> dict[str, Any]:
    branch = _ready(repo, need_branch=True)
    selected, _ = _commit_selection(repo, cel)
    # Stara ścieżka przeniesionego pliku jest już w indeksie jako usunięta (zmiana nazwy widać tylko po `git mv`), więc `add` dostaje tylko nowe ścieżki.
    paths = sorted({p for c in selected for p in (c["sciezka"], c.get("poprzednia")) if p})
    has_head = repo.git(["rev-parse", "--verify", "--quiet", "HEAD"], ok=(0, 1)).code == 0
    before = repo.text(["rev-parse", "HEAD"]) if has_head else None
    repo.git(["add", "-A", "--", *sorted(c["sciezka"] for c in selected)], read_only=False)
    try:
        if has_head:
            repo.git(["commit", "--only", "--no-verify", "--cleanup=whitespace", "-F", "-", "--", *paths], input=cel["wiadomosc"].encode("utf-8"), read_only=False)
        else:
            repo.git(["commit", "--no-verify", "--cleanup=whitespace", "-F", "-"], input=cel["wiadomosc"].encode("utf-8"), read_only=False)
    except GitError:
        if has_head:
            repo.git(["reset", "-q", "HEAD", "--", *paths], ok=(0, 1), read_only=False)
        raise
    after = repo.text(["rev-parse", "HEAD"])
    message = repo.git(["log", "-1", "--format=%B", after, "--"]).text.rstrip("\n")
    committed = set(repo.text(["diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-M", "-z", after]).split("\x00")) - {""}
    problems = []
    if after == before:
        problems.append("rewizja nie zmieniła się")
    if not message.endswith(TRAILER):
        problems.append("wiadomość nie kończy się wymaganym wierszem Co-Authored-By")
    if not set(c["sciezka"] for c in selected) <= committed:
        problems.append("nie wszystkie zaznaczone pliki są w commicie")
    if problems:
        raise GitError("weryfikacja-nieudana", "Commit powstał, ale weryfikacja się nie powiodła: " + "; ".join(problems) + ". Sprawdź stan klonu.")
    entry = _journal(s, k, repo, "commit", branch, before, after, pliki=paths, komunikat=message.split("\n", 1)[0])
    return {"komunikat": f"Zatwierdzono {len(selected)} plików na gałęzi {branch} (commit {_short(after)}).",
            "szczegoly": {"galaz": branch, "rewizja_przed": _short(before), "rewizja_po": _short(after), "pliki": len(selected), "weryfikacja": "rev-parse i treść wiadomości zgodne", "czynnosc": entry["id"]}}


def _do_merge(s: Services, k: Kontekst, repo: Repo, cel: dict[str, Any]) -> dict[str, Any]:
    main, tip, old_main = _merge_plan(repo, cel["galaz"])
    if repo.current_branch() == main:
        repo.git(["merge", "--ff-only", "--no-edit", tip], read_only=False)
    else:
        repo.git(["update-ref", "-m", f"danaco: scalenie {cel['galaz']} (fast-forward)", f"refs/heads/{main}", tip, old_main], read_only=False)
    now = _local_tip(repo, main)
    if now != tip:
        raise GitError("weryfikacja-nieudana", f"Po scaleniu {main} wskazuje {_short(now)}, a oczekiwano {_short(tip)}. Sprawdź stan klonu.")
    entry = _journal(s, k, repo, "merge", main, old_main, tip, zrodlo=cel["galaz"])
    return {"komunikat": f"Gałąź {main} przesunięta do końca gałęzi {cel['galaz']} ({_short(tip)}).",
            "szczegoly": {"galaz": main, "rewizja_przed": _short(old_main), "rewizja_po": _short(tip), "weryfikacja": f"rev-parse refs/heads/{main} = {_short(tip)}", "czynnosc": entry["id"]}}


def _do_push(s: Services, k: Kontekst, ustawienia: Ustawienia, repo: Repo, cel: dict[str, Any]) -> dict[str, Any]:
    branch = cel["galaz"]
    tip, remote, _ = _push_plan(repo, ustawienia, branch)
    url = _origin_url(repo)
    repo.git(["push", "origin", f"refs/heads/{branch}:refs/heads/{branch}"], network_url=url, timeout=120, read_only=False)
    listing = repo.text(["ls-remote", "origin", f"refs/heads/{branch}"], network_url=url, timeout=60)
    remote_now = listing.split()[0] if listing else None
    if remote_now != tip:
        raise GitError("weryfikacja-nieudana", f"Po wypchnięciu ls-remote pokazuje {_short(remote_now)}, a oczekiwano {_short(tip)}. Sprawdź stan GitHuba.")
    entry = _journal(s, k, repo, "push", branch, remote, tip)
    return {"komunikat": f"Gałąź {branch} wypchnięta do origin ({_short(tip)}).",
            "szczegoly": {"galaz": branch, "rewizja_przed": _short(remote), "rewizja_po": _short(tip), "weryfikacja": f"ls-remote origin = {_short(tip)}", "czynnosc": entry["id"]}}


def _do_revert(s: Services, k: Kontekst, repo: Repo, cel: dict[str, Any]) -> dict[str, Any]:
    plan = _revert_plan(repo, cel["rewizja"])
    branch = repo.current_branch()
    before = repo.text(["rev-parse", "HEAD"])
    done = repo.git(["revert", "--no-commit", plan["full"]], ok=(0, 1, 128), read_only=False)
    if done.code != 0:
        repo.git(["reset", "--merge"], ok=(0, 128), read_only=False)
        raise GitError("konflikt-cofniecia", "Commitu nie da się cofnąć automatycznie, bo późniejsze zmiany dotykają tych samych miejsc. Klon wrócił do stanu sprzed próby.")
    message = f'Revert "{plan["subject"]}"\n\nThis reverts commit {plan["full"]}.\n\n{TRAILER}\n'
    try:
        repo.git(["commit", "--no-verify", "--cleanup=whitespace", "-F", "-"], input=message.encode("utf-8"), read_only=False)
    except GitError:
        repo.git(["reset", "--merge"], ok=(0, 128), read_only=False)
        raise
    after = repo.text(["rev-parse", "HEAD"])
    parent = repo.text(["rev-parse", f"{after}^"])
    if after == before or parent != before:
        raise GitError("weryfikacja-nieudana", "Commit odwracający nie wylądował bezpośrednio na poprzednim końcu gałęzi. Sprawdź stan klonu.")
    entry = _journal(s, k, repo, "revert", branch, before, after, zrodlo=plan["full"], komunikat=message.split("\n", 1)[0])
    return {"komunikat": f"Commit {_short(plan['full'])} cofnięty nowym commitem {_short(after)} na gałęzi {branch}.",
            "szczegoly": {"galaz": branch, "rewizja_przed": _short(before), "rewizja_po": _short(after), "weryfikacja": "rodzic nowego commitu = poprzedni koniec gałęzi", "czynnosc": entry["id"]}}


def _do_reset(s: Services, k: Kontekst, repo: Repo, cel: dict[str, Any]) -> dict[str, Any]:
    plan = _reset_plan(s, repo, cel)
    branch, before, after = plan["branch"], plan["before"], plan["after"]
    if repo.current_branch() == branch:
        repo.git(["reset", "--keep" if plan["entry"]["akcja"] == "merge" else "--soft", before], read_only=False)
    else:
        repo.git(["update-ref", "-m", f"danaco: cofnięcie czynności {plan['entry']['id']}", f"refs/heads/{branch}", before, after], read_only=False)
    now = _local_tip(repo, branch)
    if now != before:
        raise GitError("weryfikacja-nieudana", f"Po cofnięciu {branch} wskazuje {_short(now)}, a oczekiwano {_short(before)}. Sprawdź stan klonu.")
    entry = _journal(s, k, repo, "reset", branch, after, before, cofnieto=plan["entry"]["id"])
    s.journal.mark_undone(plan["entry"]["id"], entry["id"])
    return {"komunikat": f"Gałąź {branch} przywrócona do {_short(before)}.", "szczegoly": {"galaz": branch, "rewizja_przed": _short(after), "rewizja_po": _short(before), "weryfikacja": f"rev-parse refs/heads/{branch} = {_short(before)}"}}
