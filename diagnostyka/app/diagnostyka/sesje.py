"""Sesje Claude Code i agentów: procesy z tabeli procesów oraz katalogi sesji /danaco/sesje."""

import json
import re
import time
from datetime import datetime, timezone
from typing import Any

from .kontekst import Kontekst, bezpiecznie, iso, zaokraglij
from .procesy import Proces, do_slownika, zmienne_procesu

WZOR_WERSJI = re.compile(r"/(?:ccd-cli|claude-code)/(\d+(?:\.\d+)+)")
WZOR_IDENTYFIKATORA = re.compile(r"--resume[= ]([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
AKTYWNA_DO_S = 1800
NIEZNANA_UZNAWANA_ZA_AKTYWNA_DO_S = 3600
ODSWIEZANIE_KATALOGU_S = 30
MIN_CPU_AKTYWNEJ_PROC = 0.5
MAKS_ROZBIEZNOSC_STARTU_S = 180


class StanSesji:
    def __init__(self) -> None:
        self.pobrano = 0.0
        self.rekordy: list[dict[str, Any]] = []


def _czas_sesji(tekst: Any) -> float | None:
    if not isinstance(tekst, str):
        return None
    try:
        return datetime.strptime(tekst.removesuffix(" UTC"), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def _rekordy(k: Kontekst) -> list[dict[str, Any]]:
    """Dane techniczne sesji z katalogów sesji (sesja.json), odświeżane najwyżej co 30 s."""
    stan = k.pamiec("sesje", StanSesji)
    teraz = time.monotonic()
    if stan.pobrano and teraz - stan.pobrano < ODSWIEZANIE_KATALOGU_S:
        return stan.rekordy
    rekordy = []
    try:
        konta = sorted(w for w in k.ustawienia.sesje.iterdir() if w.is_dir())
    except OSError:
        konta = []
    for konto in konta:
        try:
            katalogi = sorted(w for w in konto.iterdir() if w.is_dir())
        except OSError:
            continue
        for katalog in katalogi:
            try:
                dane = json.loads((katalog / "sesja.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                dane = {}
            if not isinstance(dane, dict):
                dane = {}
            rekordy.append({
                "konto": konto.name,
                "identyfikator": dane.get("session_id"),
                "nazwa": dane.get("nazwa"),
                "cwd": dane.get("cwd"),
                "aktywna": isinstance(dane.get("stan"), str) and dane["stan"].startswith("aktywna"),
                "ostatnia_aktywnosc": _czas_sesji(dane.get("ostatnia_aktywnosc")),
                "utworzono": _czas_sesji(dane.get("utworzono")),
            })
    stan.pobrano, stan.rekordy = teraz, rekordy
    return rekordy


def _rekord_procesu(k: Kontekst, p: Proces) -> dict[str, Any] | None:
    rekordy = _rekordy(k)
    dopasowanie = WZOR_IDENTYFIKATORA.search(" ".join(p.argv))
    if dopasowanie:
        return next((r for r in rekordy if r["identyfikator"] == dopasowanie.group(1)), None)
    nazwa = zmienne_procesu(k, p).get("CLAUDE_CODE_SESSION_NAME")
    if nazwa:
        kandydaci = [r for r in rekordy if r["nazwa"] == nazwa and r["konto"] == p.uzytkownik and r["aktywna"]]
        if kandydaci:
            return max(kandydaci, key=lambda r: r["ostatnia_aktywnosc"] or 0.0)
    zalozone = [
        r for r in rekordy
        if r["konto"] == p.uzytkownik and r["utworzono"] is not None and 0 <= r["utworzono"] - p.start_s <= MAKS_ROZBIEZNOSC_STARTU_S
        and (r["cwd"] is None or r["cwd"] == p.cwd)
    ]
    return min(zalozone, key=lambda r: r["utworzono"] - p.start_s) if zalozone else None


def czy_aktywna(k: Kontekst, p: Proces) -> bool:
    """Czy w sesji Claude Code ostatnio trwała praca: wg sesja.json, a bez niego wg wieku i użycia procesora."""
    rekord = _rekord_procesu(k, p)
    teraz = k.teraz_unix()
    if rekord is not None and rekord["ostatnia_aktywnosc"] is not None:
        return rekord["aktywna"] and teraz - rekord["ostatnia_aktywnosc"] < AKTYWNA_DO_S
    if teraz - p.start_s < NIEZNANA_UZNAWANA_ZA_AKTYWNA_DO_S:
        return True
    return p.cpu_10min is None or p.cpu_10min > MIN_CPU_AKTYWNEJ_PROC


def _potomkowie(korzen: Proces, dzieci: dict[int, list[Proces]]) -> list[Proces]:
    wynik: list[Proces] = []
    do_przejrzenia = list(dzieci.get(korzen.pid, []))
    while do_przejrzenia and len(wynik) < 5000:
        biezacy = do_przejrzenia.pop()
        wynik.append(biezacy)
        do_przejrzenia.extend(dzieci.get(biezacy.pid, []))
    return wynik


def _rodzaj(p: Proces, po_pid: dict[int, Proces]) -> str:
    if p.uzytkownik == "danaco-nexus" or "danaco-nexus" in p.cgroup:
        return "nexus"
    biezacy = po_pid.get(p.ppid)
    for _ in range(64):
        if biezacy is None or biezacy.pid <= 1:
            return "sesja"
        if biezacy.claude:
            return "podagent"
        biezacy = po_pid.get(biezacy.ppid)
    return "sesja"


def _claude(k: Kontekst) -> list[dict[str, Any]]:
    tabela: list[Proces] = k.tabela_procesow
    po_pid = {p.pid: p for p in tabela}
    dzieci: dict[int, list[Proces]] = {}
    for p in tabela:
        dzieci.setdefault(p.ppid, []).append(p)
    wynik = []
    for p in tabela:
        if not p.claude or p.stan == "Z":
            continue
        potomkowie = _potomkowie(p, dzieci)
        rekord = _rekord_procesu(k, p)
        wersja = WZOR_WERSJI.search(" ".join(p.argv))
        nazwa = (rekord or {}).get("nazwa") or zmienne_procesu(k, p).get("CLAUDE_CODE_SESSION_NAME")
        cpu = [x.cpu_proc for x in (p, *potomkowie) if x.cpu_proc is not None]
        opis = do_slownika(k, p, po_pid)
        wynik.append({
            **{pole: opis[pole] for pole in ("pid", "start", "akcje", "blokada", "skutek", "ryzyko")},
            "konto": p.uzytkownik,
            "nazwa": nazwa,
            "katalog_roboczy": p.cwd,
            "od": iso(p.start_s),
            "pamiec_b": sum(x.pss_b for x in (p, *potomkowie)),
            "cpu_proc": zaokraglij(sum(cpu)) if cpu else None,
            "wersja": wersja.group(1) if wersja else None,
            "podprocesy": len(potomkowie),
            "rodzaj": _rodzaj(p, po_pid),
            "ostatnia_aktywnosc": iso(rekord["ostatnia_aktywnosc"]) if rekord else None,
        })
    wynik.sort(key=lambda s: (s["od"] or "", s["pid"]))
    return wynik


def liczba_sesji(k: Kontekst) -> int:
    """Ile jest sesji Claude Code (bez podagentów i agentów Nexusa) w tabeli procesów z kontekstu."""
    po_pid = {p.pid: p for p in k.tabela_procesow}
    return sum(1 for p in k.tabela_procesow if p.claude and p.stan != "Z" and _rodzaj(p, po_pid) == "sesja")


def _katalogi(k: Kontekst) -> list[dict[str, Any]]:
    po_koncie: dict[str, dict[str, Any]] = {}
    for rekord in _rekordy(k):
        wpis = po_koncie.setdefault(rekord["konto"], {"konto": rekord["konto"], "aktywne": 0, "razem": 0, "ostatnia_aktywnosc": None})
        wpis["razem"] += 1
        wpis["aktywne"] += 1 if rekord["aktywna"] else 0
        if rekord["ostatnia_aktywnosc"] and (wpis["ostatnia_aktywnosc"] or 0) < rekord["ostatnia_aktywnosc"]:
            wpis["ostatnia_aktywnosc"] = rekord["ostatnia_aktywnosc"]
    for wpis in po_koncie.values():
        wpis["ostatnia_aktywnosc"] = iso(wpis["ostatnia_aktywnosc"])
    return sorted(po_koncie.values(), key=lambda w: w["konto"])


def zbierz(k: Kontekst) -> dict[str, Any]:
    return {
        "claude": bezpiecznie("sesje.claude", "Nie udało się ustalić sesji Claude Code z listy procesów.", lambda: _claude(k), z_lista=True),
        "katalogi": bezpiecznie("sesje.katalogi", "Nie udało się odczytać katalogów sesji.", lambda: _katalogi(k), z_lista=True),
    }


def podlacz(k: Kontekst) -> None:
    """Ustawia w kontekście ocenę aktywności sesji używaną przy ocenie możliwości zakończenia procesu."""
    k.czy_sesja_aktywna = lambda proces: czy_aktywna(k, proces)

