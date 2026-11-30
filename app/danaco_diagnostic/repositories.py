# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Repozytoria: lokalne klony git na serwerze — gałąź, ostatni commit, rozjazd z `origin` (ahead/behind), niezatwierdzone zmiany, wykaz gałęzi przed `origin`.

Tylko odczyt, bez sieci: git nie pobiera niczego z GitHuba (`fetch` robi strona Git), więc „za originem” liczy się względem ostatnio pobranych odwołań
(`refs/remotes/origin/*`), a czas ostatniego pobrania pochodzi z `.git/FETCH_HEAD`. Git dostaje wyizolowane środowisko (bez konfiguracji użytkownika i systemu,
bez haków i monitora systemu plików), a repozytorium, którego konfiguracja uruchamia programy przy odczycie plików (filtry, sterowniki, `textconv`), nie jest
badane poleceniem `status` — wynik ma wtedy `blocked` i powód. Odczyt `repozytoria-lokalne` idzie przez `odczyty_zarzadzania` (na tym serwerze w procesie
usługi, na drugim przez SSH).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import projects
from .git_repository import WZOR_URUCHAMIAJACEGO_USTAWIENIA
from .context import Kontekst, iso
from .authentication import BladAkcji

KATALOGI_PROGRAMOW = "/usr/local/bin:/usr/bin:/bin"
LIMIT_GIT_S = 20.0
LIMIT_STATUSU_S = 40.0
CZAS_PAMIECI_S = 20.0
MAKS_KLONOW = 80
MAKS_GALEZI_PRZED = 12
MAKS_PROBEK_ZMIAN = 8
PLIKI_OPISU = ("README.md", "README", "readme.md", "README.txt")
SEP = "\x1f"

_pamiec: dict[str, tuple[float, dict[str, Any]]] = {}
_blokada = threading.Lock()


def _srodowisko() -> dict[str, str]:
    return {"PATH": KATALOGI_PROGRAMOW, "LC_ALL": "C.UTF-8", "HOME": "/nonexistent", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
            "GIT_OPTIONAL_LOCKS": "0", "GIT_PAGER": "cat", "GIT_EDITOR": "true", "GIT_LITERAL_PATHSPECS": "1"}


