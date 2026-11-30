# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy API stron „Projekty” i „Repozytoria” (rejestrowane jednym wpisem `**projects_routes.trasy(self)` w server.py; wszystkie to odczyty wymagające sesji,
których nie przedłużają).

  GET /api/projects                          wszystkie projekty obu serwerów (`/<serwer>/danaco-projects/*`): wersja produkcji, kandydaci, adres, usługi, sesje
  GET /api/projects/detail?server=&id=       jeden projekt: rejestr wydań, katalogi wydań, README, sesje, repozytoria
  GET /api/repositories[?refresh=1]          repozytoria GitHub (DanacoGroup) połączone z lokalnymi klonami na serwerach: gałąź, commit, PR, CI, ahead/behind, zmiany
  GET /api/repositories/detail?id=[&refresh=1]  jedno repozytorium: PR ze stanem CI, ostatnie commity, przebiegi Actions, klony

Dane serwerów idą przez `odczyty_zarzadzania` (`projekty-lista`, `projekt-szczegoly`, `repozytoria-lokalne`): na tym serwerze w procesie usługi, na drugim przez SSH.
Niedostępny serwer albo GitHub nie przerywa odpowiedzi: błąd jest w polu `error` jego wpisu, a reszta danych zostaje. Token GitHub czyta wyłącznie `repositories_github`.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Any

from . import projects
from .repositories_github import BladGitHub, KlientGitHub
from .authentication import BladAkcji

_klient: KlientGitHub | None = None
MAKS_SERWEROW = 6
KOLEJNOSC_STANOW = ("error", "blocked", "operation", "diverged", "dirty", "ahead", "behind", "no-upstream", "unknown", "clean")


def klient_github() -> KlientGitHub:
    """Jeden klient GitHub na proces usługi (pamięć podręczna jest wspólna dla żądań); testy podstawiają własnego przez `ustaw_klienta`."""
    global _klient
    if _klient is None:
        _klient = KlientGitHub()
    return _klient


def ustaw_klienta(klient: KlientGitHub | None) -> None:
    global _klient
    _klient = klient


def serwery(usluga: Any) -> list[str]:
    ustawienia = usluga.ustawienia
    nazwy = [ustawienia.serwer]
    for sasiad in ustawienia.sasiedzi:
        if sasiad.serwer not in nazwy and not getattr(sasiad, "wylaczony", False) and getattr(sasiad, "ssh", None):
            nazwy.append(sasiad.serwer)
    return nazwy[:MAKS_SERWEROW]


def _odczyt_serwera(usluga: Any, serwer: str, odczyt: str, parametry: dict[str, Any] | None) -> dict[str, Any]:
    try:
        return {"server": serwer, "ok": True, **usluga.odczyty.odczytaj(serwer, odczyt, parametry)}
    except BladAkcji as blad:
        return {"server": serwer, "ok": False, "error": {"code": blad.kod, "message": blad.komunikat}}


