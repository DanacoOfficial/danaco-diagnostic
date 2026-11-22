# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dane próbne strony „Sesje” w przeglądarce: odczyty `sesje-claude`, `sesje-dodatki` i `sesje-kroki` oraz opis zatrzymania podagenta wyliczone prawdziwym kodem usługi
na drzewach próbnych dwóch serwerów (te same sesje co w teście obszaru „Sesje Claude”, do tego podagenci ze zleceń, koszty sesji i przebiegi z sekretami, których strona nie może pokazać).

Kroki sesji powstają z tych samych stron przebiegu, które zwraca `sesja-przebieg`, przez to samo odwzorowanie (`sessions._krok_sesji`) co odczyt `sesje-kroki`."""

import json
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import actions, orders, orders_actions, sessions
from danaco_diagnostic.context import Kontekst

from .base import ustawienia_probne
from .test_danaco_code_cli_sessions_browser import DLUGA, LIMIT, W_UZYCIU, dane_sesji
from .test_sessions import _agent, _koszty

SEKRET_ZADANIA = "ghp_" + "Z" * 36
TEKST_PRYWATNY = "Treść prywatna agenta o fakturze klienta"
SERWERY = (("danaco-nexus", True), ("danaco-server", False))
OSIEROCONY_RODZIC = "99999999-9999-4999-8999-999999999999"


def _przebieg_agenta(katalog: Path) -> None:
    wiersze = [
        {"type": "assistant", "message": {"content": [{"type": "text", "text": f"Czytam: {TEKST_PRYWATNY}"}, {"type": "tool_use", "name": "Read", "input": {"file_path": "/tajny/faktura.pdf"}}]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": "/tajny/wynik.py", "new_string": SEKRET_ZADANIA}}]}},
        {"type": "result", "result": f"Gotowe, wynik z {SEKRET_ZADANIA}"},
    ]
    (katalog / "przebieg.jsonl").write_text("".join(json.dumps(w) + "\n" for w in wiersze), encoding="utf-8")


@contextmanager
def _kontekst_serwera(katalog: Path, serwer: str, program: bool):
    """Kontekst serwera ze stanem zleceń w katalogu próbnym i programem zarządzającym agentami według serwera (na drugim serwerze go nie ma)."""
    baza = katalog / "drzewa" / serwer
    u = ustawienia_probne(baza, serwer=serwer)
    cache = baza / "danaco-cache"
    (cache / "accounts").mkdir(parents=True, exist_ok=True)
    orders._pamiec_agentow.clear()
    with ExitStack() as stos:
        stos.enter_context(mock.patch.object(orders, "CACHE", cache))
        stos.enter_context(mock.patch.object(orders, "silnik", return_value=Path("/x/program.py") if program else None))
        yield Kontekst(u), u, cache


def _stan_serwera(serwer: str, u: Any, cache: Path) -> None:
    """Zlecenia i koszty serwera: nexus ma pracującego i zakończonego podagenta sesji w użyciu oraz sierotę, server — pracującego i martwego podagenta sesji przerwanej limitem."""
    teraz = time.time()
    if serwer == "danaco-nexus":
        katalog_agenta = _agent(cache, 1, sesja=W_UZYCIU, opis="Przegląd modułów listy sesji", koszt_usd=2.5, zadanie=f"Pełne zadanie z {SEKRET_ZADANIA}", ostatni_krok=TEKST_PRYWATNY)
        _przebieg_agenta(katalog_agenta)
        _agent(cache, 2, sesja=W_UZYCIU, opis="Testy modelu widoku", stan="gotowy", start=orders.teraz_iso(teraz - 3000), koniec=orders.teraz_iso(teraz - 1200), koszt_usd=1.1, pid_runnera=None)
        _agent(cache, 1, konto="danaco-nexus-agent", sesja=OSIEROCONY_RODZIC, opis="Zadanie bez sesji nadrzędnej", stan="zatrzymany", koniec=orders.teraz_iso(teraz - 600), pid_runnera=None, koszt_usd=0.2)
        _koszty(u.katalog_danych, [
            {"id": f"admin/{W_UZYCIU}", "konto": "admin", "usd": 12.3456, "sub_usd": 3.5, "tury": 61, "modele": {"opus-5-5": 11.0, "sonnet-5-5": 1.3456},
             "pierwszy": orders.teraz_iso(teraz - 7200), "ostatni": orders.teraz_iso(teraz - 60), "projekt": "-nexus-ai"},
            {"id": f"admin/{DLUGA}", "konto": "admin", "usd": 0.5, "sub_usd": 0, "tury": 12, "modele": {"sonnet-5-5": 0.5}, "pierwszy": "2026-10-09T08:00:00Z", "ostatni": "2026-10-09T09:00:00Z", "projekt": "-diagnostic"},
        ])
    else:
        _agent(cache, 1, konto="danaco-nexus-agent", sesja=LIMIT, opis="Naprawa po limicie konta", koszt_usd=0.8)
        _agent(cache, 2, konto="danaco-nexus-agent", sesja=LIMIT, opis="Sprawdzenie wyniku naprawy", pid_runnera=2 ** 22 + 7, koszt_usd=0.3)
        _koszty(u.katalog_danych, [{"id": f"agent/{LIMIT}", "konto": "agent", "usd": 3.21, "sub_usd": 1.1, "tury": 25, "modele": {"haiku": 3.21}, "pierwszy": "2026-10-12T08:00:00Z", "ostatni": "2026-10-12T10:00:00Z", "projekt": "-srv"}])


def _kroki_sesji(serwer: str, klucz: str, przebiegi: dict[str, Any]) -> dict[str, Any]:
    strona = przebiegi["wstecz|"]
    kroki = [sessions._krok_sesji(w) for w in strona["wpisy"]][-sessions.MAKS_KROKOW:]
    return {"server": serwer, "kind": "session", "key": klucz, "steps": kroki, "earlier": bool(strona["jest_wczesniej"]), "transcript_b": strona["rozmiar_b"]}


def zbuduj(katalog: Path) -> dict[str, Any]:
    """Wszystkie odpowiedzi API strony „Sesje” dla dwóch serwerów próbnych (`dane_sesji` tworzy drzewa w `katalog/drzewa`); wynik idzie do `sessions-api.json`."""
    sesje = dane_sesji(katalog / "drzewa")
    wynik: dict[str, Any] = {"sesje_claude": sesje, "dodatki": {}, "kroki": {}, "przygotowania": {}}
    for serwer, program in SERWERY:
        with _kontekst_serwera(katalog, serwer, program) as (k, u, cache):
            _stan_serwera(serwer, u, cache)
            dodatki = sessions.odczytaj_dodatki(k, None)
            wynik["dodatki"][serwer] = dodatki
            kroki = {f"session|{s['klucz']}": _kroki_sesji(serwer, s["klucz"], sesje["przebiegi"][s["klucz"]]) for s in sesje["listy"][serwer]["sesje"]}
            pracujacy = [a for a in dodatki["agents"] if a["state"] == "pracuje"]
            for a in pracujacy:
                if (cache / "accounts" / a["account"] / "agenci-w-tle" / a["session"] / f"{a['number']:03d}" / "przebieg.jsonl").is_file():
                    kroki[f"agent|{a['id']}"] = sessions.odczytaj_kroki(k, {"agent": a["id"]})
            wynik["kroki"][serwer] = kroki
            wynik["przygotowania"][serwer] = {a["id"]: actions._opis_przygotowania(*orders_actions.przygotuj(k, u, "stop-order", {"agent": a["id"]})) for a in pracujacy} if program else {}
    return wynik
