# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Obszar „Agenci i konta modelu” (P5.c, nadzór): stały wgląd Danaco Official w podagentów, sesje miejsc i konta modelu serwera.
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Obszar „Agenci i konta modelu” (nadzór): stały wgląd Danaco Official w podagentów, sesje miejsc i konta modelu serwera.

Odczyt na żądanie (`zarzadzanie-odczyt agenci-modelu`), bez zmian na serwerze. Źródła:
- `<serwer>/danaco-cache/accounts/<konto>/agenci-w-tle/<sesja>/<nr>/agent.json` — stan podagenta (serwer MCP `danaco-agents`):
  typ, miejsce, model, konto systemowe, konto modelu, stan, start, koniec, tury, ostatni krok, PID;
- `…/<nr>/przebieg.jsonl` — strumień Code CLI: zużycie (tokeny, koszt, tury) z wierszy `result`, a dla trwającego przebiegu
  z wiadomości `assistant` po ostatnim `result` (bez treści; plik czytany strumieniowo, wynik w pamięci podręcznej po rozmiarze i czasie);
- `…/agenci-w-tle/dziennik.jsonl` — historia uruchomień i wznowień (bez tokenów);
- `/run/danaco-api-gateway/timeout-accounts.json` — pomiar zapasu kont w bramie API (plik 0644); z niego panel bierze też nazwy kont, bo magazyn
  tokenów bramy (`/etc/danaco/secrets/api-gateway/accounts/`, właściciel danaco-api-gateway 0700/0600) jest dla panelu nieczytelny i panel go nie otwiera;
