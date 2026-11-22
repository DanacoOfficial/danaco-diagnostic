# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Repozytoria GitHub konta DanacoGroup: lista, ostatni commit, otwarte PR i stan CI — tylko odczyt, przez REST API z tokenem serwera.

Token (`GITHUB_TOKEN` albo `GH_TOKEN` z `/etc/danaco/secrets/api/github-server.env`) czyta wyłącznie ten moduł po stronie usługi i wysyła go tylko w nagłówku
`Authorization` żądania HTTPS do `api.github.com`; nie trafia do odpowiedzi API, dziennika ani komunikatów błędów. Transport jest wymienny (`transport`), więc
testy działają na mocku API GitHub bez sieci i bez tokenu. Wyniki są pamiętane `CZAS_PAMIECI_S`, a odświeżenie na żądanie nie częściej niż co `MIN_ODSWIEZENIE_S`.
DanacoGroup jest kontem użytkownika (nie organizacją), więc lista idzie z `GET /user/repos?affiliation=owner` i jest filtrowana po właścicielu.
"""

from __future__ import annotations

import http.client
import json
import re
import socket
import ssl
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .context import iso

SCIEZKI_TOKENU = (Path("/etc/danaco/secrets/api/github-server.env"), Path("/etc/danaco/secrets/api/github.env"))
WLASCICIEL = "DanacoGroup"
HOST_API = "api.github.com"
LIMIT_HTTP_S = 12.0
CZAS_PAMIECI_S = 120.0
MIN_ODSWIEZENIE_S = 15.0
MAKS_ODPOWIEDZ_B = 4 * 1024 * 1024
MAKS_REPOZYTORIOW = 200
MAKS_PR = 30
MAKS_PR_Z_CI = 10
MAKS_COMMITOW = 10
MAKS_PRZEBIEGOW = 8
WZOR_ZMIENNEJ = re.compile(r"^\s*(?:export\s+)?(?:GITHUB_TOKEN|GH_TOKEN)\s*=\s*['\"]?([^'\"\s#]+)", re.M)
WZOR_NAZWY_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")

Transport = Callable[[str, str, dict[str, str]], tuple[int, dict[str, str], Any]]


class BladGitHub(Exception):
    """Błąd dostępu do GitHuba z kodem (`brak-tokenu`, `token-niewazny`, `siec`, `limit`, `odpowiedz`) i komunikatem po polsku (bez tokenu)."""

    def __init__(self, kod: str, komunikat: str) -> None:
        super().__init__(komunikat)
        self.kod = kod
        self.komunikat = komunikat


def wczytaj_token(sciezki: tuple[Path, ...] = SCIEZKI_TOKENU) -> str | None:
    for sciezka in sciezki:
        try:
            tresc = sciezka.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        trafienie = WZOR_ZMIENNEJ.search(tresc)
        if trafienie and len(trafienie.group(1)) >= 20:
            return trafienie.group(1)
    return None


def transport_https(metoda: str, sciezka: str, naglowki: dict[str, str]) -> tuple[int, dict[str, str], Any]:
    polaczenie = http.client.HTTPSConnection(HOST_API, timeout=LIMIT_HTTP_S, context=ssl.create_default_context())
    try:
        polaczenie.request(metoda, sciezka, headers=naglowki)
        odpowiedz = polaczenie.getresponse()
        tresc = odpowiedz.read(MAKS_ODPOWIEDZ_B)
        try:
            dane = json.loads(tresc) if tresc else None
        except ValueError:
            dane = None
        return odpowiedz.status, {k.lower(): v for k, v in odpowiedz.getheaders()}, dane
    finally:
        polaczenie.close()


class KlientGitHub:
    """Klient tylko do odczytu z pamięcią podręczną; `token_loader` zwraca token (albo None), `transport` wykonuje żądanie."""

    def __init__(self, token_loader: Callable[[], str | None] = wczytaj_token, transport: Transport = transport_https, wlasciciel: str = WLASCICIEL,
                 zegar: Callable[[], float] = time.monotonic) -> None:
        self._token_loader = token_loader
        self._transport = transport
        self.wlasciciel = wlasciciel
        self._zegar = zegar
        self._blokada = threading.Lock()
        self._pamiec: dict[str, tuple[float, Any]] = {}
        self._ostatnie_odswiezenie = 0.0
        self.limit_pozostalo: str | None = None

    # --- żądania ---

    def _pobierz(self, sciezka: str) -> Any:
        token = self._token_loader()
        if not token:
            raise BladGitHub("brak-tokenu", "Usługa nie ma tokenu GitHub w sekretach serwera (api/github-server.env).")
        naglowki = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "danaco-diagnostic", "X-GitHub-Api-Version": "2022-11-28"}
        try:
            kod, odpowiedz_naglowki, dane = self._transport("GET", sciezka, naglowki)
        except (OSError, http.client.HTTPException, socket.timeout) as blad:
            raise BladGitHub("siec", f"GitHub nie odpowiada ({type(blad).__name__}).") from None
        self.limit_pozostalo = odpowiedz_naglowki.get("x-ratelimit-remaining", self.limit_pozostalo)
        if kod == 401:
            raise BladGitHub("token-niewazny", "GitHub odrzucił token serwera (401): wygasł albo został unieważniony.")
        if kod == 403 and odpowiedz_naglowki.get("x-ratelimit-remaining") == "0":
            raise BladGitHub("limit", "Wyczerpany limit zapytań do GitHuba; odczyt wznowi się po jego odnowieniu.")
        if kod == 403:
            raise BladGitHub("brak-uprawnienia", "Token serwera nie ma uprawnienia do tego zasobu GitHuba.")
        if kod == 404:
            raise BladGitHub("nie-ma", "GitHub nie ma takiego zasobu (albo token nie ma do niego dostępu).")
        if kod < 200 or kod >= 300:
            raise BladGitHub("odpowiedz", f"GitHub zwrócił HTTP {kod}.")
        return dane

    def _strony(self, sciezka: str, maks: int) -> list[dict[str, Any]]:
        wynik: list[dict[str, Any]] = []
        for numer in range(1, 6):
            separator = "&" if "?" in sciezka else "?"
            dane = self._pobierz(f"{sciezka}{separator}per_page=100&page={numer}")
            if not isinstance(dane, list):
                break
            wynik += [w for w in dane if isinstance(w, dict)]
            if len(dane) < 100 or len(wynik) >= maks:
                break
        return wynik[:maks]

    def _z_pamieci(self, klucz: str, wywolaj: Callable[[], Any], odswiez: bool) -> Any:
        teraz = self._zegar()
        with self._blokada:
            wpis = self._pamiec.get(klucz)
            if wpis is not None and teraz - wpis[0] < CZAS_PAMIECI_S and not (odswiez and teraz - wpis[0] >= MIN_ODSWIEZENIE_S):
                return wpis[1]
        wynik = wywolaj()
        with self._blokada:
            self._pamiec[klucz] = (self._zegar(), wynik)
        return wynik

    # --- dane ---

    def _commit(self, repo: str, galaz: str) -> dict[str, Any] | None:
        dane = self._pobierz(f"/repos/{repo}/commits/{galaz}")
        if not isinstance(dane, dict) or not isinstance(dane.get("sha"), str):
            return None
        commit = dane.get("commit") if isinstance(dane.get("commit"), dict) else {}
        autor = commit.get("author") if isinstance(commit.get("author"), dict) else {}
        return {"sha": dane["sha"], "subject": str(commit.get("message", "")).split("\n", 1)[0][:200], "author": autor.get("name"), "time": autor.get("date"), "url": dane.get("html_url")}

    def _ci(self, repo: str, sha: str) -> dict[str, Any]:
        """Stan CI commita z przebiegów GitHub Actions dla jego skrótu i z łącznego statusu: `success`, `failure`, `pending`, `none`.

        Token drobnoziarnisty serwera nie ma uprawnienia `checks`, więc zamiast `check-runs` czytane są przebiegi Actions (`actions=read`) i statusy (`statuses=read`);
        brak uprawnienia do któregoś z nich nie jest błędem repozytorium — CI liczy się z tego, co dostępne."""
        przebiegi: list[dict[str, Any]] = []
        try:
            dane = self._pobierz(f"/repos/{repo}/actions/runs?head_sha={sha}&per_page=30")
            przebiegi = [r for r in (dane or {}).get("workflow_runs", []) if isinstance(r, dict)] if isinstance(dane, dict) else []
        except BladGitHub as blad:
            if blad.kod not in ("nie-ma", "brak-uprawnienia"):
                raise
        statusy: list[dict[str, Any]] = []
        try:
            dane = self._pobierz(f"/repos/{repo}/commits/{sha}/status")
            statusy = [s for s in (dane or {}).get("statuses", []) if isinstance(s, dict)] if isinstance(dane, dict) else []
        except BladGitHub as blad:
            if blad.kod not in ("nie-ma", "brak-uprawnienia"):
                raise
        niepowodzenia = [r for r in przebiegi if r.get("conclusion") in ("failure", "timed_out", "action_required", "startup_failure")]
        niepowodzenia_statusow = [s for s in statusy if s.get("state") in ("failure", "error")]
        w_toku = [r for r in przebiegi if r.get("status") != "completed"] + [s for s in statusy if s.get("state") == "pending"]
        if niepowodzenia or niepowodzenia_statusow:
            stan = "failure"
        elif w_toku:
            stan = "pending"
        elif przebiegi or statusy:
            stan = "success"
        else:
            stan = "none"
        return {"state": stan, "total": len(przebiegi) + len(statusy), "failed": len(niepowodzenia) + len(niepowodzenia_statusow), "pending": len(w_toku),
                "checks": [{"name": str(r.get("name"))[:80], "status": r.get("status"), "conclusion": r.get("conclusion"), "url": r.get("html_url")} for r in przebiegi[:12]]
                + [{"name": str(s.get("context"))[:80], "status": "completed" if s.get("state") != "pending" else "in_progress", "conclusion": s.get("state"), "url": s.get("target_url")} for s in statusy[:12]]}

    def _pull_requesty(self, repo: str) -> list[dict[str, Any]]:
        lista = self._pobierz(f"/repos/{repo}/pulls?state=open&per_page=100")
        wynik = []
        for pr in (lista if isinstance(lista, list) else [])[:MAKS_PR]:
            if not isinstance(pr, dict):
                continue
            glowa = pr.get("head") if isinstance(pr.get("head"), dict) else {}
            baza = pr.get("base") if isinstance(pr.get("base"), dict) else {}
            autor = pr.get("user") if isinstance(pr.get("user"), dict) else {}
            wynik.append({"number": pr.get("number"), "title": str(pr.get("title", ""))[:200], "author": autor.get("login"), "draft": bool(pr.get("draft")), "head": glowa.get("ref"),
                          "head_sha": glowa.get("sha"), "base": baza.get("ref"), "updated": pr.get("updated_at"), "url": pr.get("html_url"), "ci": None})
        return wynik

    def _przeglad(self, repo: dict[str, Any]) -> dict[str, Any]:
        nazwa = repo["name"]
        pelna = f"{self.wlasciciel}/{nazwa}"
        wpis: dict[str, Any] = {"name": nazwa, "full_name": pelna, "private": bool(repo.get("private")), "archived": bool(repo.get("archived")), "description": repo.get("description"),
                                "default_branch": repo.get("default_branch"), "pushed_at": repo.get("pushed_at"), "url": repo.get("html_url"), "language": repo.get("language"),
                                "last_commit": None, "open_prs": None, "ci": None, "error": None}
        galaz = repo.get("default_branch")
        try:
            if galaz:
                wpis["last_commit"] = self._commit(pelna, galaz)
                if wpis["last_commit"]:
                    wpis["ci"] = {k: v for k, v in self._ci(pelna, wpis["last_commit"]["sha"]).items() if k != "checks"}
            wpis["open_prs"] = len(self._pull_requesty(pelna))
        except BladGitHub as blad:
            wpis["error"] = blad.komunikat
        return wpis

    def lista(self, odswiez: bool = False) -> dict[str, Any]:
        """Repozytoria konta z ostatnim commitem, liczbą otwartych PR i stanem CI domyślnej gałęzi (równolegle, z pamięcią podręczną)."""
        def pobierz() -> dict[str, Any]:
            surowe = [r for r in self._strony("/user/repos?affiliation=owner&sort=pushed", MAKS_REPOZYTORIOW)
                      if isinstance(r.get("owner"), dict) and r["owner"].get("login") == self.wlasciciel and isinstance(r.get("name"), str) and WZOR_NAZWY_REPO.match(r["name"])]
            with ThreadPoolExecutor(max_workers=6) as pula:
                repozytoria = list(pula.map(self._przeglad, surowe))
            return {"repositories": sorted(repozytoria, key=lambda r: r["name"]), "collected": iso(time.time())}
        return self._z_pamieci("lista", pobierz, odswiez)

    def szczegoly(self, nazwa: str, odswiez: bool = False) -> dict[str, Any]:
        """Jedno repozytorium: dane z listy, otwarte PR ze stanem CI (do `MAKS_PR_Z_CI`), ostatnie commity domyślnej gałęzi i przebiegi Actions."""
        if not WZOR_NAZWY_REPO.match(nazwa):
            raise BladGitHub("odpowiedz", "Niepoprawna nazwa repozytorium.")

        def pobierz() -> dict[str, Any]:
            pelna = f"{self.wlasciciel}/{nazwa}"
            repo = self._pobierz(f"/repos/{pelna}")
            if not isinstance(repo, dict) or repo.get("name") != nazwa:
                raise BladGitHub("nie-ma", "GitHub nie ma takiego repozytorium.")
            wpis = self._przeglad(repo)
            wpis["pull_requests"] = self._pull_requesty(pelna)
            for pr in wpis["pull_requests"][:MAKS_PR_Z_CI]:
                if pr["head_sha"]:
                    try:
                        pr["ci"] = {k: v for k, v in self._ci(pelna, pr["head_sha"]).items() if k != "checks"}
                    except BladGitHub:
                        pr["ci"] = None
            wpis["ci_checks"] = self._ci(pelna, wpis["last_commit"]["sha"])["checks"] if wpis["last_commit"] else []
            galaz = wpis["default_branch"]
            commity = self._pobierz(f"/repos/{pelna}/commits?sha={galaz}&per_page={MAKS_COMMITOW}") if galaz else []
            wpis["commits"] = [{"sha": c.get("sha"), "subject": str(((c.get("commit") or {}).get("message", ""))).split("\n", 1)[0][:160], "author": ((c.get("commit") or {}).get("author") or {}).get("name"),
                                "time": ((c.get("commit") or {}).get("author") or {}).get("date")} for c in (commity if isinstance(commity, list) else []) if isinstance(c, dict)]
            try:
                przebiegi = self._pobierz(f"/repos/{pelna}/actions/runs?per_page={MAKS_PRZEBIEGOW}")
            except BladGitHub:
                przebiegi = None
            wpis["runs"] = [{"id": r.get("id"), "name": r.get("name"), "status": r.get("status"), "conclusion": r.get("conclusion"), "branch": r.get("head_branch"), "event": r.get("event"),
                             "time": r.get("created_at"), "url": r.get("html_url")} for r in ((przebiegi or {}).get("workflow_runs", []) if isinstance(przebiegi, dict) else []) if isinstance(r, dict)]
            return wpis
        return self._z_pamieci("repo:" + nazwa, pobierz, odswiez)
