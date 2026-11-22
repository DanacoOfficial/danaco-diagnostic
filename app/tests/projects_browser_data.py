# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dane dla scenariuszy przeglądarkowych stron „Projekty” i „Repozytoria” (`browser/projects.cjs`, mock `projects_mock.cjs`): odpowiedzi API wyliczone prawdziwym kodem
backendu (`projects`, `repositories`, `projects_routes`) na drzewach testowych dwóch serwerów, lokalnych klonach git i mocku API GitHub — bez zmyślonych kształtów."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import danaco_code_cli_sessions, management_reads, projects, projects_routes, projects_runtime, repositories
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.repositories_github import KlientGitHub

from . import mock_github, projects_helpers
from .base import ustawienia_probne

SESJE = {"sesje": [
    {"klucz": "k1", "konto": "danaco-official", "tytul": "Prace nad aplikacją", "kategoria": "aplikacja", "ostatnia_aktywnosc": "2999-01-01T00:00:00Z", "zapis_aktywnej": True,
     "utworzono": "2026-10-21T08:00:00Z", "katalog_projektu": "/danaco-server/danaco-projects/danaco-app/repository", "projekt": "danaco-app"},
    {"klucz": "k2", "konto": "danaco-nexus-agent", "tytul": "Zakończona sesja agenta", "kategoria": "aplikacja", "ostatnia_aktywnosc": "2026-10-01T10:00:00Z", "zapis_aktywnej": False,
     "utworzono": "2026-10-01T09:00:00Z", "katalog_projektu": "/danaco-server/danaco-projects/danaco-app", "projekt": "danaco-app"},
    {"klucz": "k3", "konto": "danaco-nexus-agent", "tytul": "Wydanie programu diagnostycznego", "kategoria": "aplikacja", "ostatnia_aktywnosc": "2026-10-20T09:00:00Z",
     "katalog_projektu": "/danaco-server/danaco-projects/danaco-diag", "projekt": None},
]}

DRUGI_SERWER_JEDNOSTKI = {"danaco-app.service": "[Service]\nExecStart=/usr/bin/node /danaco-nexus/danaco-projects/danaco-app/environments/production/current/server.js\nEnvironment=PORT=3300\n"}


def _drzewo_drugiego_serwera(korzen: Path) -> Path:
    projekty = korzen / "danaco-projects"
    projects_helpers.zapisz(projekty / "danaco-app" / "README.md", "# /danaco-nexus/danaco-projects/danaco-app — aplikacja na drugim serwerze\n\n## Cel\nTa sama nazwa co na pierwszym serwerze.\n")
    projects_helpers.wydanie(projekty / "danaco-app" / "environments" / "production" / "releases", "2026-10-12-0a0a0a0a", "0a0a0a0a" + "0" * 32, "2026-10-12T10:00:00Z")
    os.symlink("releases/2026-10-12-0a0a0a0a", projekty / "danaco-app" / "environments" / "production" / "current")
    projects_helpers.zrob_klon(projekty / "danaco-app" / "repository")
    projects_helpers.zapisz(projekty / "danaco-app" / "repository" / "b.txt", "lokalny\n")
    projects_helpers.git(projekty / "danaco-app" / "repository", "add", "-A")
    projects_helpers.git(projekty / "danaco-app" / "repository", "commit", "-q", "-m", "commit tylko na drugim serwerze")
    projects_helpers.zapisz(projekty / "danaco-embed" / "README.md", "# danaco-embed — usługa osadzeń\n")
    projects_helpers.zapisz(projekty / "danaco-embed" / "environments" / "production" / "data" / "x.txt", "d\n")
    return projekty