def odczyt_serwerow(usluga: Any, odczyt: str, parametry: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    nazwy = serwery(usluga)
    with ThreadPoolExecutor(max_workers=len(nazwy)) as pula:
        return list(pula.map(lambda s: _odczyt_serwera(usluga, s, odczyt, parametry), nazwy))


# --- Repozytoria: GitHub + klony ------------------------------------------------------------------------------------------------------


def identyfikator_repozytorium(klon: dict[str, Any]) -> str:
    """Nazwa repozytorium GitHub z `origin` klonu; klon bez `origin` (lokalny) bierze nazwę projektu albo katalogu."""
    if klon.get("github"):
        return str(klon["github"]).split("/", 1)[1]
    return str(klon.get("project") or klon.get("name"))


def gorszy_stan(stany: list[str]) -> str:
    return min(stany, key=lambda s: KOLEJNOSC_STANOW.index(s) if s in KOLEJNOSC_STANOW else len(KOLEJNOSC_STANOW)) if stany else "none"


def polacz_repozytoria(github: dict[str, Any] | None, blad_github: dict[str, str] | None, klony: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Wpisy repozytoriów: wszystkie z GitHuba i lokalne klony dopasowane po nazwie (klon bez odpowiednika na GitHubie to osobny wpis `local_only`)."""
    wpisy: dict[str, dict[str, Any]] = {}
    for repo in (github or {}).get("repositories", []):
        wpisy[repo["name"]] = {"id": repo["name"], "github": repo, "github_error": None, "clones": [], "projects": [], "local_only": False}
    for klon in klony:
        identyfikator = identyfikator_repozytorium(klon)
        wpis = wpisy.setdefault(identyfikator, {"id": identyfikator, "github": None, "github_error": None, "clones": [], "projects": [], "local_only": not klon.get("github")})
        wpis["clones"].append(klon)
        if klon.get("project") and klon["project"] not in wpis["projects"]:
            wpis["projects"].append(klon["project"])
    for wpis in wpisy.values():
        wpis["github_error"] = blad_github if wpis["github"] is None and not wpis["local_only"] else (wpis["github"] or {}).get("error")
        wpis["summary"] = {
            "clone_count": len(wpis["clones"]), "worst_state": gorszy_stan([c["state"] for c in wpis["clones"]]),
            "dirty_total": sum(c.get("dirty_count") or 0 for c in wpis["clones"]), "ahead_total": sum(c.get("ahead") or 0 for c in wpis["clones"]),
            "behind_total": sum(c.get("behind") or 0 for c in wpis["clones"]),
        }
    return sorted(wpisy.values(), key=lambda w: w["id"])


def _klony(wyniki_serwerow: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    klony: list[dict[str, Any]] = []
    serwery_stan = []
    for wynik in wyniki_serwerow:
        serwery_stan.append({"server": wynik["server"], "ok": wynik["ok"], "error": wynik.get("error"), "collected": wynik.get("collected")})
        if wynik["ok"]:
            klony += wynik["clones"]
    return klony, serwery_stan


def _github(odswiez: bool, szczegoly: str | None = None) -> tuple[dict[str, Any] | None, dict[str, str] | None]:
    try:
        klient = klient_github()
        wynik = klient.szczegoly(szczegoly, odswiez) if szczegoly else klient.lista(odswiez)
        return wynik, None
    except BladGitHub as blad:
        return None, {"code": blad.kod, "message": blad.komunikat}


def lista_repozytoriow(usluga: Any, odswiez: bool = False) -> dict[str, Any]:
    with ThreadPoolExecutor(max_workers=2) as pula:
        przyszle_klony = pula.submit(odczyt_serwerow, usluga, "repozytoria-lokalne")
        przyszly_github = pula.submit(_github, odswiez)
        klony, serwery_stan = _klony(przyszle_klony.result())
        github, blad = przyszly_github.result()
    return {"ok": True, "repositories": polacz_repozytoria(github, blad, klony), "servers": serwery_stan,
            "github": {"ok": github is not None, "error": blad, "collected": (github or {}).get("collected"), "rate_limit_remaining": klient_github().limit_pozostalo}}


def szczegoly_repozytorium(usluga: Any, identyfikator: str, odswiez: bool = False) -> dict[str, Any]:
    klony_wyniki = odczyt_serwerow(usluga, "repozytoria-lokalne")
    klony, serwery_stan = _klony(klony_wyniki)
    mozliwy_github = not any(identyfikator_repozytorium(k_) == identyfikator and not k_.get("github") for k_ in klony)
    github, blad = _github(odswiez, identyfikator) if mozliwy_github else (None, {"code": "lokalne", "message": "To repozytorium nie ma odpowiednika na GitHubie (klon bez origin)."})
    dopasowane = [k_ for k_ in klony if identyfikator_repozytorium(k_) == identyfikator]
    if github is None and not dopasowane and blad is not None and blad["code"] == "nie-ma":
        raise BladAkcji("nie-ma", f"Nie ma repozytorium {identyfikator} ani na GitHubie, ani wśród klonów.")
    wpis = polacz_repozytoria(None, blad, dopasowane)[0] if dopasowane else {"id": identyfikator, "github": None, "github_error": blad, "clones": [], "projects": [], "local_only": False,
                                                                           "summary": {"clone_count": 0, "worst_state": "none", "dirty_total": 0, "ahead_total": 0, "behind_total": 0}}
    wpis["github"] = github
    wpis["github_error"] = blad
    return {"ok": True, "repository": wpis, "servers": serwery_stan}


# --- Projekty ---------------------------------------------------------------------------------------------------------------------------


def lista_projektow(usluga: Any) -> dict[str, Any]:
    wyniki = odczyt_serwerow(usluga, "projekty-lista")
    projekty = [p for w in wyniki if w["ok"] for p in w["projects"]]
    return {"ok": True, "projects": projekty, "servers": [{"server": w["server"], "ok": w["ok"], "error": w.get("error"), "collected": w.get("collected"), "root": w.get("root"),
                                                           "notes": w.get("notes", [])} for w in wyniki]}


def szczegoly_projektu(usluga: Any, serwer: str, identyfikator: str) -> dict[str, Any]:
    if serwer not in serwery(usluga):
        raise BladAkcji("serwer-nieznany", f"Serwera {serwer} nie ma na liście.")
    if not projects.WZOR_ID_PROJEKTU.match(identyfikator):
        raise BladAkcji("zle-zadanie", "Podaj poprawny identyfikator projektu (id).")
    wynik = usluga.odczyty.odczytaj(serwer, "projekt-szczegoly", {"id": identyfikator})
    return {"ok": True, **wynik}


# --- uchwyty HTTP ------------------------------------------------------------------------------------------------------------------------


def _parametr(handler: Any, nazwa: str, domyslny: str | None = None) -> str | None:
    wartosc = handler._parametry_adresu().get(nazwa, domyslny)
    return wartosc if wartosc is None or len(wartosc) <= 200 else wartosc[:200]


def _odczyt(handler: Any, obsluga: Callable[[Any], dict[str, Any]]) -> None:
    handler._wymagaj_sesji(aktywnosc=False)
    handler._json(obsluga(handler))


def trasy(handler: Any) -> dict[tuple[str, str], Callable[[], None]]:
    """Trasy do rejestru tras usługi (jeden wpis w server.py)."""
    return {
        ("GET", "/api/projects"): partial(_odczyt, handler, lambda h: lista_projektow(h.usluga)),
        ("GET", "/api/projects/detail"): partial(_odczyt, handler, lambda h: szczegoly_projektu(h.usluga, _parametr(h, "server", "") or "", _parametr(h, "id", "") or "")),
        ("GET", "/api/repositories"): partial(_odczyt, handler, lambda h: lista_repozytoriow(h.usluga, _parametr(h, "refresh") == "1")),
        ("GET", "/api/repositories/detail"): partial(_odczyt, handler, lambda h: szczegoly_repozytorium(h.usluga, _parametr(h, "id", "") or "", _parametr(h, "refresh") == "1")),
    }
