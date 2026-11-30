# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dane testowe stron „Projekty” i „Repozytoria”: drzewo `/<serwer>/danaco-projects` w katalogu tymczasowym w układzie z dysku serwerów, klony git z `origin`
i fałszywy `systemctl`.

Projekty drzewa:
  `danaco-app`   — układ standardowy: `environments/{production,staging}/current` → `releases/<data>-<skrót>`, rejestr `environments/rollback/releases.tsv`,
                   klon `repository/` z `origin` DanacoGroup/danaco-app (zmiany, commit przed originem), README z adresem domeny, usługi `danaco-app*.service`;
  `danaco-diag`  — program diagnostyczny: rejestr `wydania.json`, staging `staging/ostatni-test` (wersja, OK/BŁĄD), port stagingu w README;
  `danaco-multi` — programy w etapie (`website`, `services`) z własnymi rejestrami `rollback/<program>/releases.tsv`;
  `danaco-data`  — tylko dane (`environments/production/data`), bez wydań i bez klonu.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

SRODOWISKO_GIT = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "T",
                  "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "LC_ALL": "C"}


def git(katalog: Path, *argumenty: str) -> str:
    return subprocess.run(["git", "-C", str(katalog), *argumenty], check=True, capture_output=True, text=True, env={**SRODOWISKO_GIT, "HOME": str(katalog)}).stdout.strip()


def zapisz(sciezka: Path, tresc: str) -> None:
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text(tresc, encoding="utf-8")


def wydanie(katalog: Path, nazwa: str, commit: str, zbudowano: str) -> Path:
    cel = katalog / nazwa
    zapisz(cel / "RELEASE", f"project=probny\nrelease={nazwa}\ncommit={commit}\nref=main\nbuilt={zbudowano}\nserver=danaco-nexus\n")
    return cel


