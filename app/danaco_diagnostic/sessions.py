# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Sesje”: odczyty uzupełniające zbiorczego widoku sesji Code CLI i podagentów (odczyty `sesje-dodatki` i `sesje-kroki`).

Strona nie ma własnego wykazu sesji: sesje zapisane czyta z istniejącego odczytu `sesje-claude` (`danaco_code_cli_sessions`), a procesy sesji ze stanu serwera
(`sesje.claude`). Tu są tylko dane, których dotąd nie dawał żaden odczyt dostępny dla drugiego serwera:

- `sesje-dodatki`: podagenci z danych zleceń (`orders.agenci`, katalog agentów w tle tego serwera) i koszt oraz model każdej sesji z agregacji kosztów
  (`data/costs/current.json`, plik tylko do odczytu — odczyt niczego nie uruchamia, w przeciwieństwie do ekranu Koszty, który przy starych danych startuje agregację);
- `sesje-kroki`: ostatnie kroki jednej sesji albo jednego podagenta, wyłącznie jako metadane (rola, nazwa narzędzia, czas, znacznik błędu).

Treści rozmów nie opuszczają tego modułu: tekst pytań, odpowiedzi, wyników narzędzi i opis wywołań są odrzucane przed odpowiedzią (rozmowy mogą zawierać sekrety i dane
prywatne). Odczyty działają na serwerze, którego dotyczą: w procesie usługi albo przez `zarzadzanie-odczyt` na drugim serwerze (ten sam kod, wynik JSON).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from . import costs, danaco_code_cli_sessions, orders
from .context import Kontekst, iso, unix_z_iso
from .cleanup import oczysc_tekst
from .authentication import BladAkcji

ODCZYT_DODATKI = "sesje-dodatki"
ODCZYT_KROKI = "sesje-kroki"
MAKS_AGENTOW = 300
MAKS_KROKOW = 30
MAKS_NAZWY_NARZEDZIA = 60
# Koszty starsze niż pół godziny strona oznacza jako nieaktualne (agregacja działa co 5 minut, więc dłuższa przerwa to usterka agregacji).
PROG_STARYCH_KOSZTOW_S = 1800
ROLE_KROKOW = {"pytanie": "prompt", "odpowiedz": "reply", "narzedzie": "tool", "wynik": "result", "zdarzenie": "event"}
ROLE_ZDARZEN_AGENTA = {"Model": "reply", "Wiadomość": "message", "Wynik": "result"}


def etykieta_modelu(model: Any, nazwy: list[str] | None = None) -> str | None:
    """Etykieta modelu w nazewnictwie kosztów (np. `sonnet-5-5`; `inny:<nazwa>` dla modelu spoza cennika); None dla pustej wartości."""
    cennik = {"models": {n: {} for n in (nazwy or list(costs.CENNIK_WBUDOWANY["models"]))}}
    return costs.etykieta_modelu(model, cennik)


def _model_glowny(modele: Any) -> str | None:
    """Model, na który przypadł największy koszt sesji."""
    if not isinstance(modele, dict) or not modele:
        return None
    nazwa, _ = max(modele.items(), key=lambda p: p[1] if isinstance(p[1], (int, float)) else 0.0)
    return str(nazwa)[:60]


def koszty_sesji(dane: Path, teraz: float | None = None) -> dict[str, Any]:
    """Koszt, model i czasy każdej sesji z wyniku agregacji kosztów (identyfikator sesji → pozycja); bez pliku: `available` fałsz.

    Sesja przejęta przez inne konto ma transkrypt na dwóch kontach: liczy się wpis o większym koszcie, żeby nie podwajać sumy."""
    chwila = time.time() if teraz is None else teraz
    obecne = costs._czytaj_json(dane / "costs" / "current.json")
    if not isinstance(obecne, dict):
        return {"available": False, "updated": None, "stale": True, "models": [], "sessions": {}}
    wynik: dict[str, dict[str, Any]] = {}
    for pozycja in obecne.get("sesje") or []:
        if not isinstance(pozycja, dict) or not isinstance(pozycja.get("id"), str) or "/" not in pozycja["id"]:
            continue
        konto, _, identyfikator = pozycja["id"].partition("/")
        usd = pozycja.get("usd")
        if not isinstance(usd, (int, float)) or isinstance(usd, bool):
            continue
        poprzedni = wynik.get(identyfikator)
        if poprzedni is not None and poprzedni["cost_usd"] >= usd:
            continue
        podagenci = pozycja.get("sub_usd")
        wynik[identyfikator] = {
            "account": konto[:40], "cost_usd": round(float(usd), 4), "subagents_usd": round(float(podagenci), 4) if isinstance(podagenci, (int, float)) and not isinstance(podagenci, bool) else 0.0,
            "turns": pozycja["tury"] if isinstance(pozycja.get("tury"), int) else None, "model": _model_glowny(pozycja.get("modele")),
            "first": pozycja["pierwszy"] if isinstance(pozycja.get("pierwszy"), str) else None, "last": pozycja["ostatni"] if isinstance(pozycja.get("ostatni"), str) else None,
            "project_dir": oczysc_tekst(str(pozycja.get("projekt") or ""), 200) or None,
        }
    zaktualizowano = obecne.get("zaktualizowano") if isinstance(obecne.get("zaktualizowano"), str) else None
    sekundy = unix_z_iso(zaktualizowano)
    modele = sorted(((obecne.get("cennik") or {}).get("podstawa") or {}))
    return {"available": True, "updated": zaktualizowano, "stale": sekundy is None or chwila - sekundy > PROG_STARYCH_KOSZTOW_S, "models": modele[:30], "sessions": wynik}


