# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Projekty serwera: katalog `/<serwer>/danaco-projects/<projekt>` czytany jako całość — wersja produkcji, rejestr wydań, kandydaci ze stagingu,
adres produkcji, repozytorium GitHub, usługi systemd, ostatnie wydanie oraz agenci i sesje pracujące nad projektem.

Układ katalogów (standard Danaco, regulamin 12.2.1, rozpoznany na dysku obu serwerów; moduł toleruje odstępstwa):
  `README.md`, `repository/` albo `repositories/<repo>/` (klon git), `environments/<etap>/` z `current` → `releases/<data>-<skrót>` i plikiem `RELEASE`,
  `environments/rollback/releases.tsv` (rejestr), programy w etapie (`<etap>/<program>/current`, rejestr `rollback/<program>/releases.tsv`),
  program diagnostyczny (`environments/production/releases/rollback/wydania.json`, staging `staging/ostatni-test`),
  konta (`danaco-official/` — katalog stanu Code CLI) i `build/`.
Odczyty (`projekty-lista`, `projekt-szczegoly`) idą przez `odczyty_zarzadzania`: na tym serwerze w procesie usługi, na drugim przez SSH, więc ten sam kod
opisuje `/danaco-server/danaco-projects` i `/danaco-nexus/danaco-projects`. Moduł niczego nie zmienia.
"""

from __future__ import annotations

import json
import os
import pwd
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import projects_runtime, releases
from .context import Kontekst, iso
from .authentication import BladAkcji

MAKS_README_B = 128 * 1024
MAKS_TEKST_README = 6000
MAKS_PROJEKTOW = 200
MAKS_WPISOW_REJESTRU = 40
MAKS_WYDAN_NA_LISCIE = 60
MAKS_PROGRAMOW = 40
WZOR_ID_PROJEKTU = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
WZOR_WYDANIA = re.compile(r"^(?:\d{4}-\d{2}-\d{2}|\d{8})|^[0-9a-f]{7,40}$|_nr-\d+$")
WZORY_WERSJI = (
    re.compile(r"^\d{4}-\d{2}-\d{2}[-_]([0-9a-f]{7,40})$"), re.compile(r"^\d{8}-(?:\d{6}-)?([0-9a-f]{7,40})$"), re.compile(r"^\d{4}-\d{2}-\d{2}_\d{4}_(nr-\d+)$"),
    re.compile(r"^([0-9a-f]{7,40})$"),
)
WZOR_REPO_GITHUB = re.compile(r"github\.com[:/]([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9._-]+?)(?:\.git)?/?\s*$")
WZOR_REPO_W_TEKSCIE = re.compile(r"\b(DanacoGroup)/([A-Za-z0-9][A-Za-z0-9._-]*[A-Za-z0-9])")
STAGING_PORT_PATTERN = re.compile(r"\bpor(?:t|cie)\s+(\d{4,5})", re.I)
STAGING_STAGES = ("staging",)
KATALOGI_PROJEKTU_POMOCNICZE = {"build", "environments", "repository", "repositories", "releases", "materials", "docs", "bazy-danych"}


# --- pliki --------------------------------------------------------------------------------------------------------------


def _tekst(sciezka: Path, maks: int = MAKS_README_B) -> str | None:
    try:
        with sciezka.open("rb") as plik:
            return plik.read(maks).decode("utf-8", errors="replace")
    except OSError:
        return None


def _dowiazanie(sciezka: Path) -> str | None:
    try:
        return os.readlink(sciezka) if sciezka.is_symlink() else None
    except OSError:
        return None


def _mtime(sciezka: Path) -> float | None:
    try:
        return sciezka.stat().st_mtime
    except OSError:
        return None


def _wlasciciel(sciezka: Path) -> dict[str, str | None]:
    try:
        st = sciezka.stat()
    except OSError:
        return {"user": None, "group": None}
    try:
        uzytkownik = pwd.getpwuid(st.st_uid).pw_name
    except KeyError:
        uzytkownik = str(st.st_uid)
    try:
        import grp
        grupa = grp.getgrgid(st.st_gid).gr_name
    except (KeyError, ImportError):
        grupa = str(st.st_gid)
    return {"user": uzytkownik, "group": grupa}


def _sekcja(tekst: str, nazwa: str) -> str:
    """Treść sekcji `## nazwa` README do następnego nagłówka."""
    trafienie = re.search(rf"^## {re.escape(nazwa)}[^\n]*\n(.*?)(?=^## |\Z)", tekst, re.S | re.M)
    return trafienie.group(1).strip() if trafienie else ""


def opis_readme(tekst: str | None) -> dict[str, str | None]:
    """Tytuł (po „ — ” w nagłówku), cel i „Kto korzysta” z README projektu."""
    if not tekst:
        return {"title": None, "purpose": None, "users": None}
    naglowek = next((w for w in tekst.splitlines() if w.startswith("# ")), "")
    tytul = naglowek.split(" — ", 1)[1].strip() if " — " in naglowek else naglowek.removeprefix("# ").strip()
    cel = " ".join(_sekcja(tekst, "Cel").split())
    kto = " ".join(_sekcja(tekst, "Kto korzysta").split())
    return {"title": tytul or None, "purpose": cel[:600] or None, "users": kto[:300] or None}


# --- wersje i wydania -------------------------------------------------------------------------------------------------------


def etykieta_wersji(nazwa: str) -> str:
    """Skrót commita albo numer wydania z nazwy katalogu wydania (`2026-10-14-ac7a8784` → `ac7a8784`, `…_nr-18` → `nr-18`)."""
    for wzor in WZORY_WERSJI:
        trafienie = wzor.match(nazwa)
        if trafienie:
            return trafienie.group(1)[:12]
    return nazwa[:40]


def odczytaj_release(katalog: Path) -> dict[str, str]:
    """Pola pliku `RELEASE` wydania (`klucz=wartość`): project, release, commit, ref, built, server."""
    tekst = _tekst(katalog / "RELEASE", 8192)
    wynik: dict[str, str] = {}
    for wiersz in (tekst or "").splitlines():
        if "=" in wiersz:
            klucz, wartosc = wiersz.split("=", 1)
            wynik[klucz.strip()] = wartosc.strip()[:200]
    return wynik


def wydanie_z_dowiazania(katalog_etapu: Path, program: str | None) -> dict[str, Any] | None:
    """Wydanie wskazane przez `current` (dowiązanie do `releases/<wydanie>`): nazwa, wersja, commit, czas zbudowania."""
    cel = _dowiazanie(katalog_etapu / "current")
    if cel is None:
        return None
    nazwa = Path(cel).name
    wlasciwosci = odczytaj_release((katalog_etapu / "current").resolve())
    czas = wlasciwosci.get("built") or iso(_mtime(katalog_etapu / "current"))
    return {"program": program, "release": nazwa, "version": etykieta_wersji(nazwa), "commit": wlasciwosci.get("commit"), "built": czas, "ref": wlasciwosci.get("ref")}


def programy_etapu(katalog_etapu: Path) -> list[dict[str, Any]]:
    """Wydania działające w etapie: `current` w korzeniu etapu (jedna aplikacja) i w podkatalogach (`<etap>/<program>/current`, np. elementy Nexusa)."""
    wynik: list[dict[str, Any]] = []
    glowne = wydanie_z_dowiazania(katalog_etapu, None)
    if glowne is not None:
        wynik.append(glowne)
    try:
        dzieci = sorted(p for p in katalog_etapu.iterdir() if p.is_dir() and not p.is_symlink() and p.name not in ("releases", "data", "databases", "logs", "config", "bin", "backups"))
    except OSError:
        dzieci = []
    for dziecko in dzieci[:MAKS_PROGRAMOW]:
        wpis = wydanie_z_dowiazania(dziecko, dziecko.name)
        if wpis is not None:
            wynik.append(wpis)
    return wynik


def rejestr_tsv(sciezka: Path, program: str | None) -> list[dict[str, Any]]:
    """Rejestr wydań `releases.tsv` (czas UTC, etap, wydanie, commit, wynik, poprzednie)."""
    tekst = _tekst(sciezka, 512 * 1024)
    wynik = []
    for wiersz in (tekst or "").splitlines():
        if not wiersz.strip() or wiersz.startswith("#"):
            continue
        pola = wiersz.split("\t")
        if len(pola) < 5:
            continue
        poprzednie = pola[5] if len(pola) > 5 and pola[5] not in ("", "-") else None
        wynik.append({"time": pola[0], "stage": pola[1], "release": pola[2], "version": etykieta_wersji(pola[2]), "commit": pola[3] or None, "result": pola[4],
                      "previous": poprzednie, "program": program, "kind": "rollback" if poprzednie else "release", "until": None})
    return wynik


def _wpisy_json(sciezka: Path) -> list[dict[str, Any]]:
    try:
        dane = json.loads(sciezka.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [w for w in dane if isinstance(w, dict) and isinstance(w.get("wersja"), str)] if isinstance(dane, list) else []


def rejestr_diagnostyczny(korzen: Path) -> list[dict[str, Any]]:
    """Rejestr wydań programu diagnostycznego (`releases/rollback/wydania.json`): okresy na produkcji, cofnięcia i nieudane testy stagingu."""
    wynik = []
    for wpis in _wpisy_json(korzen / "environments" / "production" / "releases" / "rollback" / "wydania.json"):
        na_produkcji = bool(wpis.get("produkcja_od"))
        test = wpis.get("test")
        if wpis.get("gotowa"):
            wynik.append({"time": wpis.get("czas"), "stage": "staging", "release": wpis["wersja"], "version": wpis["wersja"][:12], "commit": wpis.get("commit"), "result": "ready",
                          "previous": None, "program": None, "kind": "candidate", "until": None})
            continue
        wynik.append({
            "time": wpis.get("produkcja_od") or wpis.get("czas"), "stage": "production" if na_produkcji else "staging", "release": wpis["wersja"], "version": wpis["wersja"][:12],
            "commit": wpis.get("commit"), "result": "ok" if na_produkcji or test == "ok" else "failed" if test == "nieudany" else str(test or "unknown"),
            "previous": wpis.get("cofniecie_z"), "program": None, "kind": "rollback" if wpis.get("cofniecie_z") else "release", "until": wpis.get("produkcja_do"),
        })
    return wynik


def zbierz_rejestr(korzen: Path) -> tuple[list[dict[str, Any]], str | None]:
    """Rejestr wydań projektu (od najstarszego) i ścieżka źródła: `wydania.json`, `environments/rollback/releases.tsv` albo rejestry programów."""
    json_diagnostyczny = korzen / "environments" / "production" / "releases" / "rollback" / "wydania.json"
    if json_diagnostyczny.is_file():
        return sorted(rejestr_diagnostyczny(korzen), key=lambda w: w["time"] or ""), str(json_diagnostyczny)
    rollback = korzen / "environments" / "rollback"
    wpisy: list[dict[str, Any]] = []
    zrodla: list[str] = []
    glowny = rollback / "releases.tsv"
    if glowny.is_file():
        wpisy += rejestr_tsv(glowny, None)
        zrodla.append(str(glowny))
    try:
        podkatalogi = sorted(p for p in rollback.iterdir() if p.is_dir())
    except OSError:
        podkatalogi = []
    for podkatalog in podkatalogi[:MAKS_PROGRAMOW]:
        plik = podkatalog / "releases.tsv"
        if plik.is_file():
            wpisy += rejestr_tsv(plik, podkatalog.name)
            zrodla.append(str(plik))
    wpisy.sort(key=lambda w: w["time"] or "")
    return wpisy, "; ".join(zrodla) if zrodla else None


def katalogi_wydan(korzen: Path, etap: str) -> list[dict[str, Any]]:
    """Katalogi wydań etapu: `environments/<etap>/releases/<wydanie>` (także z podziałem na programy) oraz `releases/` projektu."""
    zrodla = [korzen / "environments" / etap / "releases"]
    if etap == "production":
        zrodla.append(korzen / "releases")
    wynik: list[dict[str, Any]] = []
    widziane: set[str] = set()
    for zrodlo in zrodla:
        try:
            wpisy = sorted(p for p in zrodlo.iterdir() if p.is_dir() and not p.is_symlink() and p.name != "rollback")
        except OSError:
            continue
        for wpis in wpisy:
            if WZOR_WYDANIA.search(wpis.name):
                kandydaci = [(None, wpis)]
            else:
                try:
                    kandydaci = [(wpis.name, d) for d in sorted(wpis.iterdir()) if d.is_dir() and not d.is_symlink() and WZOR_WYDANIA.search(d.name)]
                except OSError:
                    kandydaci = []
            for program, katalog in kandydaci:
                klucz = str(katalog)
                if klucz in widziane:
                    continue
                widziane.add(klucz)
                wlasciwosci = odczytaj_release(katalog)
                wynik.append({"release": katalog.name, "version": etykieta_wersji(katalog.name), "program": program, "stage": etap, "commit": wlasciwosci.get("commit"),
                              "built": wlasciwosci.get("built"), "modified": iso(_mtime(katalog))})
    wynik.sort(key=lambda w: w["modified"] or "", reverse=True)
    return wynik[:MAKS_WYDAN_NA_LISCIE]


# --- repozytoria projektu ---------------------------------------------------------------------------------------------------


def _git_dir(katalog: Path) -> Path | None:
    kropka = katalog / ".git"
    if kropka.is_dir():
        return kropka
    tekst = _tekst(kropka, 1024) if kropka.is_file() else None
    if tekst and tekst.startswith("gitdir:"):
        cel = Path(tekst.split(":", 1)[1].strip())
        return cel if cel.is_absolute() else (katalog / cel).resolve()
    return None


def repozytorium_z_konfiguracji(katalog: Path) -> dict[str, Any] | None:
    """Klon git w katalogu: adres `origin` i repozytorium GitHub z `.git/config` oraz gałąź z `HEAD`, bez uruchamiania gita."""
    git = _git_dir(katalog)
    if git is None:
        return None
    konfiguracja = _tekst(git / "config", 64 * 1024) or ""
    origin = None
    zaczyna = False
    for wiersz in konfiguracja.splitlines():
        sekcja = re.match(r'\s*\[(.+)\]\s*$', wiersz)
        if sekcja:
            zaczyna = sekcja.group(1).replace(" ", "") == 'remote"origin"'
            continue
        if zaczyna and re.match(r"\s*url\s*=", wiersz):
            origin = wiersz.split("=", 1)[1].strip()
            break
    github = None
    if origin:
        trafienie = WZOR_REPO_GITHUB.search(origin)
        if trafienie:
            github = f"{trafienie.group(1)}/{trafienie.group(2)}"
    glowa = (_tekst(git / "HEAD", 256) or "").strip()
    galaz = glowa.removeprefix("ref: refs/heads/") if glowa.startswith("ref: refs/heads/") else None
    return {"path": str(katalog), "name": katalog.name, "origin": origin, "github": github, "branch": galaz}


def klony_projektu(korzen: Path) -> list[dict[str, Any]]:
    wynik = []
    kandydaci = [korzen / "repository"]
    try:
        kandydaci += sorted(p for p in (korzen / "repositories").iterdir() if p.is_dir() and p.name != "worktrees")
    except OSError:
        pass
    for katalog in kandydaci:
        wpis = repozytorium_z_konfiguracji(katalog)
        if wpis is not None:
            wynik.append(wpis)
    return wynik


def repozytorium_github(klony: list[dict[str, Any]], readme: str | None, nazwa: str) -> dict[str, Any]:
    """Repozytorium GitHub projektu: `origin` klonu, potem wzmianka `DanacoGroup/<repo>` w README, inaczej nazwa projektu (do potwierdzenia listą GitHuba)."""
    for klon in klony:
        if klon["github"]:
            return {"repo": klon["github"], "source": "origin"}
    trafienie = WZOR_REPO_W_TEKSCIE.search(readme or "")
    if trafienie:
        return {"repo": f"{trafienie.group(1)}/{trafienie.group(2)}", "source": "readme"}
    return {"repo": None, "source": None, "guess": f"DanacoGroup/{nazwa}"}


# --- konta ----------------------------------------------------------------------------------------------------------------


def konta_projektu(korzen: Path) -> list[dict[str, Any]]:
    """Konta z własnym katalogiem w projekcie (`danaco-official/`): katalog stanu Code CLI, liczba transkryptów sesji."""
    wynik = []
    try:
        wpisy = sorted(p for p in korzen.iterdir() if p.is_dir() and p.name not in KATALOGI_PROJEKTU_POMOCNICZE)
    except OSError:
        return wynik
    for katalog in wpisy:
        try:
            pwd.getpwnam(katalog.name)
        except KeyError:
            continue
        transkrypty = 0
        try:
            for podprojekt in (katalog / "projects").iterdir():
                transkrypty += sum(1 for p in podprojekt.glob("*.jsonl"))
        except OSError:
            pass
        wynik.append({"account": katalog.name, "path": str(katalog), "transcripts": transkrypty, "modified": iso(_mtime(katalog))})
    return wynik


# --- kandydaci --------------------------------------------------------------------------------------------------------------


def ostatni_test(korzen: Path) -> dict[str, Any] | None:
    """Wynik ostatniego testu stagingu programu diagnostycznego (`environments/staging/ostatni-test`): wersja, liczba udanych i nieudanych kroków."""
    katalog = korzen / "environments" / "staging" / "ostatni-test"
    dziennik = _tekst(katalog / "dziennik.txt", 256 * 1024)
    if dziennik is None:
        return None
    opis = _tekst(katalog / "README.md", 8192) or ""
    trafienie = releases.WZOR_WERSJI_TESTU.search(opis)
    wiersze = dziennik.splitlines()
    return {"version": trafienie.group(1)[:12] if trafienie else None, "passed": sum(1 for w in wiersze if w.startswith("OK")), "failed": sum(1 for w in wiersze if w.startswith("BŁĄD")),
            "time": iso(_mtime(katalog / "dziennik.txt"))}


def _staging_port(korzen: Path) -> int | None:
    tekst = _tekst(korzen / "environments" / "staging" / "README.md", 8192) or ""
    trafienie = STAGING_PORT_PATTERN.search(tekst)
    return int(trafienie.group(1)) if trafienie else None


def _kolejnosc(a: str | None, b: str | None) -> str:
    """Relacja wydania stagingu do produkcji po nazwie (nazwy zaczynają się datą): `same`, `newer`, `older`, `different`."""
    if not a or not b:
        return "unknown"
    if a == b:
        return "same"
    return "newer" if a > b else "older"


def kandydaci(korzen: Path, produkcja: list[dict[str, Any]], rejestr: list[dict[str, Any]], adresy: list[dict[str, Any]], uslugi_etapu: list[dict[str, Any]],
              nasluch: Any = None) -> list[dict[str, Any]]:
    """Kandydaci na produkcję ze stagingu: wydania wskazane przez `current` etapu staging, wynik ostatniego testu i nieudane próby z rejestru.

    Pola: `program`, `version`, `release`, `commit`, `status` (`ready`, `same-as-production`, `failed`, `tested`, `unknown`), `relation` do produkcji,
    `address` (staging: domena albo lokalny port) i `listening` (czy lokalny port odpowiada)."""
    nasluch = nasluch or projects_runtime.nasluchuje
    wynik: list[dict[str, Any]] = []
    staging_addresses = [a for a in adresy if a["stage"] == "staging"]
    produkcja_po_programie = {w["program"]: w for w in produkcja}
    for wpis in programy_etapu(korzen / "environments" / "staging"):
        prod = produkcja_po_programie.get(wpis["program"])
        relacja = _kolejnosc(wpis["release"], prod["release"] if prod else None)
        wynik.append({**{k: wpis[k] for k in ("program", "release", "version", "commit", "built")}, "status": "same-as-production" if relacja == "same" else "ready" if prod or relacja != "unknown" else "unknown",
                      "relation": relacja, "source": "current", "test": None})
    test = ostatni_test(korzen)
    if test is not None and test["version"]:
        prod_wersja = produkcja[0]["version"] if produkcja else None
        wynik.append({"program": None, "release": test["version"], "version": test["version"], "commit": None, "built": test["time"],
                      "status": "failed" if test["failed"] else ("same-as-production" if prod_wersja and prod_wersja.startswith(test["version"][:7]) else "ready"),
                      "relation": "same" if prod_wersja and prod_wersja.startswith(test["version"][:7]) else "newer", "source": "last-test", "test": test})
    if produkcja:
        czas_produkcji = max((w["built"] or "" for w in produkcja), default="")
    else:
        czas_produkcji = ""
    for wpis in rejestr:
        if wpis["stage"] in STAGING_STAGES and wpis["result"] in ("blad", "failed") and (wpis["time"] or "") > czas_produkcji and len(wynik) < 20:
            wynik.append({"program": wpis["program"], "release": wpis["release"], "version": wpis["version"], "commit": wpis["commit"], "built": wpis["time"], "status": "failed",
                          "relation": "newer", "source": "registry", "test": None})
    port_testu = _staging_port(korzen)
    adresy_lokalne = [a for a in staging_addresses if a["scope"] == "local" and a["source"] != "readme"]
    staging_services = [u for u in uslugi_etapu if u["stage"] == "staging"]
    for wpis in wynik:
        pasujace = staging_addresses
        if wpis["program"]:
            # Program wydawany osobno ma własną usługę stagingu: adres tylko z usługi, w której nazwie jest nazwa programu.
            programy = sorted({w["program"] for w in wynik if w["program"]}, key=len, reverse=True)
            porty = [p for u in staging_services if next((n for n in programy if n in u["unit"]), None) == wpis["program"] for p in u["ports"]]
            pasujace = [{"url": f"http://127.0.0.1:{port}"} for port in porty[:1]]
        wpis["address"] = pasujace[0]["url"] if pasujace else (f"http://127.0.0.1:{port_testu}" if port_testu and wpis["source"] == "last-test" else None)
        port = None
        if wpis["address"] and wpis["address"].startswith("http://127.0.0.1:"):
            port = int(wpis["address"].rsplit(":", 1)[1])
        wpis["listening"] = bool(nasluch(port)) if port else None
        wpis["ephemeral"] = bool(port_testu and wpis["address"] == f"http://127.0.0.1:{port_testu}" and not adresy_lokalne)
    return wynik


# --- jeden projekt ----------------------------------------------------------------------------------------------------------


def _podsumowanie_wersji(programy: list[dict[str, Any]]) -> str | None:
    if not programy:
        return None
    if len(programy) == 1 and programy[0]["program"] is None:
        return programy[0]["version"]
    return ", ".join((f"{p['program']} {p['version']}" if p["program"] else p["version"]) for p in programy)


def produkcja_projektu(korzen: Path, rejestr: list[dict[str, Any]], usluga_wersja: str | None) -> dict[str, Any]:
    programy = programy_etapu(korzen / "environments" / "production")
    zrodlo = "current" if programy else None
    if not programy:
        wpisy_prod = [w for w in rejestr if w["stage"] == "production" and w["kind"] != "candidate" and not w["until"] and w["result"] == "ok"]
        if wpisy_prod:
            ostatni = wpisy_prod[-1]
            programy = [{"program": None, "release": ostatni["release"], "version": ostatni["version"], "commit": ostatni["commit"], "built": ostatni["time"], "ref": None}]
            zrodlo = "registry"
    if not programy and usluga_wersja:
        programy = [{"program": None, "release": usluga_wersja, "version": usluga_wersja[:12], "commit": None, "built": None, "ref": None}]
        zrodlo = "service"
    od = None
    if programy:
        wpisy_czasu = [w["time"] for w in rejestr if w["stage"] == "production" and w["result"] == "ok" and w["release"] in {p["release"] for p in programy}]
        od = (max(wpisy_czasu) if wpisy_czasu else None) or max((p["built"] or "" for p in programy), default=None) or None
    return {"version": _podsumowanie_wersji(programy), "programs": programy, "since": od, "source": zrodlo}


def ostatnie_wydanie(rejestr: list[dict[str, Any]], wydania: list[dict[str, Any]], produkcja: dict[str, Any] | None = None) -> dict[str, Any] | None:
    produkcyjne = [w for w in rejestr if w["stage"] == "production" and w["kind"] != "candidate"]
    if produkcyjne:
        w = max(produkcyjne, key=lambda x: x["time"] or "")
        return {"version": w["version"], "time": w["time"], "result": w["result"], "kind": w["kind"], "program": w["program"], "source": "registry"}
    if produkcja and produkcja["programs"] and produkcja["source"] == "current":
        p = max(produkcja["programs"], key=lambda x: x["built"] or "")
        return {"version": p["version"], "time": p["built"], "result": None, "kind": "release", "program": p["program"], "source": "current"}
    if wydania:
        w = wydania[0]
        return {"version": w["version"], "time": w["modified"], "result": None, "kind": "release", "program": w["program"], "source": "directory"}
    return None


def rodzaj_ukladu(korzen: Path) -> str:
    """`diagnostic` (rejestr JSON i staging z testem), `standard` (etapy z `current`), `elements` (programy w etapach), `data-only` (tylko dane), `empty`."""
    if (korzen / "environments" / "production" / "releases" / "rollback" / "wydania.json").is_file():
        return "diagnostic"
    produkcja = programy_etapu(korzen / "environments" / "production")
    if produkcja and produkcja[0]["program"] is not None:
        return "elements"
    if produkcja:
        return "standard"
    return "data-only" if (korzen / "environments").is_dir() else "empty"


def _etapy(korzen: Path) -> list[str]:
    try:
        return sorted(p.name for p in (korzen / "environments").iterdir() if p.is_dir())
    except OSError:
        return []


def wersja_uslugi_poza_projektem(korzen: Path, serwer: str) -> str | None:
    """Program wydany poza projektem (np. `/<serwer>/danaco-services/<projekt>/app/VERSION`)."""
    # Drugi serwer może mieć jeszcze dawną nazwę pliku (WERSJA) do czasu wdrożenia tej wersji programu.
    for nazwa in ("VERSION", "WERSJA"):
        tekst = (_tekst(Path(f"/{serwer}/danaco-services/{korzen.name}/app/{nazwa}"), 128) or "").strip()
        if tekst:
            return tekst
    return None


def opisz_projekt(k: Kontekst, korzen: Path, kontekst_wspolny: dict[str, Any], szczegoly: bool) -> dict[str, Any]:
    """Opis jednego projektu (lista: bez rejestru, wydań i sesji w pełnej formie; szczegóły: wszystko)."""
    serwer = k.ustawienia.serwer
    nazwa = korzen.name
    tekst_readme = _tekst(korzen / "README.md")
    klony = klony_projektu(korzen)
    rejestr, zrodlo_rejestru = zbierz_rejestr(korzen)
    produkcja = produkcja_projektu(korzen, rejestr, wersja_uslugi_poza_projektem(korzen, serwer))
    jednostki = kontekst_wspolny["jednostki"].get(nazwa, [])
    uslugi = projects_runtime.uslugi_projektu(k, jednostki, kontekst_wspolny["teksty_jednostek"])
    porty_produkcji = sorted({p for u in uslugi if u["stage"] == "production" for p in u["ports"]})
    staging_ports = sorted({p for u in uslugi if u["stage"] == "staging" for p in u["ports"]})
    tekst_adresow = (tekst_readme or "")[:12000] + "\n" + (_tekst(korzen / "environments" / "production" / "README.md", 8192) or "")
    adresy = projects_runtime.adresy_projektu(nazwa, porty_produkcji, staging_ports, kontekst_wspolny["witryny"], tekst_adresow, serwer)
    port_testu = _staging_port(korzen)
    if port_testu and not any(a["url"] == f"http://127.0.0.1:{port_testu}" for a in adresy):
        # Próbna usługa stagingu (np. port z opisu stagingu) działa tylko w czasie testu, ale jej adres należy do adresów projektu.
        adresy.append({"url": f"http://127.0.0.1:{port_testu}", "stage": "staging", "source": "readme", "scope": "local", "server": serwer})
    wydania = katalogi_wydan(korzen, "production")
    kandydaci_projektu = kandydaci(korzen, produkcja["programs"], rejestr, adresy, uslugi)
    sesje = kontekst_wspolny["sesje"].get(nazwa, {"count": 0, "active": 0, "last_activity": None, "items": []})
    opis = opis_readme(tekst_readme)
    wynik: dict[str, Any] = {
        "id": nazwa, "server": serwer, "path": str(korzen), "title": opis["title"], "purpose": opis["purpose"], "users": opis["users"], "owner": _wlasciciel(korzen),
        "accounts": konta_projektu(korzen), "layout": {"kind": rodzaj_ukladu(korzen), "stages": _etapy(korzen), "repositories": [k_["path"] for k_ in klony],
                                                         "has_releases": bool(wydania)},
        "github": repozytorium_github(klony, tekst_readme, nazwa), "clones": klony, "production": produkcja, "last_release": ostatnie_wydanie(rejestr, wydania, produkcja),
        "release_count": len(wydania), "candidates": kandydaci_projektu, "address": projects_runtime.adres_produkcji(adresy), "addresses": adresy, "services": uslugi,
        "sessions": {"count": sesje["count"], "active": sesje["active"], "last_activity": sesje["last_activity"]},
        "registry_source": zrodlo_rejestru, "registry_count": len(rejestr),
    }
    if szczegoly:
        wynik["readme"] = (tekst_readme or "")[:MAKS_TEKST_README]
        wynik["registry"] = list(reversed(rejestr))[:MAKS_WPISOW_REJESTRU]
        wynik["releases"] = wydania
        wynik["sessions"] = sesje
        wynik["last_test"] = ostatni_test(korzen)
    return wynik


def katalog_projektow(k: Kontekst, korzen: Path | None = None) -> Path:
    return korzen if korzen is not None else Path(f"/{k.ustawienia.serwer}/danaco-projects")


def _wspolny(k: Kontekst, nazwy: list[str], sesje_wczytaj: Any) -> dict[str, Any]:
    teksty = projects_runtime.wczytaj_jednostki()
    sesje, blad_sesji = projects_runtime.sesje_wedlug_projektow(k, nazwy, sesje_wczytaj)
    return {"jednostki": projects_runtime.przypisz_jednostki(nazwy, teksty), "teksty_jednostek": teksty, "witryny": projects_runtime.witryny_caddy(k.ustawienia.strony.pliki_caddy),
            "sesje": sesje, "blad_sesji": blad_sesji}


def lista_nazw(katalog: Path) -> list[str]:
    try:
        return sorted(p.name for p in katalog.iterdir() if p.is_dir() and not p.is_symlink() and WZOR_ID_PROJEKTU.match(p.name))[:MAKS_PROJEKTOW]
    except OSError:
        return []


def read_list(k: Kontekst, parametry: dict[str, Any] | None, korzen: Path | None = None, sesje_wczytaj: Any = None) -> dict[str, Any]:
    """Odczyt `projekty-lista`: wszystkie projekty tego serwera (bez parametrów)."""
    if parametry:
        raise BladAkcji("zle-zadanie", "Lista projektów nie przyjmuje parametrów.")
    katalog = katalog_projektow(k, korzen)
    nazwy = lista_nazw(katalog)
    wspolny = _wspolny(k, nazwy, sesje_wczytaj)
    with ThreadPoolExecutor(max_workers=4) as pula:
        projekty = list(pula.map(lambda n: opisz_projekt(k, katalog / n, wspolny, False), nazwy))
    uwagi = [wspolny["blad_sesji"]] if wspolny["blad_sesji"] else []
    return {"server": k.ustawienia.serwer, "collected": iso(time.time()), "root": str(katalog), "exists": katalog.is_dir(), "projects": projekty, "notes": uwagi}


def read_detail(k: Kontekst, parametry: dict[str, Any] | None, korzen: Path | None = None, sesje_wczytaj: Any = None) -> dict[str, Any]:
    """Odczyt `projekt-szczegoly`: jeden projekt z rejestrem wydań, katalogami wydań, README i sesjami (parametr `id`)."""
    identyfikator = (parametry or {}).get("id")
    if not isinstance(identyfikator, str) or not WZOR_ID_PROJEKTU.match(identyfikator):
        raise BladAkcji("zle-zadanie", "Podaj poprawny identyfikator projektu (id).")
    katalog = katalog_projektow(k, korzen)
    if identyfikator not in lista_nazw(katalog):
        raise BladAkcji("nie-ma", f"Na serwerze {k.ustawienia.serwer} nie ma projektu {identyfikator}.")
    wspolny = _wspolny(k, lista_nazw(katalog), sesje_wczytaj)
    return {"server": k.ustawienia.serwer, "collected": iso(time.time()), "project": opisz_projekt(k, katalog / identyfikator, wspolny, True), "notes": [wspolny["blad_sesji"]] if wspolny["blad_sesji"] else []}