def zrob_klon(katalog: Path, github: str | None = "DanacoGroup/danaco-app") -> Path:
    """Klon z jednym commitem; z `github` ma `origin` i odwołanie `refs/remotes/origin/main` (jak po `git fetch`)."""
    katalog.mkdir(parents=True)
    git(katalog, "init", "-q", "-b", "main")
    zapisz(katalog / "a.txt", "a\n")
    zapisz(katalog / "README.md", "# Klon probny\n")
    git(katalog, "add", "-A")
    git(katalog, "commit", "-q", "-m", "start")
    if github:
        git(katalog, "remote", "add", "origin", f"git@github.com:{github}.git")
        git(katalog, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(katalog, "branch", "--set-upstream-to=origin/main", "main")
    return katalog


def drzewo_projektow(korzen: Path) -> Path:
    projekty = korzen / "danaco-projects"
    # --- danaco-app
    app = projekty / "danaco-app"
    zapisz(app / "README.md", "# /danaco-nexus/danaco-projects/danaco-app — aplikacja probna\n\n## Cel\nAplikacja próbna pod https://app.probna.example, repozytorium DanacoGroup/danaco-app.\n\n"
                              "## Kto korzysta\nKonto admin i agent.\n")
    zapisz(app / "environments" / "production" / "README.md", "# produkcja\n")
    wydanie(app / "environments" / "production" / "releases", "2026-10-14-1111aaaa", "1111aaaa" + "0" * 32, "2026-10-14T10:00:00Z")
    wydanie(app / "environments" / "production" / "releases", "2026-10-15-2222bbbb", "2222bbbb" + "0" * 32, "2026-10-15T10:00:00Z")
    wydanie(app / "environments" / "staging" / "releases", "2026-10-15-2222bbbb", "2222bbbb" + "0" * 32, "2026-10-15T10:00:00Z")
    wydanie(app / "environments" / "staging" / "releases", "2026-10-16-3333cccc", "3333cccc" + "0" * 32, "2026-10-16T10:00:00Z")
    os.symlink("releases/2026-10-15-2222bbbb", app / "environments" / "production" / "current")
    os.symlink("releases/2026-10-16-3333cccc", app / "environments" / "staging" / "current")
    zapisz(app / "environments" / "rollback" / "releases.tsv",
           "# czas UTC\tetap\twydanie\tcommit\twynik\tpoprzednie\n"
           "2026-10-14T10:00:00Z\tstaging\t2026-10-14-1111aaaa\t1111aaaa\tok\t-\n2026-10-14T10:01:00Z\tproduction\t2026-10-14-1111aaaa\t1111aaaa\tok\t-\n"
           "2026-10-15T10:00:00Z\tstaging\t2026-10-15-2222bbbb\t2222bbbb\tok\t-\n2026-10-15T10:01:00Z\tproduction\t2026-10-15-2222bbbb\t2222bbbb\tok\t2026-10-14-1111aaaa\n"
           "2026-10-16T10:00:00Z\tstaging\t2026-10-16-3333cccc\t3333cccc\tblad\t-\n")
    zapisz(app / "danaco-nexus-agent" / "projects" / "-x" / "s1.jsonl", "{}\n")
    zrob_klon(app / "repository")
    # --- danaco-diag
    diag = projekty / "danaco-diag"
    zapisz(diag / "README.md", "# /danaco-nexus/danaco-projects/danaco-diag — program diagnostyczny\n\n## Cel\nDiagnostyka, https://diag.probna.example.\n")
    zapisz(diag / "environments" / "staging" / "README.md", "# staging\nPróbna usługa działa na osobnym porcie 9195.\n")
    zapisz(diag / "environments" / "staging" / "ostatni-test" / "README.md", "# test\nWynik testu od początku do końca wersji 9d8c7b6a5:\n")
    zapisz(diag / "environments" / "staging" / "ostatni-test" / "dziennik.txt", "OK    logowanie\nOK    pliki\nBŁĄD  kopie\n")
    zapisz(diag / "environments" / "production" / "releases" / "rollback" / "wydania.json", json.dumps([
        {"wersja": "11111111", "produkcja_od": "2026-10-20T10:00:00Z", "commit": "1" * 40, "test": "ok", "produkcja_do": "2026-10-20T12:00:00Z"},
        {"wersja": "22222222", "produkcja_od": "2026-10-20T12:00:00Z", "commit": "2" * 40, "test": "ok", "produkcja_do": "2026-10-20T13:00:00Z"},
        {"wersja": "11111111", "produkcja_od": "2026-10-20T13:00:00Z", "cofniecie_z": "22222222", "produkcja_do": "2026-10-20T14:00:00Z"},
        {"wersja": "33333333", "produkcja_od": "2026-10-20T15:00:00Z", "commit": "3" * 40, "test": "ok"},
        {"wersja": "44444444", "commit": "4" * 40, "test": "nieudany", "czas": "2026-10-20T16:00:00Z"},
        {"wersja": "00000000", "commit": "0" * 40, "test": "nieudany", "czas": "2026-10-19T16:00:00Z"},
    ], ensure_ascii=False))
    wydanie(diag / "environments" / "production" / "releases", "33333333", "3" * 40, "2026-10-20T15:00:00Z")
    # --- danaco-multi
    multi = projekty / "danaco-multi"
    zapisz(multi / "README.md", "# /danaco-nexus/danaco-projects/danaco-multi — projekt z programami\n")
    for program, wersja in (("website", "aaaa1111"), ("services", "bbbb2222")):
        wydanie(multi / "environments" / "production" / "releases" / program, f"2026-10-14-{wersja}", wersja + "0" * 32, "2026-10-14T10:00:00Z")
        os.makedirs(multi / "environments" / "production" / program, exist_ok=True)
        os.symlink(f"../releases/{program}/2026-10-14-{wersja}", multi / "environments" / "production" / program / "current")
        zapisz(multi / "environments" / "rollback" / program / "releases.tsv", f"# czas\tetap\twydanie\tcommit\twynik\tpoprzednie\n2026-10-14T10:00:00Z\tproduction\t2026-10-14-{wersja}\t{wersja}\tok\t-\n")
    wydanie(multi / "environments" / "staging" / "releases" / "website", "2026-10-17-cccc3333", "cccc3333" + "0" * 32, "2026-10-17T10:00:00Z")
    os.makedirs(multi / "environments" / "staging" / "website", exist_ok=True)
    os.symlink("../releases/website/2026-10-17-cccc3333", multi / "environments" / "staging" / "website" / "current")
    # --- danaco-data
    zapisz(projekty / "danaco-data" / "environments" / "production" / "data" / "plik.txt", "dane\n")
    zapisz(projekty / "danaco-data" / "README.md", "# danaco-data\n")
    return projekty


JEDNOSTKI = {
    "danaco-app.service": "[Service]\nExecStart=/usr/bin/node /danaco-nexus/danaco-projects/danaco-app/environments/production/current/server.js\nEnvironment=PORT=3100\n",
    "danaco-app-staging.service": "[Service]\nExecStart=/usr/bin/node /danaco-nexus/danaco-projects/danaco-app/environments/staging/current/server.js\nEnvironment=PORT=3101\n",
    "danaco-app-worker.service": "[Service]\nExecStart=/usr/bin/node /danaco-nexus/danaco-projects/danaco-app/environments/production/current/worker.js\n",
    "danaco-multi-website.service": "[Service]\nExecStart=/usr/bin/node /danaco-nexus/danaco-projects/danaco-multi/environments/production/website/current/s.js\nEnvironment=PORT=3200\n",
    "danaco-multi-website-staging.service": "[Service]\nExecStart=/usr/bin/node /danaco-nexus/danaco-projects/danaco-multi/environments/staging/website/current/s.js\nEnvironment=PORT=3201\n",
    "danaco-diag.service": "[Service]\nExecStart=/usr/local/sbin/danaco-diagnostic usluga\n",
    "inne.service": "[Service]\nExecStart=/usr/bin/inne\n",
}

CADDYFILE = """app.probna.example {
	reverse_proxy 127.0.0.1:3100
}
test.app.probna.example {
	reverse_proxy 127.0.0.1:3101
}
diag.probna.example {
	root * /danaco-nexus/danaco-projects/danaco-diag/environments/production/current
	file_server
}
"""


def systemctl_falszywy(aktywne: set[str]) -> object:
    """Wykonawca `Kontekst.uruchom`: odpowiada na `systemctl show` blokami w kolejności argumentów (aktywne wskazane jednostki, reszta nieaktywna)."""
    def wykonaj(argv: list[str], czas_s: float) -> tuple[int, str]:
        if argv[:2] != ["systemctl", "show"]:
            return 127, ""
        jednostki = argv[argv.index("--") + 1:]
        bloki = []
        for nazwa in jednostki:
            czynna = nazwa in aktywne
            bloki.append("\n".join([f"Id={nazwa}", "LoadState=loaded", f"ActiveState={'active' if czynna else 'inactive'}", f"SubState={'running' if czynna else 'dead'}",
                                    "ActiveEnterTimestamp=Tue 2026-10-20 10:00:00 UTC" if czynna else "ActiveEnterTimestamp=", "MainPID=" + ("4242" if czynna else "0"), "NRestarts=1"]))
        return 0, "\n\n".join(bloki) + "\n"
    return wykonaj