def agent_publiczny(agent: dict[str, Any], modele: list[str] | None = None) -> dict[str, Any]:
    """Podagent bez treści zadania, ostatniego kroku i komunikatu błędu (to teksty pisane przez agenta, więc mogą zawierać dane z rozmowy); opis zlecenia zostaje."""
    return {
        "id": agent["id"], "account": agent["konto"], "session": agent["sesja"], "number": agent["nr"], "type": agent["typ"], "description": agent["opis"],
        "state": agent["stan"], "state_label": agent["stan_nazwa"], "model": etykieta_modelu(agent["model"], modele), "started": agent["start"], "ended": agent["koniec"],
        "duration_s": agent["czas_s"], "turns": agent["tur"], "max_turns": agent["max_tur"], "cost_usd": agent["koszt_usd"], "budget_usd": agent["budzet_usd"],
        "model_account": agent["konto_modelu"], "last_activity": agent["ostatnia_aktywnosc"], "order": agent["zlecenie"], "failed": bool(agent["blad"]),
    }


def odczytaj_dodatki(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Odczyt `sesje-dodatki`: podagenci i koszty tego serwera. Brak katalogu agentów w tle albo agregacji kosztów nie jest błędem: pola `orders_available` i
    `costs.available` mówią stronie, że danych nie ma, a reszta strony działa."""
    if parametry:
        raise BladAkcji("zle-zadanie", "Ten odczyt nie przyjmuje parametrów.")
    chwila = k.teraz_unix()
    koszty = koszty_sesji(k.ustawienia.katalog_danych, chwila)
    cache = orders.CACHE
    dostepne = orders.dostepne(cache)
    agenci = orders.agenci(cache, chwila)[:MAKS_AGENTOW] if dostepne else []
    return {
        "server": k.ustawienia.serwer, "collected": iso(chwila), "costs": koszty, "orders_available": dostepne, "engine": orders.silnik() is not None,
        "agents": [agent_publiczny(a, koszty["models"] or None) for a in agenci],
    }


def _krok_sesji(wpis: dict[str, Any]) -> dict[str, Any]:
    rola = ROLE_KROKOW.get(str(wpis.get("rola")), "event")
    narzedzie = oczysc_tekst(str(wpis["nazwa"]), MAKS_NAZWY_NARZEDZIA) if rola == "tool" and wpis.get("nazwa") else None
    czas = wpis.get("czas") if isinstance(wpis.get("czas"), str) and len(wpis["czas"]) <= 40 else None
    return {"time": czas, "role": rola, "tool": narzedzie, "subagent": bool(wpis.get("podagent")), "error": bool(wpis.get("blad"))}


def _krok_agenta(zdarzenie: dict[str, Any]) -> dict[str, Any]:
    rodzaj = str(zdarzenie.get("rodzaj") or "")
    rola = ROLE_ZDARZEN_AGENTA.get(rodzaj, "tool")
    return {"time": None, "role": rola, "tool": oczysc_tekst(rodzaj, MAKS_NAZWY_NARZEDZIA) if rola == "tool" and rodzaj else None, "subagent": False, "error": False}


def odczytaj_kroki(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Odczyt `sesje-kroki`: ostatnie kroki sesji (`{"session": klucz}`) albo podagenta (`{"agent": "konto:sesja:numer"}`) jako sama chronologia metadanych."""
    p = parametry or {}
    if set(p) not in ({"session"}, {"agent"}):
        raise BladAkcji("zle-zadanie", "Wskaż sesję (session) albo podagenta (agent).")
    if "session" in p:
        przebieg = danaco_code_cli_sessions.odczytaj_przebieg(k, {"sesja": p["session"], "kierunek": "wstecz"})
        kroki = [_krok_sesji(w) for w in przebieg["wpisy"] if isinstance(w, dict)][-MAKS_KROKOW:]
        return {"server": k.ustawienia.serwer, "kind": "session", "key": przebieg["klucz"], "steps": kroki, "earlier": bool(przebieg["jest_wczesniej"]), "transcript_b": przebieg["rozmiar_b"]}
    try:
        konto, sesja, numer = orders.rozbierz_id_agenta(p["agent"])
        slad = orders.slad(orders.CACHE, f"{konto}:{sesja}", numer)
    except orders.BladZlecen as blad:
        raise BladAkcji(blad.kod, blad.komunikat) from blad
    kroki = [_krok_agenta(z) for z in slad["zdarzenia"] if isinstance(z, dict)][-MAKS_KROKOW:]
    return {"server": k.ustawienia.serwer, "kind": "agent", "key": slad["id"], "steps": kroki, "earlier": len(slad["zdarzenia"]) > MAKS_KROKOW, "transcript_b": slad["przesuniecie"]}