- `/run/danaco-sessions/<zakres>` — znaczniki sesji miejsc (konto, miejsce, pochodzenie, odblokowanie);
- zakresy systemd `danaco-agent-*.scope` (`systemctl list-units`).
"""

import json
import os
import re
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .costs import sciezka_stanu_kont
from .context import SRODOWISKO_POLECEN, Kontekst, iso

# Magazyn tokenów bramy API: nieczytelny dla panelu, więc tylko informacyjny (panel go nie otwiera; nazwy kont idą ze stanu bramy).
KATALOG_TOKENOW = Path("/etc/danaco/secrets/api-gateway/accounts")
KATALOG_ZNACZNIKOW = Path("/run/danaco-sessions")
NAZWA_KATALOGU_AGENTOW = "agenci-w-tle"
NAZWA_DZIENNIKA = "dziennik.jsonl"
WZOR_KONTA_MODELU = re.compile(r"^(?:account|konto)-[0-9]{1,3}$")
WZOR_NUMERU = re.compile(r"^[0-9]{1,5}$")
WZOR_SESJI = re.compile(r"^[0-9a-f]{8}-[0-9a-f-]{27}$")
WZOR_ZAKRESU = re.compile(r"^danaco-agent-[A-Za-z0-9_.:-]+$")
MAKS_AGENTOW = 300
MAKS_HISTORII = 200
MAKS_ZNACZNIKOW = 200
MAKS_DZIENNIKA_B = 2 * 1024 * 1024
MAKS_TEKSTU = 300
CZAS_SYSTEMCTL_S = 10.0
POLA_AGENTA = ("nr", "sesja", "typ", "miejsce", "model", "opis", "stan", "start", "koniec", "konto_systemowe", "uid", "konto_modelu",
               "konto_modelu_sesji", "tur", "ostatni_krok", "blad", "pid_procesu", "pid_runnera", "blokady", "katalog_roboczy")
POLA_HISTORII = ("czas", "zdarzenie", "sesja", "nr", "typ", "miejsce", "konto_systemowe", "konto_modelu", "konto_modelu_sesji", "wznowienie", "kod")
POLA_ZNACZNIKA = ("zakres", "konto", "uid", "miejsce", "projekt", "zawsze_odblokowane", "komputer", "sudo", "pochodzenie", "pid", "czas",
                  "odblokowana_do", "potok", "kod", "koniec")
POLA_STANU_KONTA = ("state", "util_5h", "util_7d", "reset_5h", "reset_7d", "checked_at", "http")
STANY_KONT = {"ok": "dostępne", "limited": "na limicie", "replace": "do wymiany", "error": "błąd pomiaru"}


@dataclass(frozen=True)
class Zrodla:
    """Ścieżki źródeł (podmieniane w testach)."""

    konta: Path
    tokeny: Path
    stan_kont: Path
    znaczniki: Path


def zrodla_serwera(serwer: str) -> Zrodla:
    korzen = Path("/") / serwer
    return Zrodla(konta=korzen / "danaco-cache" / "accounts", tokeny=KATALOG_TOKENOW,
                  stan_kont=sciezka_stanu_kont(korzen), znaczniki=KATALOG_ZNACZNIKOW)


def _skroc(wartosc: Any) -> Any:
    if isinstance(wartosc, str) and len(wartosc) > MAKS_TEKSTU:
        return wartosc[:MAKS_TEKSTU - 1] + "…"
    return wartosc


def _czytaj_json(plik: Path) -> dict[str, Any] | None:
    try:
        with open(plik, encoding="utf-8") as strumien:
            dane = json.load(strumien)
    except (OSError, ValueError):
        return None
    return dane if isinstance(dane, dict) else None


def _czas_unix(tekst: Any) -> float | None:
    if not isinstance(tekst, str) or not tekst:
        return None
    try:
        return datetime.fromisoformat(tekst.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def proces_dziala(pid: Any) -> bool:
    return isinstance(pid, int) and not isinstance(pid, bool) and pid > 1 and os.path.isdir(f"/proc/{pid}")


# ---------- zużycie z przebiegu ----------

_PUSTE_ZUZYCIE = {"wejscie": 0, "wyjscie": 0, "cache_odczyt": 0, "cache_zapis": 0, "koszt_usd": 0.0, "tury": 0, "przebiegi": 0}
_pamiec_zuzycia: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
_blokada_pamieci = threading.Lock()


def _dodaj_uzycie(suma: dict[str, Any], uzycie: Any) -> None:
    if not isinstance(uzycie, dict):
        return
    for pole, klucz in (("wejscie", "input_tokens"), ("wyjscie", "output_tokens"), ("cache_odczyt", "cache_read_input_tokens"),
                        ("cache_zapis", "cache_creation_input_tokens")):
        wartosc = uzycie.get(klucz)
        if isinstance(wartosc, int) and not isinstance(wartosc, bool):
            suma[pole] += wartosc


def policz_zuzycie(wiersze: Any) -> dict[str, Any]:
    """Zużycie z wierszy strumienia Code CLI: suma wierszy `result` (każdy przebieg i wznowienie), a po ostatnim `result` —
    wiadomości `assistant` bez powtórzeń identyfikatora (trwający przebieg). Treści wiadomości nie są zwracane."""
    suma = dict(_PUSTE_ZUZYCIE)
    biezace = dict(_PUSTE_ZUZYCIE)
    widziane: set[str] = set()
    for wiersz in wiersze:
        if '"type":"result"' not in wiersz and '"type":"assistant"' not in wiersz:
            continue
        try:
            dane = json.loads(wiersz)
        except ValueError:
            continue
        if not isinstance(dane, dict):
            continue
        if dane.get("type") == "result":
            _dodaj_uzycie(suma, dane.get("usage"))
            koszt = dane.get("total_cost_usd")
            if isinstance(koszt, (int, float)) and not isinstance(koszt, bool):
                suma["koszt_usd"] += float(koszt)
            tury = dane.get("num_turns")
            if isinstance(tury, int) and not isinstance(tury, bool):
                suma["tury"] += tury
            suma["przebiegi"] += 1
            biezace = dict(_PUSTE_ZUZYCIE)
            widziane.clear()
        elif dane.get("type") == "assistant":
            wiadomosc = dane.get("message") if isinstance(dane.get("message"), dict) else {}
            identyfikator = wiadomosc.get("id")
            if isinstance(identyfikator, str):
                if identyfikator in widziane:
                    continue
                widziane.add(identyfikator)
            _dodaj_uzycie(biezace, wiadomosc.get("usage"))
            biezace["tury"] += 1
    for pole in ("wejscie", "wyjscie", "cache_odczyt", "cache_zapis", "tury"):
        suma[pole] += biezace[pole]
    suma["koszt_usd"] = round(suma["koszt_usd"], 4)
    suma["w_toku"] = biezace["tury"] > 0
    return suma


def zuzycie_przebiegu(plik: Path) -> dict[str, Any] | None:
    try:
        info = plik.stat()
    except OSError:
        return None
    klucz = (info.st_size, info.st_mtime_ns)
    with _blokada_pamieci:
        zapis = _pamiec_zuzycia.get(str(plik))
    if zapis is not None and zapis[0] == klucz:
        return zapis[1]
    try:
        with open(plik, encoding="utf-8", errors="replace") as strumien:
            wynik = policz_zuzycie(strumien)
    except OSError:
        return None
    with _blokada_pamieci:
        _pamiec_zuzycia[str(plik)] = (klucz, wynik)
    return wynik


# ---------- agenci ----------

def agenci(katalog_kont: Path) -> list[dict[str, Any]]:
    """Podagenci wszystkich kont serwera, najnowsze najpierw (najwyżej `MAKS_AGENTOW`)."""
    znalezione: list[tuple[float, Path, str]] = []
    try:
        konta = sorted(p for p in katalog_kont.iterdir() if p.is_dir())
    except OSError:
        return []
    for konto in konta:
        katalog = konto / NAZWA_KATALOGU_AGENTOW
        try:
            sesje = [p for p in katalog.iterdir() if p.is_dir() and WZOR_SESJI.match(p.name)]
        except OSError:
            continue
        for sesja in sesje:
            try:
                numery = [p for p in sesja.iterdir() if p.is_dir() and WZOR_NUMERU.match(p.name)]
            except OSError:
                continue
            for numer in numery:
                try:
                    zmiana = (numer / "agent.json").stat().st_mtime
                except OSError:
                    continue
                znalezione.append((zmiana, numer, konto.name))
    znalezione.sort(key=lambda w: w[0], reverse=True)
    wynik: list[dict[str, Any]] = []
    for zmiana, katalog, konto_katalogu in znalezione[:MAKS_AGENTOW]:
        dane = _czytaj_json(katalog / "agent.json")
        if dane is None:
            continue
        agent = {pole: _skroc(dane.get(pole)) for pole in POLA_AGENTA}
        agent["konto_katalogu"] = konto_katalogu
        agent["zmieniono"] = iso(zmiana)
        agent["proces_dziala"] = proces_dziala(dane.get("pid_procesu"))
        agent["zatrzymanie_zlecone"] = (katalog / "zatrzymaj").exists()
        poczatek, koniec = _czas_unix(dane.get("start")), _czas_unix(dane.get("koniec"))
        agent["czas_s"] = int((koniec or time.time()) - poczatek) if poczatek is not None else None
        agent["zuzycie"] = zuzycie_przebiegu(katalog / "przebieg.jsonl")
        if agent["stan"] == "pracuje" and not agent["proces_dziala"]:
            agent["stan_widoczny"] = "bez-procesu"
        else:
            agent["stan_widoczny"] = agent["stan"]
        wynik.append(agent)
    return wynik


def historia(katalog_kont: Path) -> list[dict[str, Any]]:
    """Ostatnie wpisy dzienników uruchomień wszystkich kont (najnowsze najpierw)."""
    wpisy: list[dict[str, Any]] = []
    try:
        konta = sorted(p for p in katalog_kont.iterdir() if p.is_dir())
    except OSError:
        return []
    for konto in konta:
        plik = konto / NAZWA_KATALOGU_AGENTOW / NAZWA_DZIENNIKA
        try:
            with open(plik, "rb") as strumien:
                strumien.seek(0, os.SEEK_END)
                rozmiar = strumien.tell()
                strumien.seek(max(0, rozmiar - MAKS_DZIENNIKA_B))
                tresc = strumien.read().decode("utf-8", errors="replace")
        except OSError:
            continue
        for wiersz in tresc.splitlines()[-MAKS_HISTORII:]:
            try:
                dane = json.loads(wiersz)
            except ValueError:
                continue
            if isinstance(dane, dict):
                wpis = {pole: _skroc(dane.get(pole)) for pole in POLA_HISTORII}
                wpis["konto_katalogu"] = konto.name
                wpisy.append(wpis)
    wpisy.sort(key=lambda w: str(w.get("czas") or ""), reverse=True)
    return wpisy[:MAKS_HISTORII]


# ---------- konta modelu ----------

def konta_modelu(plik_stanu: Path) -> dict[str, Any]:
    """Konta modelu ze stanu bramy API (`timeout-accounts.json`): magazynu tokenów panel nie czyta, więc nazwy kont i ich obecność
    („w_rejestrze”) pochodzą ze stanu, a „zmieniono” to czas ostatniego pomiaru konta."""
    stan = _czytaj_json(plik_stanu)
    pomiary = stan.get("accounts") if isinstance(stan, dict) and isinstance(stan.get("accounts"), dict) else {}
    stan = stan or {}
    nazwy = sorted((n for n in pomiary if isinstance(n, str) and WZOR_KONTA_MODELU.match(n)), key=lambda n: int(n.split("-")[1]))
    konta = []
    for nazwa in nazwy:
        pomiar = pomiary.get(nazwa) if isinstance(pomiary.get(nazwa), dict) else {}
        sprawdzono = pomiar.get("checked_at")
        wpis = {"nazwa": nazwa, "w_rejestrze": True, "zmieniono": iso(sprawdzono) if isinstance(sprawdzono, (int, float)) else None}
        wpis.update({pole: pomiar.get(pole) for pole in POLA_STANU_KONTA})
        wpis["stan_opis"] = STANY_KONT.get(str(pomiar.get("state")), "brak pomiaru" if not pomiar else "nieznany")
        konta.append(wpis)
    return {"rejestr_dostepny": bool(pomiary), "konta": konta, "nastepne": stan.get("next"), "prog": stan.get("threshold"),
            "nieaktualny": stan.get("stale"), "zmierzono": stan.get("updated_at")}


# ---------- znaczniki i zakresy ----------

def znaczniki(katalog: Path) -> list[dict[str, Any]]:
    wynik = []
    try:
        pliki = sorted((p for p in katalog.iterdir() if WZOR_ZAKRESU.match(p.name)), key=lambda p: p.name)
    except OSError:
        return []
    for plik in pliki[:MAKS_ZNACZNIKOW]:
        dane = _czytaj_json(plik)
        if dane is None:
            continue
        wpis = {pole: _skroc(dane.get(pole)) for pole in POLA_ZNACZNIKA}
        wpis["proces_dziala"] = proces_dziala(dane.get("pid"))
        wynik.append(wpis)
    return wynik


def zakresy_systemd(uruchom: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> dict[str, Any]:
    try:
        wynik = uruchom(["systemctl", "list-units", "--type=scope", "--all", "--plain", "--no-legend", "--no-pager", "danaco-agent-*"],
                        capture_output=True, text=True, timeout=CZAS_SYSTEMCTL_S, env=SRODOWISKO_POLECEN, check=False)
    except (OSError, subprocess.SubprocessError) as blad:
        return {"dostepne": False, "powod": f"systemctl: {blad}", "zakresy": []}
    if wynik.returncode != 0:
        return {"dostepne": False, "powod": (wynik.stderr or "").strip()[:MAKS_TEKSTU] or f"kod {wynik.returncode}", "zakresy": []}
    zakresy = []
    for wiersz in wynik.stdout.splitlines():
        pola = wiersz.split(None, 4)
        if len(pola) >= 4 and pola[0].endswith(".scope"):
            zakresy.append({"nazwa": pola[0][:-len(".scope")], "zaladowana": pola[1], "aktywna": pola[2], "stan": pola[3],
                            "opis": _skroc(pola[4]) if len(pola) > 4 else ""})
    return {"dostepne": True, "zakresy": zakresy}


# ---------- całość ----------

def podsumowanie(lista_agentow: list[dict[str, Any]]) -> dict[str, Any]:
    pracuja = [a for a in lista_agentow if a.get("stan") == "pracuje" and a.get("proces_dziala")]
    po_kontach_modelu: dict[str, int] = {}
    for agent in pracuja:
        nazwa = str(agent.get("konto_modelu") or "nieznane")
        po_kontach_modelu[nazwa] = po_kontach_modelu.get(nazwa, 0) + 1
    tokeny = sum((a.get("zuzycie") or {}).get("wyjscie", 0) for a in lista_agentow)
    koszt = round(sum((a.get("zuzycie") or {}).get("koszt_usd", 0.0) for a in lista_agentow), 2)
    return {"agentow": len(lista_agentow), "pracuje": len(pracuja), "bez_procesu": sum(1 for a in lista_agentow if a.get("stan_widoczny") == "bez-procesu"),
            "z_bledem": sum(1 for a in lista_agentow if a.get("blad")), "pracuja_na_kontach_modelu": po_kontach_modelu,
            "tokeny_wyjscia": tokeny, "koszt_usd": koszt}


def zbierz(zrodla: Zrodla, uruchom: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> dict[str, Any]:
    lista = agenci(zrodla.konta)
    return {
        "pobrano": iso(time.time()),
        "agenci": lista,
        "podsumowanie": podsumowanie(lista),
        "historia": historia(zrodla.konta),
        "konta_modelu": konta_modelu(zrodla.stan_kont),
        "znaczniki": znaczniki(zrodla.znaczniki),
        "systemd": zakresy_systemd(uruchom),
    }


def odczytaj(k: Kontekst, _parametry: dict[str, Any] | None) -> dict[str, Any]:
    dane = zbierz(zrodla_serwera(k.ustawienia.serwer))
    dane["serwer"] = k.ustawienia.serwer
    return dane