def zbuduj(katalog: Path) -> dict:
    """Odpowiedzi API dla scenariuszy: `lista_projektow`, `szczegoly_projektow` (klucz `serwer:id`), `lista_repozytoriow`, `szczegoly_repozytoriow` (klucz id)."""
    serwer = projects_helpers.drzewo_projektow(katalog / "serwer")
    nexus = _drzewo_drugiego_serwera(katalog / "nexus")
    app = serwer / "danaco-app" / "repository"
    projects_helpers.zapisz(app / "a.txt", "zmieniony\n")
    projects_helpers.zapisz(app / "nowy.txt", "nowy\n")
    projects_helpers.zrob_klon(serwer / "danaco-data" / "repository", github=None)
    caddy = katalog / "Caddyfile"
    caddy.write_text(projects_helpers.CADDYFILE, encoding="utf-8")
    korzenie = {"danaco-server": serwer, "danaco-nexus": nexus}
    jednostki = {"danaco-server": projects_helpers.JEDNOSTKI, "danaco-nexus": DRUGI_SERWER_JEDNOSTKI}
    oryginal_znajdz = repositories.znajdz_klony
    aktualny = threading.local()

    def odczytaj(serwer_odczytu: str, nazwa: str, parametry: object) -> dict:
        # Odczyty obu serwerów idą równolegle w osobnych wątkach; wątek pamięta, którego serwera jednostki ma podawać podmieniony odczyt plików jednostek.
        aktualny.serwer = serwer_odczytu
        k = Kontekst(ustawienia_probne(katalog, serwer=serwer_odczytu, strony={"pliki_caddy": [str(caddy)]}),
                     wykonawca=projects_helpers.systemctl_falszywy({"danaco-app.service", "danaco-multi-website.service"}))
        return management_reads.odczytaj(k, nazwa, parametry)

    usluga = SimpleNamespace(
        ustawienia=SimpleNamespace(serwer="danaco-server", sasiedzi=[SimpleNamespace(serwer="danaco-nexus", wylaczony=False, ssh="x")]),
        odczyty=SimpleNamespace(odczytaj=odczytaj))
    zalozenia = (
        mock.patch.object(projects, "katalog_projektow", side_effect=lambda k, korzen=None: korzenie[k.ustawienia.serwer]),
        mock.patch.object(projects_runtime, "wczytaj_jednostki", side_effect=lambda *a: jednostki[aktualny.serwer]),
        mock.patch.object(projects_runtime, "nasluchuje", return_value=False),
        mock.patch.object(projects.pwd, "getpwnam", side_effect=lambda n: object() if n in ("danaco-nexus-agent", "danaco-official") else (_ for _ in ()).throw(KeyError(n))),
        mock.patch.object(danaco_code_cli_sessions, "odczytaj_liste", return_value=SESJE),
        mock.patch.object(repositories, "znajdz_klony", side_effect=lambda k, korzen=None, dodatkowe=None: oryginal_znajdz(k, korzen, [])),
    )
    for zalozenie in zalozenia:
        zalozenie.start()
    projects_runtime._pamiec_sesji.clear()
    repositories._pamiec.clear()
    projects_routes.ustaw_klienta(KlientGitHub(token_loader=lambda: mock_github.TOKEN_PROBNY, transport=mock_github.MockGitHub()))
    try:
        lista = projects_routes.lista_projektow(usluga)
        szczegoly = {f"{p['server']}:{p['id']}": projects_routes.szczegoly_projektu(usluga, p["server"], p["id"]) for p in lista["projects"]}
        repozytoria = projects_routes.lista_repozytoriow(usluga)
        szczegoly_repo = {r["id"]: projects_routes.szczegoly_repozytorium(usluga, r["id"]) for r in repozytoria["repositories"]}
    finally:
        projects_routes.ustaw_klienta(None)
        for zalozenie in zalozenia:
            zalozenie.stop()
        projects_runtime._pamiec_sesji.clear()
        repositories._pamiec.clear()
    return {"lista_projektow": lista, "szczegoly_projektow": szczegoly, "lista_repozytoriow": repozytoria, "szczegoly_repozytoriow": szczegoly_repo}
