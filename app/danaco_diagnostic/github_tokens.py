# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Uwierzytelnienia GitHub serwera: tokeny i klucze wdrożeniowe z katalogu sekretów oraz `gh` konta danaco-official — stan i test ważności.

Odczyt `tokeny-github` (przez `odczyty_zarzadzania`, więc także dla drugiego serwera) zwraca wyłącznie: nazwę wpisu, ścieżkę pliku,
rodzaj (token klasyczny, drobnoziarnisty, aplikacji, OAuth `gh`, klucz SSH), czas zmiany pliku i — z `{"test": true}` — wynik testu:
ważny albo nie, login konta, zakresy i datę wygaśnięcia z nagłówków GitHuba. Wartości tokenów i kluczy nie trafiają do odpowiedzi,
dziennika ani argumentów procesów: token idzie tylko w nagłówku żądania HTTPS, klucz SSH ssh czyta sam z pliku.
Odnowienie tokenu robi się poza panelem (GitHub, `gh auth refresh` w terminalu), bo panel nie przechowuje sekretów GitHuba.
"""

from __future__ import annotations

import concurrent.futures
import glob
import http.client
import json
import os
import pwd
import re
import socket
import ssl
import subprocess
import time
from pathlib import Path
from typing import Any

from .context import SRODOWISKO_POLECEN, Kontekst, iso
from .authentication import BladAkcji

KATALOG_SEKRETOW = Path("/etc/danaco/secrets")
# Wpisy GitHuba z wykazu sekretów (key-indeks): pliki env interfejsu, tokeny potoku i runnerów, klucze i tokeny agentów repozytoriów.
WZORCE = (
    "api/github*.env", "servers/*github*", "servers/danaco-agent-*",
    "danaco-nexus-2.0/pipeline/secrets/github-*.token", "danaco-nexus-2.0/runners/secrets/github-*.token",
)
# Klucze SSH do serwerów (nie do GitHuba) leżą w tym samym katalogu `servers/` — test logowania do GitHuba dałby fałszywy błąd.
KLUCZE_SERWEROW = frozenset({
    "danaco-official-danaco-server-danaco-nexus", "danaco-official-danaco-nexus-danaco-server", "danaco-agent-danaco-nexus", "danaco-agent-danaco-server",
    "danaco-agent-danaco-vm-remote", "e-kancelaria-monitor-danaco-server",
})
MAKS_WPISOW = 80
MAKS_PLIK_B = 64 * 1024
LIMIT_HTTP_S = 10.0
LIMIT_SSH_S = 15.0
WZOR_TOKENU = re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gho_[A-Za-z0-9]{20,}|ghs_[A-Za-z0-9]{20,}|ghu_[A-Za-z0-9]{20,})\b")
WZOR_ZMIENNEJ = re.compile(r"^\s*(?:export\s+)?(GH_TOKEN|GITHUB_TOKEN|GH_ENTERPRISE_TOKEN|GITHUB_PAT|TOKEN)\s*=\s*['\"]?([^'\"\s#]+)", re.M)
WZOR_OAUTH_GH = re.compile(r"^\s*oauth_token:\s*['\"]?([^'\"\s]+)", re.M)
RODZAJE = {
    "ghp_": "token klasyczny", "github_pat_": "token drobnoziarnisty", "gho_": "token OAuth", "ghs_": "token aplikacji (instalacja)", "ghu_": "token użytkownika aplikacji",
}


def _rodzaj_tokenu(token: str) -> str:
    return next((opis for przedrostek, opis in RODZAJE.items() if token.startswith(przedrostek)), "token")


def _czytaj(sciezka: Path) -> str | None:
    try:
        if not sciezka.is_file() or sciezka.stat().st_size > MAKS_PLIK_B:
            return None
        return sciezka.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _sekret(tresc: str) -> tuple[str, str] | None:
    """(rodzaj, wartość) z treści pliku: klucz prywatny SSH, oauth_token z hosts.yml gh, zmienna z tokenem albo sam token."""
    if "PRIVATE KEY-----" in tresc:
        return "klucz SSH", ""
    if (m := WZOR_OAUTH_GH.search(tresc)) is not None:
        return "token OAuth gh", m.group(1)
    if (m := WZOR_ZMIENNEJ.search(tresc)) is not None and len(m.group(2)) >= 20:
        return _rodzaj_tokenu(m.group(2)), m.group(2)
    if (m := WZOR_TOKENU.search(tresc)) is not None:
        return _rodzaj_tokenu(m.group(1)), m.group(1)
    return None


def _pliki(katalog: Path, dom_wlasciciela: Path | None) -> list[Path]:
    wynik: list[Path] = []
    for wzorzec in WZORCE:
        for sciezka in sorted(glob.glob(str(katalog / wzorzec))):
            p = Path(sciezka)
            if p.name in KLUCZE_SERWEROW or "diagnostic" in p.name:
                continue
            if p.is_dir():
                wynik += sorted(x for x in p.iterdir() if x.is_file() and not x.name.endswith(".pub"))[:10]
            elif p.is_file():
                wynik.append(p)
    if dom_wlasciciela is not None:
        wynik.append(dom_wlasciciela / ".config" / "gh" / "hosts.yml")
    return list(dict.fromkeys(wynik))[:MAKS_WPISOW]


def _naglowki(odpowiedz: http.client.HTTPResponse) -> dict[str, str]:
    return {k.lower(): v for k, v in odpowiedz.getheaders()}


def test_tokenu(token: str) -> dict[str, Any]:
    """GET /rate_limit (działa dla każdego ważnego tokenu, także aplikacji), potem /user dla loginu; token tylko w nagłówku."""
    def zadanie(sciezka: str) -> tuple[int, dict[str, str], Any]:
        polaczenie = http.client.HTTPSConnection("api.github.com", timeout=LIMIT_HTTP_S, context=ssl.create_default_context())
        try:
            polaczenie.request("GET", sciezka, headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "danaco-diagnostic"})
            odp = polaczenie.getresponse()
            tresc = odp.read(MAKS_PLIK_B)
            try:
                dane = json.loads(tresc)
            except ValueError:
                dane = None
            return odp.status, _naglowki(odp), dane
        finally:
            polaczenie.close()
    try:
        kod, naglowki, _ = zadanie("/rate_limit")
    except (OSError, http.client.HTTPException, socket.timeout) as blad:
        return {"stan": "blad", "opis": f"GitHub nie odpowiada: {blad.__class__.__name__}"}
    if kod == 401:
        return {"stan": "niewazny", "opis": "GitHub odrzucił token (401): wygasł albo został unieważniony."}
    if kod != 200:
        return {"stan": "blad", "opis": f"GitHub zwrócił HTTP {kod}."}
    wynik: dict[str, Any] = {
        "stan": "wazny", "opis": "Token ważny.", "zakresy": naglowki.get("x-oauth-scopes") or None,
        "wygasa": naglowki.get("github-authentication-token-expiration") or None,
        "limit_pozostalo": naglowki.get("x-ratelimit-remaining"),
    }
    try:
        kod_u, _, dane = zadanie("/user")
        if kod_u == 200 and isinstance(dane, dict):
            wynik["login"] = dane.get("login")
    except (OSError, http.client.HTTPException, socket.timeout):
        pass
    return wynik


def test_klucza(sciezka: Path, katalog_stanu: Path) -> dict[str, Any]:
    """`ssh -T git@github.com` z tym kluczem; GitHub odpowiada „successfully authenticated” (kod 1) dla klucza wdrożeniowego i konta."""
    znane = katalog_stanu / "github-known-hosts"
    polecenie = ["ssh", "-i", str(sciezka), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
                 "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={znane}", "-F", "/dev/null", "-T", "git@github.com"]
    try:
        wynik = subprocess.run(polecenie, capture_output=True, timeout=LIMIT_SSH_S, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False)
    except subprocess.TimeoutExpired:
        return {"stan": "blad", "opis": "GitHub nie odpowiedział na czas (SSH)."}
    except OSError as blad:
        return {"stan": "blad", "opis": f"Nie udało się uruchomić ssh: {blad.strerror or blad}"}
    tekst = wynik.stderr.decode("utf-8", "replace")
    if "successfully authenticated" in tekst:
        m = re.search(r"Hi ([^!]+)!", tekst)
        return {"stan": "wazny", "opis": "Klucz przyjęty przez GitHub.", "login": m.group(1) if m else None}
    if "Permission denied" in tekst:
        return {"stan": "niewazny", "opis": "GitHub odrzucił klucz (Permission denied): klucz usunięty z repozytorium albo konta."}
    return {"stan": "blad", "opis": (next((w.strip() for w in tekst.splitlines() if w.strip()), "") or f"kod {wynik.returncode}")[:200]}


def _dom_wlasciciela() -> Path | None:
    try:
        return Path(pwd.getpwnam("danaco-official").pw_dir)
    except KeyError:
        return None


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None, katalog: Path = KATALOG_SEKRETOW, dom_wlasciciela: Path | None = None) -> dict[str, Any]:
    parametry = parametry or {}
    if set(parametry) - {"test"} or not isinstance(parametry.get("test", False), bool):
        raise BladAkcji("zle-zadanie", "Odczyt tokenów GitHub przyjmuje tylko parametr test (prawda albo fałsz).")
    test = parametry.get("test", False)
    wpisy: list[tuple[dict[str, Any], tuple[str, str] | None, Path]] = []
    for sciezka in _pliki(katalog, dom_wlasciciela if dom_wlasciciela is not None else _dom_wlasciciela()):
        tresc = _czytaj(sciezka)
        sekret = _sekret(tresc) if tresc is not None else None
        if sekret is None:
            continue
        try:
            zmieniono = iso(sciezka.stat().st_mtime)
        except OSError:
            zmieniono = None
        nazwa = sciezka.parent.name + "/" + sciezka.name if sciezka.parent != katalog / "api" and sciezka.parent.name != "secrets" else sciezka.name
        wpisy.append(({"nazwa": nazwa, "sciezka": str(sciezka), "rodzaj": sekret[0], "zmieniono": zmieniono, "test": None}, sekret, sciezka))

    def sprawdz(wpis: tuple[dict[str, Any], tuple[str, str] | None, Path]) -> dict[str, Any]:
        opis, sekret, sciezka = wpis
        if test and sekret is not None:
            opis["test"] = test_klucza(sciezka, k.ustawienia.katalog_stanu) if sekret[0] == "klucz SSH" else test_tokenu(sekret[1])
        return opis
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pula:
        lista = list(pula.map(sprawdz, wpisy))
    return {"serwer": k.ustawienia.serwer, "sprawdzono": iso(time.time()) if test else None, "tokeny": lista,
            "podsumowanie": {"razem": len(lista), "wazne": sum(1 for w in lista if (w["test"] or {}).get("stan") == "wazny"),
                             "niewazne": sum(1 for w in lista if (w["test"] or {}).get("stan") == "niewazny")}}


def bez_sekretow(tekst: str) -> bool:
    """Do testów: czy w tekście nie ma niczego, co wygląda na token GitHuba albo klucz prywatny."""
    return WZOR_TOKENU.search(tekst) is None and "PRIVATE KEY" not in tekst and os.sep is not None