def git(katalog: Path, argumenty: list[str], limit_s: float = LIMIT_GIT_S, kody: tuple[int, ...] = (0,)) -> tuple[int, str]:
    """Polecenie git tylko do odczytu w klonie; kod wyjścia spoza `kody` daje `BladAkcji("git-blad")` z początkiem komunikatu git."""
    program = shutil.which("git", path=KATALOGI_PROGRAMOW) or "git"
    polecenie = [program, "-c", "safe.directory=*", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "core.quotepath=off", "-c", "core.pager=cat",
                 "--no-optional-locks", "-C", str(katalog), *argumenty]
    try:
        wynik = subprocess.run(polecenie, capture_output=True, timeout=limit_s, check=False, env=_srodowisko(), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as blad:
        raise BladAkcji("limit-czasu", f"Polecenie git {argumenty[0]} trwało ponad {int(limit_s)} s.") from blad
    except OSError as blad:
        raise BladAkcji("narzedzie-niedostepne", "Na tym serwerze nie ma programu git.") from blad
    if wynik.returncode not in kody:
        raise BladAkcji("git-blad", f"Polecenie git {argumenty[0]} nie powiodło się: {wynik.stderr.decode('utf-8', errors='replace').strip()[:300]}")
    return wynik.returncode, wynik.stdout.decode("utf-8", errors="replace")


def konfiguracja_uruchamiajaca(katalog: Path) -> list[str]:
    """Ustawienia z konfiguracji repozytorium, które uruchamiają programy przy odczycie plików (filtry, sterowniki scalania, `textconv`, vcs)."""
    _, wyjscie = git(katalog, ["config", "--list", "--name-only", "-z"], kody=(0, 1))
    return sorted({n for n in wyjscie.split("\x00") if WZOR_URUCHAMIAJACEGO_USTAWIENIA.match(n)})


def rozbierz_status(wyjscie: str) -> dict[str, Any]:
    """`git status --porcelain=v2 --branch -z`: gałąź, commit, upstream, przed/za upstreamem i liczba zmian według rodzaju."""
    wynik: dict[str, Any] = {"branch": None, "oid": None, "upstream": None, "ahead": None, "behind": None, "changed": 0, "untracked": 0, "conflicts": 0, "staged": 0, "samples": []}
    pola = wyjscie.split("\x00")
    i = 0
    while i < len(pola):
        wiersz = pola[i]
        i += 1
        if wiersz.startswith("# branch.head "):
            glowa = wiersz[len("# branch.head "):]
            wynik["branch"] = None if glowa == "(detached)" else glowa
        elif wiersz.startswith("# branch.oid "):
            oid = wiersz[len("# branch.oid "):]
            wynik["oid"] = None if oid == "(initial)" else oid
        elif wiersz.startswith("# branch.upstream "):
            wynik["upstream"] = wiersz[len("# branch.upstream "):]
        elif wiersz.startswith("# branch.ab "):
            trafienie = re.match(r"# branch\.ab \+(\d+) -(\d+)", wiersz)
            if trafienie:
                wynik["ahead"], wynik["behind"] = int(trafienie.group(1)), int(trafienie.group(2))
        elif wiersz.startswith(("1 ", "2 ", "u ")):
            rodzaj = wiersz[0]
            xy = wiersz[2:4]
            sciezka = wiersz.split(" ", 8 if rodzaj == "1" else 9 if rodzaj == "2" else 10)[-1]
            if rodzaj == "2":
                i += 1  # druga ścieżka zmiany nazwy
            if rodzaj == "u":
                wynik["conflicts"] += 1
            else:
                wynik["changed"] += 1
                if xy[0] != ".":
                    wynik["staged"] += 1
            if len(wynik["samples"]) < MAKS_PROBEK_ZMIAN:
                wynik["samples"].append({"path": sciezka, "xy": xy})
        elif wiersz.startswith("? "):
            wynik["untracked"] += 1
            if len(wynik["samples"]) < MAKS_PROBEK_ZMIAN:
                wynik["samples"].append({"path": wiersz[2:], "xy": "??"})
    wynik["dirty_count"] = wynik["changed"] + wynik["untracked"] + wynik["conflicts"]
    return wynik


def _operacja_w_toku(git_dir: Path) -> str | None:
    for plik, nazwa in (("MERGE_HEAD", "merge"), ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert"), ("rebase-merge", "rebase"), ("rebase-apply", "rebase"), ("BISECT_LOG", "bisect")):
        if (git_dir / plik).exists():
            return nazwa
    return None


def _ostatni_commit(katalog: Path) -> dict[str, Any] | None:
    kod, wyjscie = git(katalog, ["log", "-1", f"--format=%H{SEP}%an{SEP}%aI{SEP}%s"], kody=(0, 128))
    pola = wyjscie.strip().split(SEP)
    if kod != 0 or len(pola) < 4:
        return None
    return {"sha": pola[0], "author": pola[1], "time": pola[2], "subject": pola[3][:200]}


def _galaz_domyslna(katalog: Path) -> str | None:
    kod, wyjscie = git(katalog, ["symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"], kody=(0, 1))
    return wyjscie.strip().removeprefix("origin/") or None if kod == 0 else None


def _galezie_przed_origin(katalog: Path) -> list[dict[str, Any]]:
    """Gałęzie lokalne z commitami, których nie ma w ich upstreamie (albo bez upstreamu): niewypchnięta praca."""
    _, wyjscie = git(katalog, ["for-each-ref", f"--format=%(refname:short){SEP}%(upstream:short){SEP}%(upstream:track)", "refs/heads"])
    wynik = []
    for wiersz in wyjscie.splitlines():
        nazwa, upstream, stan = (wiersz.split(SEP) + ["", ""])[:3]
        przed = re.search(r"ahead (\d+)", stan)
        za = re.search(r"behind (\d+)", stan)
        if not upstream:
            wynik.append({"branch": nazwa, "upstream": None, "ahead": None, "behind": None, "reason": "no-upstream"})
        elif przed or za or "gone" in stan:
            wynik.append({"branch": nazwa, "upstream": upstream, "ahead": int(przed.group(1)) if przed else 0, "behind": int(za.group(1)) if za else 0,
                          "reason": "gone" if "gone" in stan else "diverged"})
    # Gałęzie z rozjazdem (przed i za upstreamem) są ważniejsze niż gałęzie bez upstreamu, więc idą na początek listy.
    wynik.sort(key=lambda g: g["reason"] == "no-upstream")
    return wynik


def _liczba_stash(katalog: Path) -> int:
    kod, wyjscie = git(katalog, ["stash", "list"], kody=(0, 128))
    return len([w for w in wyjscie.splitlines() if w.strip()]) if kod == 0 else 0


def stan_klonu(klon: dict[str, Any], serwer: str, projekt: str | None) -> dict[str, Any]:
    """Pełny stan jednego klonu; błąd odczytu nie przerywa listy (pole `error`)."""
    katalog = Path(klon["path"])
    wynik: dict[str, Any] = {**klon, "server": serwer, "project": projekt, "default_branch": None, "head": None, "upstream": None, "ahead": None, "behind": None, "dirty_count": None,
                             "untracked": None, "changed": None, "conflicts": None, "staged": None, "samples": [], "operation": None, "stash": None, "branches_unpushed": [], "branches_unpushed_total": 0,
                             "fetched": None, "blocked": None, "error": None, "state": "unknown"}
    git_dir = projects._git_dir(katalog)
    wynik["entry_file"] = next((n for n in PLIKI_OPISU if (katalog / n).is_file()), None)
    try:
        if git_dir is not None:
            wynik["operation"] = _operacja_w_toku(git_dir)
            fetch = git_dir / "FETCH_HEAD"
            wynik["fetched"] = iso(fetch.stat().st_mtime) if fetch.exists() else None
        wynik["head"] = _ostatni_commit(katalog)
        wynik["default_branch"] = _galaz_domyslna(katalog)
        zablokowane = konfiguracja_uruchamiajaca(katalog)
        if zablokowane:
            wynik["blocked"] = "Konfiguracja repozytorium uruchamia programy przy odczycie plików (" + ", ".join(zablokowane[:4]) + "), więc stan zmian nie jest badany."
        else:
            _, status = git(katalog, ["status", "--porcelain=v2", "--branch", "-z", "--untracked-files=normal"], limit_s=LIMIT_STATUSU_S)
            wynik.update({k: v for k, v in rozbierz_status(status).items() if k != "oid"})
        wynik["stash"] = _liczba_stash(katalog)
        galezie = _galezie_przed_origin(katalog)
        wynik["branches_unpushed"] = galezie[:MAKS_GALEZI_PRZED]
        wynik["branches_unpushed_total"] = len(galezie)
    except BladAkcji as blad:
        wynik["error"] = blad.komunikat
    wynik["state"] = _stan_ogolny(wynik)
    return wynik


def _stan_ogolny(w: dict[str, Any]) -> str:
    """`error`, `blocked`, `operation` (trwa scalanie itp.), `dirty` (niezatwierdzone zmiany), `diverged` (przed i za), `ahead`, `behind`, `no-upstream`, `clean`."""
    if w["error"]:
        return "error"
    if w["blocked"]:
        return "blocked"
    if w["operation"]:
        return "operation"
    if w["dirty_count"]:
        return "dirty"
    if w["ahead"] and w["behind"]:
        return "diverged"
    if w["ahead"]:
        return "ahead"
    if w["behind"]:
        return "behind"
    if w["upstream"] is None and w["origin"]:
        return "no-upstream"
    return "clean"


def znajdz_klony(k: Kontekst, korzen_projektow: Path | None = None, dodatkowe: list[Path] | None = None) -> list[tuple[dict[str, Any], str | None]]:
    """Klony na serwerze: `<projekty>/*/repository`, `<projekty>/*/repositories/*` oraz `/<serwer>/danaco-programs` i `/<serwer>/danaco-config`, jeśli są repozytoriami."""
    korzen = projects.katalog_projektow(k, korzen_projektow)
    wynik: list[tuple[dict[str, Any], str | None]] = []
    for nazwa in projects.lista_nazw(korzen):
        for klon in projects.klony_projektu(korzen / nazwa):
            wynik.append((klon, nazwa))
    domyslne = [Path(f"/{k.ustawienia.serwer}/danaco-programs"), Path(f"/{k.ustawienia.serwer}/danaco-config")] if korzen_projektow is None else []
    for katalog in (dodatkowe if dodatkowe is not None else domyslne):
        wpis = projects.repozytorium_z_konfiguracji(katalog)
        if wpis is not None:
            wynik.append((wpis, None))
    return wynik[:MAKS_KLONOW]


def read_clones(k: Kontekst, parametry: dict[str, Any] | None, korzen_projektow: Path | None = None, dodatkowe: list[Path] | None = None, pamiec: bool = True) -> dict[str, Any]:
    """Odczyt `repozytoria-lokalne`: lokalne klony tego serwera ze stanem git (bez parametrów)."""
    if parametry:
        raise BladAkcji("zle-zadanie", "Lista klonów nie przyjmuje parametrów.")
    serwer = k.ustawienia.serwer
    teraz = time.monotonic()
    with _blokada:
        wpis = _pamiec.get(serwer)
        if pamiec and wpis is not None and teraz - wpis[0] < CZAS_PAMIECI_S:
            return wpis[1]
    klony = znajdz_klony(k, korzen_projektow, dodatkowe)
    with ThreadPoolExecutor(max_workers=6) as pula:
        stany = list(pula.map(lambda para: stan_klonu(para[0], serwer, para[1]), klony))
    wynik = {"server": serwer, "collected": iso(time.time()), "clones": stany}
    if pamiec:
        with _blokada:
            _pamiec[serwer] = (teraz, wynik)
    return wynik
