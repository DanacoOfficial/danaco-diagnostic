"""Akcje Centrum zleceń: `run-order`, `pause-order`, `resume-order`, `stop-order`, `takeover-order`, `message-agent`, `stop-all-agents` (okno skutków, potem wywołanie funkcji programu zespołu agentów).

Wzór jak `releases_actions`: `waliduj_cel`, `przygotuj` (opis do okna potwierdzenia, bez zmian w systemie) i `wykonaj`. Panel nie ma drugiego stanu zlecenia: zatrzymanie, wiadomość,
wstrzymanie i wznowienie to polecenia programu zespołu (`zlecenia.polecenie_programu_zespolu`), a start zlecenia trafia do jego kolejki (`zlecenia.zapisz_w_kolejce`), bo uruchomienie podagenta wymaga
sesji Code CLI zlecającej. Częściowa praca zatrzymanego agenta zostaje w jego katalogu roboczym.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import zlecenia
from ...kontekst import Kontekst
from ...opis_akcji import OpisAkcji
from ...ustawienia import Ustawienia
from ...uwierzytelnianie import BladAkcji

URUCHOM = "run-order"
WSTRZYMAJ = "pause-order"
WZNOW = "resume-order"
ZATRZYMAJ = "stop-order"
PRZEJMIJ = "takeover-order"
WIADOMOSC = "message-agent"
ZATRZYMAJ_WSZYSTKO = "stop-all-agents"
AKCJE = (URUCHOM, WSTRZYMAJ, WZNOW, ZATRZYMAJ, PRZEJMIJ, WIADOMOSC, ZATRZYMAJ_WSZYSTKO)
MAKS_CELU_ZNAKOW = 2000
MAKS_WIADOMOSCI_ZNAKOW = 4000
MAKS_SCIEZEK_ZAKRESU = 10
MAKS_ROL = zlecenia.LIMIT_AGENTOW_NA_SESJE


def _blad(blad: zlecenia.BladZlecen) -> BladAkcji:
    return BladAkcji(blad.kod, blad.komunikat)


def _liczba(wartosc: Any, nazwa: str, minimum: float, maksimum: float, calkowita: bool = False) -> float | int:
    if isinstance(wartosc, bool) or not isinstance(wartosc, (int, float)) or not minimum <= wartosc <= maksimum:
        raise BladAkcji("zle-zadanie", f"Pole {nazwa} to liczba od {minimum:g} do {maksimum:g}.")
    if calkowita and int(wartosc) != wartosc:
        raise BladAkcji("zle-zadanie", f"Pole {nazwa} to liczba całkowita.")
    return int(wartosc) if calkowita else float(wartosc)


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == ZATRZYMAJ_WSZYSTKO:
        if cel not in ({}, None):
            raise BladAkcji("zle-zadanie", "Ta akcja nie przyjmuje celu.")
        return {}
    if not isinstance(cel, dict):
        raise BladAkcji("zle-zadanie", "Cel akcji musi być obiektem.")
    if akcja == URUCHOM:
        return _zlecenie(cel)
    if akcja == WIADOMOSC:
        if set(cel) != {"agent", "text"}:
            raise BladAkcji("zle-zadanie", "Wiadomość trzeba opisać agentem (agent) i treścią (text).")
        tekst = cel["text"]
        if not isinstance(tekst, str) or not tekst.strip() or len(tekst) > MAKS_WIADOMOSCI_ZNAKOW:
            raise BladAkcji("zle-zadanie", f"Treść wiadomości ma mieć od 1 do {MAKS_WIADOMOSCI_ZNAKOW} znaków.")
        try:
            zlecenia.rozbierz_id_agenta(cel["agent"])
        except zlecenia.BladZlecen as blad:
            raise _blad(blad) from blad
        return {"agent": cel["agent"], "text": tekst.strip()}
    if set(cel) not in ({"id"}, {"agent"}):
        raise BladAkcji("zle-zadanie", "Akcję trzeba skierować na zlecenie (id) albo na jednego agenta (agent).")
    if "id" in cel:
        if not isinstance(cel["id"], str) or not zlecenia.WZOR_ZLECENIA.match(cel["id"]):
            raise BladAkcji("zle-zadanie", "Identyfikator zlecenia jest niepoprawny.")
        return {"id": cel["id"]}
    try:
        zlecenia.rozbierz_id_agenta(cel["agent"])
    except zlecenia.BladZlecen as blad:
        raise _blad(blad) from blad
    return {"agent": cel["agent"]}


def _zlecenie(cel: dict[str, Any]) -> dict[str, Any]:
    dozwolone = {"goal", "roles", "effort", "max_turns", "budget_usd", "max_minutes", "no_progress_turns", "write_scope", "worktree"}
    if not {"goal", "roles", "budget_usd"} <= set(cel) or not set(cel) <= dozwolone:
        raise BladAkcji("zle-zadanie", "Zlecenie opisują: goal, roles, budget_usd oraz opcjonalnie effort, max_turns, max_minutes, no_progress_turns, write_scope, worktree.")
    cel_tekst = cel["goal"]
    if not isinstance(cel_tekst, str) or not 3 <= len(cel_tekst.strip()) <= MAKS_CELU_ZNAKOW:
        raise BladAkcji("zle-zadanie", f"Cel zlecenia ma mieć od 3 do {MAKS_CELU_ZNAKOW} znaków.")
    role = cel["roles"]
    if not isinstance(role, list) or not 1 <= len(role) <= MAKS_ROL or any(r not in zlecenia.TYPY_AGENTOW for r in role):
        raise BladAkcji("zle-zadanie", f"Role to od 1 do {MAKS_ROL} typów spośród: {', '.join(zlecenia.TYPY_AGENTOW)}.")
    wynik: dict[str, Any] = {"goal": cel_tekst.strip(), "roles": list(role), "budget_usd": _liczba(cel["budget_usd"], "budget_usd", 0.1, 500)}
    if "effort" in cel:
        if cel["effort"] not in zlecenia.WYSILKI:
            raise BladAkcji("zle-zadanie", f"Pole effort: {', '.join(zlecenia.WYSILKI)}.")
        wynik["effort"] = cel["effort"]
    for pole, minimum, maksimum in (("max_turns", 1, 1000), ("max_minutes", 5, 1440), ("no_progress_turns", 1, 50)):
        if pole in cel:
            wynik[pole] = _liczba(cel[pole], pole, minimum, maksimum, True)
    if "write_scope" in cel:
        zakres = cel["write_scope"]
        if not isinstance(zakres, list) or len(zakres) > MAKS_SCIEZEK_ZAKRESU or any(
                not isinstance(s, str) or not s.startswith("/") or ".." in s.split("/") or len(s) > 300 or "\n" in s for s in zakres):
            raise BladAkcji("zle-zadanie", f"Zakres zapisu to najwyżej {MAKS_SCIEZEK_ZAKRESU} bezwzględnych ścieżek bez „..”.")
        wynik["write_scope"] = list(zakres)
    if "worktree" in cel:
        if not isinstance(cel["worktree"], bool):
            raise BladAkcji("zle-zadanie", "Pole worktree to prawda albo fałsz.")
        wynik["worktree"] = cel["worktree"]
    return wynik


def _wymagaj_widoku() -> Any:
    if not zlecenia.dostepne(zlecenia.CACHE):
        raise BladAkcji("cel-niedozwolony", "Na tym serwerze nie ma stanu agentów w tle.")
    return zlecenia.CACHE


def _cele(cache: Any, akcja: str, cel: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    """Agenci, których dotyczy akcja, i opis celu; odmowa, gdy cel zniknął."""
    try:
        if "agent" in cel:
            agent = next((a for a in zlecenia.agenci(cache) if a["id"] == cel["agent"]), None)
            if agent is None:
                raise BladAkcji("cel-zmienil-sie", "Tego agenta już nie ma na liście. Odśwież widok.")
            return [agent], f"agent {agent['nr']} ({agent['typ']})"
        return zlecenia.agenci_zespolu(cache, cel["id"]), "zlecenie " + cel["id"].split(":", 1)[-1][:40]
    except zlecenia.BladZlecen as blad:
        raise _blad(blad) from blad


def _pracujacy(agenci: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [a for a in agenci if a["stan"] in zlecenia.STANY_PRACY]


def _koszt(agenci: list[dict[str, Any]]) -> str:
    return f"{sum(a['koszt_usd'] for a in agenci):.2f} USD"


ETYKIETY_WYSILKU = {"low": "niski", "medium": "średni", "high": "wysoki"}


def _wymagaj_programu_zespolu() -> None:
    if zlecenia.program_zespolu() is None:
        raise BladAkcji("cel-niedozwolony", "Na tym serwerze nie działa zespół agentów w tle (brak programu background_agents.py).")


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    del k, ustawienia
    if akcja == URUCHOM:
        return OpisAkcji(
            "Zapisać zlecenie dla zespołu agentów?",
            ["Panel nie uruchamia podagenta sam: zlecenie trafia do kolejki programu zespołu, który podejmie je w sesji zlecającej i pilnuje budżetu oraz tur."],
            "srednie", "zlecenie zużywa budżet konta modelu do wskazanego limitu.", "tak", "Kolejkę można opróżnić; po podjęciu zlecenie zatrzymuje „Zatrzymaj”.",
            [("Cel", cel["goal"][:160]), ("Role", ", ".join(cel["roles"])), ("Budżet", f"{cel['budget_usd']:.2f} USD"), ("Wysiłek", ETYKIETY_WYSILKU.get(cel.get("effort"), "domyślny")),
             ("Tury", str(cel.get("max_turns", "domyślnie"))), ("Czas", f"{cel['max_minutes']} min" if "max_minutes" in cel else "domyślnie"), ("Zakres zapisu", ", ".join(cel.get("write_scope", [])) or "bez zakresu"),
             ("Osobna kopia robocza repozytorium", "tak" if cel.get("worktree") else "nie")],
        )
    cache = _wymagaj_widoku()
    if akcja == ZATRZYMAJ_WSZYSTKO:
        pracujacy = _pracujacy(zlecenia.agenci(cache))
        if not pracujacy:
            raise BladAkcji("cel-zmienil-sie", "Żaden agent nie pracuje.")
        _wymagaj_programu_zespolu()
        return OpisAkcji(
            "Zatrzymać wszystkich agentów?", [f"Zatrzyma się {len(pracujacy)} agentów na wszystkich kontach; częściowa praca zostaje w ich katalogach roboczych.", "To wyłącznik awaryjny: wynik pracy w toku może być niepełny."],
            "wysokie", "przerywa pracę wszystkich zespołów jednocześnie.", "tak", "Zatrzymanego agenta wznawia wiadomość (message-agent) albo nowe zlecenie.",
            [("Agenci", ", ".join(f"{a['nr']} {a['typ']}" for a in pracujacy[:20])), ("Koszt dotychczas", _koszt(pracujacy)), ("Czas zatrzymania", "do 20 s")],
        )
    if akcja == WIADOMOSC:
        agenci, opis = _cele(cache, akcja, cel)
        _wymagaj_programu_zespolu()
        return OpisAkcji(
            "Wysłać wiadomość do agenta?", ["Agent odbierze ją przy najbliższym kroku; zakończony agent zostanie wznowiony na koncie modelu z największym zapasem (koszt rośnie)."] if agenci[0]["stan"] not in zlecenia.STANY_PRACY else [],
            "niskie", "wiadomość zmienia kierunek pracy agenta, ale niczego nie usuwa.", "nie", "Wysłanej wiadomości nie da się cofnąć; kolejna wiadomość albo zatrzymanie koryguje kierunek.",
            [("Agent", f"{agenci[0]['nr']} · {agenci[0]['typ']} · {agenci[0]['stan_nazwa']}"), ("Treść", cel["text"][:300])],
        )
    agenci, opis = _cele(cache, akcja, cel)
    pracujacy = _pracujacy(agenci)
    _wymagaj_programu_zespolu()
    fakty = [("Cel", opis), ("Pracujących agentów", ", ".join(f"{a['nr']} {a['typ']}" for a in pracujacy) or "brak"), ("Koszt dotychczas", _koszt(agenci))]
    if akcja == WZNOW:
        return OpisAkcji("Wznowić agentów?", [], "niskie", "wznowienie przywraca pracę wstrzymanych agentów.", "tak", "Wstrzymanie ponownie zatrzymuje ich pracę.", fakty)
    if not pracujacy and akcja != PRZEJMIJ:
        raise BladAkcji("cel-zmienil-sie", "Nikt w tym zleceniu już nie pracuje.")
    if akcja == WSTRZYMAJ:
        return OpisAkcji("Wstrzymać pracę?", ["Wstrzymanie zależy od programu zespołu agentów; gdy go nie ma, akcja zgłosi błąd i niczego nie zmieni."], "niskie", "agenci czekają na wznowienie, a praca nie jest tracona.", "tak", "Przycisk „Wznów” przywraca pracę.", fakty)
    if akcja == ZATRZYMAJ:
        return OpisAkcji(
            "Zatrzymać pracę?", [f"Zatrzyma się {len(pracujacy)} agentów; częściowa praca zostaje w katalogu roboczym."], "srednie", "przerwana praca może być niepełna.", "tak",
            "Zatrzymanego agenta wznawia wiadomość albo nowe zlecenie.", fakty + [("Czas zatrzymania", "do 20 s")],
        )
    return OpisAkcji(
        "Przejąć pracę do sesji?", ["Agenci zostaną zatrzymani, a panel pokaże polecenie przejęcia (nie uruchamia go sam)."], "srednie", "przejęcie przerywa pracę agentów, by człowiek mógł ją kontynuować w sesji.", "tak",
        "Zatrzymanego agenta wznawia wiadomość.", fakty + [("Polecenie przejęcia", f"{zlecenia.POLECENIE_PRZEJECIA} <identyfikator agenta>")],
    )


def _zatrzymaj_rownolegle(agenci: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Zatrzymuje pracujących agentów równolegle (limit całości ≤ 20 s); zwraca wynik per agent."""
    def jeden(a: dict[str, Any]) -> dict[str, Any]:
        try:
            zlecenia.zatrzymaj_agenta(a["id"])
            return {"agent": a["id"], "ok": True}
        except zlecenia.BladZlecen as blad:
            return {"agent": a["id"], "ok": False, "blad": blad.komunikat}

    with ThreadPoolExecutor(max_workers=max(1, min(len(agenci), 16))) as pula:
        return list(pula.map(jeden, agenci))


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    del k
    try:
        if akcja == URUCHOM:
            wpis = zlecenia.zapisz_w_kolejce(ustawienia.katalog_danych, {key: cel[key] for key in cel if key != "goal"} | {"goal": cel["goal"]})
            return {"komunikat": "Zlecenie zapisane w kolejce zespołu agentów.", "szczegoly": {"id": wpis["id"], "kolejka": True}}
        cache = _wymagaj_widoku()
        _wymagaj_programu_zespolu()
        if akcja == WIADOMOSC:
            agenci, _ = _cele(cache, akcja, cel)
            zlecenia.wyslij_wiadomosc(agenci[0]["id"], cel["text"])
            return {"komunikat": "Wiadomość wysłana do agenta.", "szczegoly": {"agent": agenci[0]["id"]}}
        if akcja == ZATRZYMAJ_WSZYSTKO:
            agenci = _pracujacy(zlecenia.agenci(cache))
            start = time.monotonic()
            wyniki = _zatrzymaj_rownolegle(agenci)
            return _podsumowanie(wyniki, time.monotonic() - start, "Zatrzymano")
        agenci, opis = _cele(cache, akcja, cel)
        if akcja in (WSTRZYMAJ, WZNOW):
            wyniki = []
            for a in agenci if akcja == WZNOW else _pracujacy(agenci):
                try:
                    zlecenia.wstrzymaj_agenta(a["id"], wznow=akcja == WZNOW)
                    wyniki.append({"agent": a["id"], "ok": True})
                except zlecenia.BladZlecen as blad:
                    if blad.kod == "niedostepne":
                        raise
                    wyniki.append({"agent": a["id"], "ok": False, "blad": blad.komunikat})
            return _podsumowanie(wyniki, 0.0, "Wznowiono" if akcja == WZNOW else "Wstrzymano")
        pracujacy = _pracujacy(agenci)
        start = time.monotonic()
        wyniki = _zatrzymaj_rownolegle(pracujacy)
        odpowiedz = _podsumowanie(wyniki, time.monotonic() - start, "Zatrzymano")
        if akcja == PRZEJMIJ:
            odpowiedz["szczegoly"]["polecenia"] = [f"{zlecenia.POLECENIE_PRZEJECIA} {a['id']}" for a in agenci]
            odpowiedz["komunikat"] += " Polecenie przejęcia czeka w oknie; panel go nie uruchamia."
        return odpowiedz
    except zlecenia.BladZlecen as blad:
        raise _blad(blad) from blad


def _podsumowanie(wyniki: list[dict[str, Any]], czas_s: float, czasownik: str) -> dict[str, Any]:
    udane = sum(1 for w in wyniki if w["ok"])
    if wyniki and not udane:
        raise BladAkcji("blad-wykonania", "Program zespołu agentów nie wykonał polecenia: " + str(wyniki[0].get("blad") or "nieznany błąd") + ".")
    komunikat = f"{czasownik} agentów: {udane} z {len(wyniki)}."
    if udane < len(wyniki):
        komunikat += " Część agentów odmówiła; szczegóły w odpowiedzi."
    return {"komunikat": komunikat, "szczegoly": {"wyniki": wyniki, "czas_s": round(czas_s, 1)}}
