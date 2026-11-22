# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Kolejka przygotowanych napraw: model pozycji, maszyna stanów, deduplikacja, wygasanie, retencja i sekcja stanu `repair_queue`.

Decyzja Danaco Official: żadna naprawa nie uruchamia się sama. System wykrywa problem i przygotowuje realną naprawę (polecenie, kontrole skutku,
cofnięcie, ryzyko), a właściciel zatwierdza ją jednym kliknięciem albo zbiorczo w jednym oknie. Ten moduł nie zna wykonania akcji: nie importuje
`akcje` i niczego nie uruchamia; zmienia wyłącznie stan pozycji w pliku danych. Wykonanie idzie istniejącą drogą „przygotuj → token → wykonaj”
(moduł `akcje`), która wywołuje stąd tylko zmiany stanu pozycji. Ustawienia nie mają pola „wykonuj automatycznie”.

Pozycja to jedna przygotowana naprawa jednego celu na jednym serwerze. Stany: `ready` (gotowa) → `approved` (zatwierdzona, trwa ponowna walidacja
celu i wykonanie) → `running` (wykonana, trwa kontrola skutku) → `verified` albo `failed`; `verified` i `failed` mogą przejść w `reverted` (cofnięta);
`withdrawn` to pozycja wycofana (alarm zniknął, cel się zmienił, minął czas, właściciel odrzucił). Plik leży w katalogu danych serwera, na którym powstał
problem (zapis atomowy, prawa 0600, wzór `wyciszenia_alarmow`); pełny ślad każdego przejścia jest w dzienniku akcji (zdarzenia kolejki napraw, niżej).
"""

import hashlib
import json
import os
import re
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .log import dziennik
from .context import iso, unix_z_iso
from .action_description import OpisAkcji
from .settings import PRZYGOTOWAWCY_KOLEJKI, Ustawienia
from .authentication import BladAkcji

NAZWA_PLIKU = "repair-queue.json"
WERSJA_PLIKU = 1
READY, APPROVED, RUNNING, VERIFIED, FAILED, REVERTED, WITHDRAWN = "ready", "approved", "running", "verified", "failed", "reverted", "withdrawn"
STANY = (READY, APPROVED, RUNNING, VERIFIED, FAILED, REVERTED, WITHDRAWN)
STANY_AKTYWNE = (READY, APPROVED, RUNNING)
# Dozwolone przejścia między stanami pozycji. Każda inna zmiana stanu kończy się błędem, a nie cichą poprawką.
PRZEJSCIA: dict[str, frozenset[str]] = {
    READY: frozenset({APPROVED, WITHDRAWN}),
    APPROVED: frozenset({RUNNING, WITHDRAWN}),
    RUNNING: frozenset({VERIFIED, FAILED}),
    VERIFIED: frozenset({REVERTED}),
    FAILED: frozenset({REVERTED}),
    REVERTED: frozenset(),
    WITHDRAWN: frozenset(),
}
ETYKIETY_STANOW = {
    READY: "gotowa", APPROVED: "zatwierdzona", RUNNING: "w toku", VERIFIED: "zweryfikowana", FAILED: "nieudana", REVERTED: "cofnięta", WITHDRAWN: "wycofana",
}
TRYBY_ZATWIERDZENIA = ("single", "bulk")
RYZYKA = ("niskie", "srednie", "wysokie")
POWOD_ODRZUCENIA = "odrzucona"
POWOD_WYGASNIECIA = "wygasla"
POWOD_ZNIKNIECIA = "problem-znikl"
POWOD_WYLACZENIA = "przygotowawca-wylaczony"
# Pozycja zatwierdzona, której wykonanie przerwał restart usługi, i pozycja w toku bez kontroli skutku nie mogą wisieć bez końca.
LIMIT_ZATWIERDZONEJ_S = 900
MARGINES_KONTROLI_S = 600
LIMIT_POZYCJI_W_STANIE = 50
WZOR_ID = re.compile(r"^rep-\d{14}-[0-9a-f]{8}$")
WZOR_PRZYGOTOWAWCY = re.compile(r"^[a-z][a-z_]{1,48}$")
_BLOKADA = threading.RLock()


@dataclass
class Propozycja:
    """Naprawa przygotowana przez przygotowawcę (tylko odczyt stanu); kolejka zamienia ją w pozycję `ready`.

    `plan` ma pola: `command` (dokładnie to, co zostanie wykonane), `preconditions` (sprawdzane ponownie przy zatwierdzeniu), `verify`
    (lista `{name, expected, settle_s, deadline_s}`), `undo` (`{action, target, description}` albo None), `undo_reason` (gdy brak cofnięcia),
    `risk` (`niskie`/`srednie`/`wysokie`) i `risk_reason`. `cause` to odcisk przyczyny problemu: po nieudanej naprawie nowa pozycja dla tego celu
    powstaje dopiero po zmianie przyczyny albo po `reprepare_after_failure_s`."""

    preparer: str
    server: str
    action: str
    target: dict[str, Any]
    name: str
    problem: str
    kind: str
    plan: dict[str, Any]
    alarm_id: str | None = None
    cause: str = ""
    area: str | None = None

    def klucz(self) -> str:
        return klucz_celu(self.server, self.action, self.target)


@dataclass
class Decyzja:
    """Problem, dla którego nie ma bezpiecznej naprawy do przygotowania: pozycja „Wymaga decyzji” z powodem i bez przycisku zatwierdzenia.

    Przygotowawca zwraca ją zamiast pozornej naprawy (np. brak uprawnień do przeładowania sieci, brak procesu, który wolno zakończyć). Decyzja nie jest pozycją
    kolejki: nie ma stanów, zatwierdzenia ani wykonania; trwa tak długo, jak przygotowawca ją zgłasza, a jej powód widać w Centrum napraw. `cause` to odcisk
    przyczyny (stały między krokami), z którego powstaje klucz."""

    preparer: str
    server: str
    problem: str
    reason: str
    name: str = "Wymaga decyzji"
    kind: str = ""
    area: str | None = None
    alarm_id: str | None = None
    cause: str = ""

    def klucz(self) -> str:
        return f"{self.server}|decyzja|{self.preparer}|{self.cause or self.alarm_id or self.problem}"


@dataclass
class Uzgodnienie:
    """Co zmieniło jedno uzgodnienie propozycji z pozycjami: nowe i wycofane pozycje (do powiadomień i dziennika)."""

    nowe: list[dict[str, Any]] = field(default_factory=list)
    wycofane: list[dict[str, Any]] = field(default_factory=list)
    nieudane: list[dict[str, Any]] = field(default_factory=list)
    decyzje: list[dict[str, Any]] = field(default_factory=list)


def kanoniczny(dane: Any) -> str:
    return json.dumps(dane, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def klucz_celu(serwer: str, akcja: str, cel: dict[str, Any]) -> str:
    """Jedna aktywna pozycja na cel: ten sam serwer, ta sama akcja i ten sam cel."""
    return f"{serwer}|{akcja}|{kanoniczny(cel)}"


def _identyfikator(klucz: str, teraz_unix: float) -> str:
    return f"rep-{iso(teraz_unix).replace('-', '').replace(':', '').replace('T', '').replace('Z', '')}-{hashlib.sha1(klucz.encode('utf-8')).hexdigest()[:8]}"


def _plik(ustawienia: Ustawienia):
    return ustawienia.katalog_danych / NAZWA_PLIKU


# --- magazyn -----------------------------------------------------------------------------------


def _pusty() -> dict[str, Any]:
    return {"wersja": WERSJA_PLIKU, "pozycje": {}, "wstrzymane": {}, "przygotowawcy": {}, "decyzje": {}}


def _pozycja_poprawna(identyfikator: Any, p: Any) -> bool:
    return (
        isinstance(identyfikator, str) and WZOR_ID.fullmatch(identyfikator) is not None and isinstance(p, dict) and p.get("id") == identyfikator
        and p.get("state") in STANY and isinstance(p.get("server"), str) and isinstance(p.get("action"), str) and isinstance(p.get("target"), dict)
        and isinstance(p.get("preparer"), str) and isinstance(p.get("plan"), dict) and unix_z_iso(p.get("prepared_at")) is not None
    )


def _wczytaj(ustawienia: Ustawienia) -> dict[str, Any]:
    try:
        dane = json.loads(_plik(ustawienia).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _pusty()
    except (OSError, ValueError) as blad:
        dziennik.blad_zrodla("kolejka-napraw", blad)
        return _pusty()
    if not isinstance(dane, dict) or dane.get("wersja") != WERSJA_PLIKU:
        return _pusty()
    wynik = _pusty()
    pozycje = dane.get("pozycje")
    if isinstance(pozycje, dict):
        wynik["pozycje"] = {i: p for i, p in pozycje.items() if _pozycja_poprawna(i, p)}
    wstrzymane = dane.get("wstrzymane")
    if isinstance(wstrzymane, dict):
        wynik["wstrzymane"] = {k: w for k, w in wstrzymane.items() if isinstance(k, str) and isinstance(w, dict)}
    przygotowawcy = dane.get("przygotowawcy")
    if isinstance(przygotowawcy, dict):
        wynik["przygotowawcy"] = {k: v for k, v in przygotowawcy.items() if isinstance(k, str) and WZOR_PRZYGOTOWAWCY.fullmatch(k) and isinstance(v, bool)}
    decyzje = dane.get("decyzje")
    if isinstance(decyzje, dict):
        wynik["decyzje"] = {k: d for k, d in decyzje.items() if isinstance(k, str) and isinstance(d, dict) and isinstance(d.get("id"), str) and isinstance(d.get("preparer"), str)}
    return wynik


def _zapisz(ustawienia: Ustawienia, magazyn: dict[str, Any]) -> None:
    plik = _plik(ustawienia)
    plik.parent.mkdir(parents=True, exist_ok=True)
    tymczasowy = plik.with_name(f".{plik.name}.{secrets.token_hex(6)}")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(deskryptor, "w", encoding="utf-8") as cel:
            json.dump(magazyn, cel, ensure_ascii=False, separators=(",", ":"))
            cel.flush()
            os.fsync(cel.fileno())
        os.replace(tymczasowy, plik)
    except BaseException:
        tymczasowy.unlink(missing_ok=True)
        raise


def _zmien[T](ustawienia: Ustawienia, teraz_unix: float, zmiana: Callable[[dict[str, Any]], T]) -> T:
    """Zmiana magazynu pod blokadą: odczyt, zmiana, utrzymanie (retencja) i zapis atomowy; błąd zapisu to `blad-wykonania`, a nie cichy brak zmiany."""
    with _BLOKADA:
        magazyn = _wczytaj(ustawienia)
        wynik = zmiana(magazyn)
        _utrzymaj(ustawienia, magazyn, teraz_unix)
        try:
            _zapisz(ustawienia, magazyn)
        except OSError as blad:
            raise BladAkcji("blad-wykonania", "Nie udało się zapisać kolejki napraw na serwerze.") from blad
        return wynik


def _utrzymaj(ustawienia: Ustawienia, magazyn: dict[str, Any], teraz_unix: float) -> None:
    """Retencja: pozycje w stanie końcowym zostają `history_days` dni albo do `history_limit` sztuk (najstarsze odpadają pierwsze); wygasłe blokady odrzuceń znikają."""
    kolejka = ustawienia.repair_queue
    granica = teraz_unix - kolejka.history_days * 86400
    koncowe = [p for p in magazyn["pozycje"].values() if p["state"] not in STANY_AKTYWNE]
    for p in koncowe:
        if (unix_z_iso(p.get("updated_at")) or 0.0) < granica:
            del magazyn["pozycje"][p["id"]]
    koncowe = sorted((p for p in magazyn["pozycje"].values() if p["state"] not in STANY_AKTYWNE), key=lambda p: p.get("updated_at") or "")
    for p in koncowe[: max(0, len(koncowe) - kolejka.history_limit)]:
        del magazyn["pozycje"][p["id"]]
    magazyn["wstrzymane"] = {k: w for k, w in magazyn["wstrzymane"].items() if (unix_z_iso(w.get("od")) or 0.0) >= granica}
    # Decyzja, której przygotowawca od doby jej nie potwierdził (np. przestał działać), nie wisi w widoku.
    magazyn["decyzje"] = {k: d for k, d in magazyn["decyzje"].items() if (unix_z_iso(d.get("seen_at")) or 0.0) >= teraz_unix - kolejka.expire_after_s}


# --- zdarzenia dziennika kolejki napraw ------------------------------------------------------------


def _zdarzenie(poziom: str, zdarzenie: str, p: dict[str, Any], wynik: str, komunikat: str | None = None, zrodlo: str = "kolejka", **dodatkowe: Any) -> None:
    """Zdarzenie kolejki w dzienniku akcji: pola istniejących wpisów (`akcja`, `serwer`, `cel`, `zrodlo`, `wynik`, `zdarzenie`, `komunikat`) bez zmian,
    nowe pola (`kolejka`, `przygotowawca` i pola zdarzenia) tylko dopisane; puste wartości nie trafiają do wpisu."""
    dziennik.akcja(
        poziom, akcja=p["action"], serwer=p["server"], cel=p["target"], zrodlo=zrodlo, wynik=wynik, zdarzenie=zdarzenie, komunikat=komunikat,
        kolejka=p["id"], przygotowawca=p["preparer"], **{k: v for k, v in dodatkowe.items() if v is not None},
    )


def _przejdz(p: dict[str, Any], stan: str, teraz_unix: float) -> None:
    if stan not in PRZEJSCIA[p["state"]]:
        raise BladAkcji("cel-zmienil-sie", f"Naprawa ma już stan „{ETYKIETY_STANOW[p['state']]}”, więc nie można jej zmienić na „{ETYKIETY_STANOW[stan]}”. Odśwież listę.")
    p["state"] = stan
    p["updated_at"] = iso(teraz_unix)


def _wycofaj_w_magazynie(p: dict[str, Any], powod: str, teraz_unix: float, komunikat: str | None = None) -> None:
    _przejdz(p, WITHDRAWN, teraz_unix)
    p["withdrawn_reason"] = powod
    if komunikat:
        p["withdrawn_message"] = komunikat
    _zdarzenie("info", "naprawa-wycofana", p, "ok", komunikat or powod, powod=powod)


# --- uzgodnienie propozycji z pozycjami --------------------------------------------------------------


def _nowa_pozycja(propozycja: Propozycja, teraz_unix: float, wygasa_s: int, proba: int) -> dict[str, Any]:
    plan = dict(propozycja.plan)
    cofniecie = plan.get("undo")
    if isinstance(cofniecie, dict) and str(cofniecie.get("action", "")).startswith("repair-"):
        # Cofnięcie nie może wywołać akcji samej kolejki (pętla zatwierdzeń).
        plan["undo"], plan["undo_reason"] = None, "Cofnięcie tej naprawy nie jest dostępne."
    return {
        "id": _identyfikator(propozycja.klucz(), teraz_unix), "key": propozycja.klucz(), "preparer": propozycja.preparer, "alarm_id": propozycja.alarm_id,
        "server": propozycja.server, "action": propozycja.action, "target": propozycja.target, "name": propozycja.name, "problem": propozycja.problem,
        "kind": propozycja.kind, "area": propozycja.area, "cause": propozycja.cause, "plan": plan, "state": READY, "attempt": proba,
        "prepared_at": iso(teraz_unix), "expires_at": iso(teraz_unix + wygasa_s), "updated_at": iso(teraz_unix),
        "approval": None, "run": None, "undo_run": None, "withdrawn_reason": None,
    }


def _ostatnia_nieudana(magazyn: dict[str, Any], klucz: str) -> dict[str, Any] | None:
    nieudane = [p for p in magazyn["pozycje"].values() if p.get("key") == klucz and p["state"] == FAILED]
    return max(nieudane, key=lambda p: p.get("updated_at") or "", default=None)


def _identyfikator_decyzji(klucz: str) -> str:
    return "dec-" + hashlib.sha1(klucz.encode("utf-8")).hexdigest()[:12]


def _uzgodnij_decyzje(magazyn: dict[str, Any], decyzje: list[Decyzja], uruchomione: set[str], wylaczone: set[str], teraz_unix: float, wynik: Uzgodnienie) -> None:
    """Decyzje przygotowawców, którzy działali w tym kroku, zastępują ich poprzednie decyzje; decyzje przygotowawców, którzy nie działali, zostają, a wyłączonych znikają."""
    aktualne: dict[str, Decyzja] = {}
    for d in decyzje:
        if d.preparer in uruchomione:
            aktualne.setdefault(d.klucz(), d)
    for klucz, wpis in list(magazyn["decyzje"].items()):
        if klucz not in aktualne and (wpis["preparer"] in uruchomione or wpis["preparer"] in wylaczone):
            del magazyn["decyzje"][klucz]
    for klucz, d in aktualne.items():
        poprzednia = magazyn["decyzje"].get(klucz)
        magazyn["decyzje"][klucz] = {
            "id": _identyfikator_decyzji(klucz), "preparer": d.preparer, "server": d.server, "name": d.name, "problem": d.problem, "reason": d.reason, "kind": d.kind,
            "area": d.area, "alarm_id": d.alarm_id, "since": poprzednia["since"] if poprzednia and poprzednia.get("since") else iso(teraz_unix), "seen_at": iso(teraz_unix),
        }
        if poprzednia is None:
            wynik.decyzje.append(magazyn["decyzje"][klucz])


def uzgodnij(
    ustawienia: Ustawienia, propozycje: list[Propozycja], uruchomione: set[str], teraz_unix: float, wylaczone: set[str] | None = None,
    decyzje: list[Decyzja] | None = None,
) -> Uzgodnienie:
    """Zamienia propozycje przygotowawców, którzy działali w tym kroku (`uruchomione`), w pozycje kolejki.

    Jedna aktywna pozycja na cel (deduplikacja); pozycja `ready`, której problem zniknął, jest wycofywana; pozycja `ready` po `expires_at` wygasa;
    po nieudanej naprawie nowa pozycja dla tego celu powstaje dopiero po zmianie przyczyny albo po `reprepare_after_failure_s` (z numerem próby),
    a odrzucona albo cofnięta — dopiero gdy problem choć raz zniknie (inaczej odrzucona naprawa wracałaby przy każdym kroku).
    `decyzje` to problemy bez bezpiecznej naprawy („Wymaga decyzji”): zapisywane obok pozycji, bez stanów i bez wykonania."""
    kolejka = ustawienia.repair_queue
    wylaczone = wylaczone or set()
    wynik = Uzgodnienie()

    def zmiana(magazyn: dict[str, Any]) -> None:
        _uzgodnij_decyzje(magazyn, decyzje or [], uruchomione, wylaczone, teraz_unix, wynik)
        wedlug_klucza: dict[str, Propozycja] = {}
        for propozycja in propozycje:
            if propozycja.preparer in uruchomione:
                wedlug_klucza.setdefault(propozycja.klucz(), propozycja)
        # Koniec epizodu problemu zwalnia blokadę odrzuconej albo cofniętej naprawy.
        for klucz, wpis in list(magazyn["wstrzymane"].items()):
            if wpis.get("preparer") in uruchomione and klucz not in wedlug_klucza:
                del magazyn["wstrzymane"][klucz]
        aktywne = {p["key"]: p for p in magazyn["pozycje"].values() if p["state"] in STANY_AKTYWNE}
        for p in list(aktywne.values()):
            if p["state"] == READY:
                if (unix_z_iso(p["expires_at"]) or 0.0) <= teraz_unix:
                    _wycofaj_w_magazynie(p, POWOD_WYGASNIECIA, teraz_unix, "Przygotowanie naprawy wygasło, bo nikt jej nie zatwierdził.")
                    wynik.wycofane.append(p)
                    del aktywne[p["key"]]
                elif p["preparer"] in wylaczone:
                    _wycofaj_w_magazynie(p, POWOD_WYLACZENIA, teraz_unix, "Przygotowawca został wyłączony.")
                    wynik.wycofane.append(p)
                    del aktywne[p["key"]]
                elif p["preparer"] in uruchomione and p["key"] not in wedlug_klucza:
                    _wycofaj_w_magazynie(p, POWOD_ZNIKNIECIA, teraz_unix, "Problem zniknął, więc naprawa nie jest już potrzebna.")
                    wynik.wycofane.append(p)
                    del aktywne[p["key"]]
            elif p["state"] == APPROVED and teraz_unix - (unix_z_iso((p.get("approval") or {}).get("at")) or teraz_unix) > LIMIT_ZATWIERDZONEJ_S:
                _zakoncz_bledem(p, "przerwane", "Wykonanie naprawy zostało przerwane (restart usługi albo brak odpowiedzi).", teraz_unix)
                wynik.nieudane.append(p)
                del aktywne[p["key"]]
            elif p["state"] == RUNNING and teraz_unix > (unix_z_iso((p.get("run") or {}).get("verify_until")) or teraz_unix + 1):
                _zakoncz_bledem(p, "weryfikacja-przeterminowana", "Kontrola skutku nie zakończyła się w wyznaczonym czasie.", teraz_unix)
                wynik.nieudane.append(p)
                del aktywne[p["key"]]
        for klucz, propozycja in wedlug_klucza.items():
            istniejaca = aktywne.get(klucz)
            if istniejaca is not None:
                if istniejaca["state"] == READY:
                    # Świeże fakty (lista procesów, dziennik) zamiast stanu sprzed kilku minut; termin wygaśnięcia zostaje od pierwszego przygotowania.
                    istniejaca.update(problem=propozycja.problem, plan=dict(propozycja.plan), cause=propozycja.cause, name=propozycja.name, alarm_id=propozycja.alarm_id)
                continue
            if klucz in magazyn["wstrzymane"]:
                continue
            ostatnia = _ostatnia_nieudana(magazyn, klucz)
            if ostatnia is not None:
                po_czasie = teraz_unix - (unix_z_iso(ostatnia["updated_at"]) or 0.0) >= kolejka.reprepare_after_failure_s
                if not po_czasie and ostatnia.get("cause") == propozycja.cause:
                    continue
            pozycja = _nowa_pozycja(propozycja, teraz_unix, kolejka.expire_after_s, ostatnia.get("attempt", 1) + 1 if ostatnia is not None else 1)
            while pozycja["id"] in magazyn["pozycje"]:
                pozycja["id"] = _identyfikator(klucz + secrets.token_hex(2), teraz_unix)
            magazyn["pozycje"][pozycja["id"]] = pozycja
            wynik.nowe.append(pozycja)
            _zdarzenie(
                "info", "naprawa-przygotowana", pozycja, "ok", pozycja["problem"], alarm=pozycja["alarm_id"], ryzyko=pozycja["plan"].get("risk"),
                nazwa=pozycja["name"], proba=pozycja["attempt"] if pozycja["attempt"] > 1 else None,
            )
            aktywne[klucz] = pozycja

    _zmien(ustawienia, teraz_unix, zmiana)
    return wynik


# --- odczyt ------------------------------------------------------------------------------------


def pozycje(ustawienia: Ustawienia) -> list[dict[str, Any]]:
    """Wszystkie pozycje od najnowszej."""
    with _BLOKADA:
        return sorted(_wczytaj(ustawienia)["pozycje"].values(), key=lambda p: p.get("prepared_at") or "", reverse=True)


def nieudane_do_alarmu(ustawienia: Ustawienia, teraz_unix: float) -> list[dict[str, Any]]:
    """Naprawy nieudane (stan `failed`) z ostatniej doby (`expire_after_s`), których porażka nie została rozwiązana: alarm krytyczny `naprawa-nieudana`.

    Porażka przestaje być alarmem, gdy naprawa została cofnięta (stan `reverted`), gdy późniejsza pozycja tego samego celu została zweryfikowana albo cofnięta, albo gdy minęła doba.
    Wynik od najnowszej; przy wyłączonej kolejce pusty."""
    kolejka = ustawienia.repair_queue
    if not kolejka.enabled:
        return []
    wszystkie = pozycje(ustawienia)
    rozwiazane = {p["key"]: p["prepared_at"] for p in wszystkie if p["state"] in (VERIFIED, REVERTED)}
    wynik = []
    for p in wszystkie:
        if p["state"] != FAILED or teraz_unix - (unix_z_iso(p.get("updated_at")) or 0.0) >= kolejka.expire_after_s:
            continue
        if rozwiazane.get(p["key"], "") > p["prepared_at"]:
            continue
        wynik.append(p)
    return sorted(wynik, key=lambda p: p.get("updated_at") or "", reverse=True)


def pozycja(ustawienia: Ustawienia, identyfikator: str) -> dict[str, Any] | None:
    with _BLOKADA:
        return _wczytaj(ustawienia)["pozycje"].get(identyfikator)


def _wymagaj(_: Ustawienia, magazyn: dict[str, Any], identyfikator: Any) -> dict[str, Any]:
    p = magazyn["pozycje"].get(identyfikator) if isinstance(identyfikator, str) else None
    if p is None:
        raise BladAkcji("cel-zmienil-sie", "Tej naprawy nie ma już w kolejce (wygasła albo została usunięta z historii). Odśwież listę.")
    return p


def przygotowawca_wlaczony(ustawienia: Ustawienia, identyfikator: str) -> bool:
    """Włącznik przygotowawcy: nadpisanie zapisane przyciskiem w widoku, a bez niego wartość startowa z ustawień (`repair_queue.preparers`)."""
    with _BLOKADA:
        nadpisanie = _wczytaj(ustawienia)["przygotowawcy"].get(identyfikator)
    return nadpisanie if nadpisanie is not None else ustawienia.repair_queue.przygotowawca(identyfikator).enabled


def przygotowawcy(ustawienia: Ustawienia) -> list[dict[str, Any]]:
    """Lista wszystkich znanych przygotowawców z wartością startową, nadpisaniem i skutecznym włącznikiem."""
    with _BLOKADA:
        nadpisania = _wczytaj(ustawienia)["przygotowawcy"]
    wynik = []
    for identyfikator in sorted(PRZYGOTOWAWCY_KOLEJKI):
        domyslny = ustawienia.repair_queue.przygotowawca(identyfikator).enabled
        wynik.append({"id": identyfikator, "enabled": nadpisania.get(identyfikator, domyslny), "default_enabled": domyslny, "overridden": identyfikator in nadpisania})
    return wynik


def _skrot(p: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in p.items() if k not in ("key",)}


POWODY_BEZ_DECYZJI = ("odrzucona", "cofnieta")


def decyzje(ustawienia: Ustawienia) -> list[dict[str, Any]]:
    """„Wymaga decyzji”: problemy bez bezpiecznej naprawy zgłoszone przez przygotowawców oraz naprawy wycofane po odmowie przy zatwierdzaniu (z powodem odmowy).

    Pozycja odrzucona albo cofnięta przez właściciela nie jest decyzją: to jego wybór. Wynik od najstarszej."""
    with _BLOKADA:
        magazyn = _wczytaj(ustawienia)
    wynik = [{k: v for k, v in d.items() if k != "seen_at"} for d in magazyn["decyzje"].values()]
    for klucz, w in magazyn["wstrzymane"].items():
        if w.get("powod") in POWODY_BEZ_DECYZJI or not w.get("reason"):
            continue
        wynik.append({
            "id": _identyfikator_decyzji(klucz), "preparer": w.get("preparer"), "server": w.get("server"), "name": w.get("name") or "Wymaga decyzji", "problem": w.get("problem") or "",
            "reason": w["reason"], "kind": w.get("kind") or "", "area": w.get("area"), "alarm_id": w.get("alarm_id"), "since": w.get("od"),
        })
    return sorted(wynik, key=lambda d: d.get("since") or "")


def sekcja_stanu(ustawienia: Ustawienia, teraz_unix: float, wlaczona: bool | None = None) -> dict[str, Any]:
    """Sekcja `repair_queue` stanu serwera: pozycje aktywne (`ready`, `approved`, `running`) i ostatnie zakończone (do `LIMIT_POZYCJI_W_STANIE`), liczniki i przygotowawcy.

    Gdy kolejka jest wyłączona w ustawieniach, sekcja niesie tylko `enabled: false` (pozycje z dawnych uruchomień nie są pokazywane jako do zatwierdzenia)."""
    kolejka = ustawienia.repair_queue
    wlaczona = kolejka.enabled if wlaczona is None else wlaczona
    if not wlaczona:
        return {"dostepne": True, "enabled": False, "ready": [], "running": [], "recent": [], "decisions": [], "counts": dict.fromkeys(STANY, 0), "preparers": przygotowawcy(ustawienia),
                "generated": iso(teraz_unix)}
    wszystkie = pozycje(ustawienia)
    aktywne = [p for p in wszystkie if p["state"] in (READY, APPROVED, RUNNING)]
    koncowe = sorted((p for p in wszystkie if p["state"] not in STANY_AKTYWNE), key=lambda p: p.get("updated_at") or "", reverse=True)
    return {
        "dostepne": True, "enabled": True,
        "ready": [_skrot(p) for p in sorted((p for p in aktywne if p["state"] == READY), key=lambda p: p["prepared_at"])],
        "running": [_skrot(p) for p in aktywne if p["state"] in (APPROVED, RUNNING)],
        "recent": [_skrot(p) for p in koncowe[:LIMIT_POZYCJI_W_STANIE]],
        "decisions": decyzje(ustawienia),
        "counts": {stan: sum(1 for p in wszystkie if p["state"] == stan) for stan in STANY},
        "preparers": przygotowawcy(ustawienia),
        "check_interval_s": kolejka.check_interval_s, "expire_after_s": kolejka.expire_after_s, "generated": iso(teraz_unix),
    }


def polacz_z_alarmami(alarmy: Any, sekcja: dict[str, Any]) -> None:
    """Alarm powiązany z pozycją dostaje pole `naprawa` ({id, state, name}): karta alarmu pokazuje „Zatwierdź naprawę: <nazwa>” i stan pozycji.
    Przy kilku pozycjach tego samego alarmu liczy się najbardziej aktywna (gotowa, potem w toku)."""
    if not isinstance(alarmy, list) or not sekcja.get("enabled"):
        return
    wedlug_alarmu: dict[str, dict[str, Any]] = {}
    for p in [*sekcja["ready"], *sekcja["running"]]:
        if p.get("alarm_id"):
            wedlug_alarmu.setdefault(p["alarm_id"], p)
    for alarm in alarmy:
        if not isinstance(alarm, dict):
            continue
        p = wedlug_alarmu.get(alarm.get("id"))
        if p is not None:
            alarm["naprawa"] = {"id": p["id"], "state": p["state"], "name": p["name"]}


# --- zatwierdzenie i wykonanie (wołane przez `akcje`, nie wykonuje niczego samo) -------------------------


def sprawdz_do_zatwierdzenia(ustawienia: Ustawienia, identyfikator: str, serwer: str, akcja: str, cel: dict[str, Any], teraz_unix: float) -> dict[str, Any]:
    """Sprawdza, czy pozycja jest gotowa i dotyczy dokładnie tej akcji, tego celu i tego serwera (odczyt, bez zmiany stanu); zwraca pozycję."""
    with _BLOKADA:
        return _sprawdz(ustawienia, _wczytaj(ustawienia), identyfikator, serwer, akcja, cel, teraz_unix)


def _sprawdz(ustawienia: Ustawienia, magazyn: dict[str, Any], identyfikator: str, serwer: str, akcja: str, cel: dict[str, Any], teraz_unix: float) -> dict[str, Any]:
    if not ustawienia.repair_queue.enabled:
        raise BladAkcji("cel-niedozwolony", "Kolejka napraw jest wyłączona na tym serwerze.")
    p = _wymagaj(ustawienia, magazyn, identyfikator)
    if p["state"] != READY:
        raise BladAkcji("cel-zmienil-sie", f"Ta naprawa ma już stan „{ETYKIETY_STANOW[p['state']]}”. Odśwież listę.")
    if (unix_z_iso(p["expires_at"]) or 0.0) <= teraz_unix:
        raise BladAkcji("cel-zmienil-sie", "Przygotowanie tej naprawy wygasło. Odśwież listę: jeśli problem trwa, zostanie przygotowana od nowa.")
    if (p["server"], p["action"], p["target"]) != (serwer, akcja, cel):
        raise BladAkcji("cel-zmienil-sie", "Pozycja kolejki dotyczy innej naprawy niż ta, którą zatwierdzono. Odśwież listę.")
    return p


def zatwierdz(
    ustawienia: Ustawienia, identyfikator: str, serwer: str, akcja: str, cel: dict[str, Any], zatwierdzil: str, tryb: str, teraz_unix: float, zrodlo: str,
) -> dict[str, Any]:
    """`ready` → `approved`: zapisuje, kto i kiedy zatwierdził (opis sesji, tryb `single` albo `bulk`); wykonanie naprawy zostaje po stronie `akcje`."""
    if tryb not in TRYBY_ZATWIERDZENIA:
        raise BladAkcji("zle-zadanie", "Tryb zatwierdzenia musi być pojedynczy (single) albo zbiorczy (bulk).")

    def zmiana(magazyn: dict[str, Any]) -> dict[str, Any]:
        p = _sprawdz(ustawienia, magazyn, identyfikator, serwer, akcja, cel, teraz_unix)
        _przejdz(p, APPROVED, teraz_unix)
        p["approval"] = {"by": zatwierdzil or "sesja bez opisu", "at": iso(teraz_unix), "mode": tryb, "source": zrodlo}
        _zdarzenie("uwaga", "naprawa-zatwierdzona", p, "ok", None, zrodlo=zrodlo, zatwierdzil=p["approval"]["by"], tryb=tryb)
        return dict(p)

    return _zmien(ustawienia, teraz_unix, zmiana)


def uruchomiona(ustawienia: Ustawienia, identyfikator: str, komunikat: str, skutek: str | None, teraz_unix: float, baza: dict[str, Any] | None = None) -> dict[str, Any]:
    """`approved` → `running`: akcja wykonała się bez błędu; kontrola skutku trwa (do `verify_until`). `baza` to odczyty z chwili końca akcji (np. licznik restartów),
    z którymi weryfikator porównuje stan później."""
    def zmiana(magazyn: dict[str, Any]) -> dict[str, Any]:
        p = _wymagaj(ustawienia, magazyn, identyfikator)
        _przejdz(p, RUNNING, teraz_unix)
        okna = [float(k.get("deadline_s") or 0) for k in p["plan"].get("verify", []) if isinstance(k, dict)]
        domyslne = float(ustawienia.repair_queue.verify_defaults.deadline_s)
        p["run"] = {
            "started_at": (p.get("approval") or {}).get("at") or iso(teraz_unix), "action_finished_at": iso(teraz_unix), "finished_at": None,
            "message": komunikat, "effect": skutek, "checks": [], "baseline": dict(baza or {}),
            "verify_until": iso(teraz_unix + max([*okna, domyslne]) + MARGINES_KONTROLI_S),
        }
        return dict(p)

    return _zmien(ustawienia, teraz_unix, zmiana)


def zakoncz(ustawienia: Ustawienia, identyfikator: str, passed: bool, kontrole: list[dict[str, Any]], komunikat: str | None, teraz_unix: float, zrodlo: str = "kolejka") -> dict[str, Any]:
    """`running` → `verified` (wszystkie kontrole skutku przeszły) albo `failed` (kontrola nie przeszła w terminie); zapis zdarzenia `weryfikacja`."""
    def zmiana(magazyn: dict[str, Any]) -> dict[str, Any]:
        p = _wymagaj(ustawienia, magazyn, identyfikator)
        _przejdz(p, VERIFIED if passed else FAILED, teraz_unix)
        run = p.setdefault("run", {}) or {}
        p["run"] = run
        run.update(finished_at=iso(teraz_unix), checks=kontrole)
        if not passed:
            run["failure"] = komunikat
        _zdarzenie("info" if passed else "ostrzezenie", "weryfikacja", p, "ok" if passed else "blad", komunikat, zrodlo=zrodlo, kontrole=kontrole)
        return dict(p)

    return _zmien(ustawienia, teraz_unix, zmiana)


def _zakoncz_bledem(p: dict[str, Any], kod: str, komunikat: str, teraz_unix: float, baza: dict[str, Any] | None = None) -> None:
    """Pozycja w trakcie wykonania kończy się niepowodzeniem: `approved` przechodzi przez `running` do `failed` (zgodnie z maszyną stanów). `baza` to odczyty z chwili końca
    akcji (np. numer przebiegu z zapisem do cofnięcia): nieudana naprawa też bywa cofana, więc zapis zostaje przy pozycji."""
    if p["state"] == APPROVED:
        _przejdz(p, RUNNING, teraz_unix)
    _przejdz(p, FAILED, teraz_unix)
    run = p.get("run") or {"started_at": (p.get("approval") or {}).get("at") or iso(teraz_unix), "checks": []}
    run.update(finished_at=iso(teraz_unix), message=run.get("message") or komunikat, failure=komunikat, error_code=kod)
    if baza:
        run["baseline"] = {**(run.get("baseline") or {}), **baza}
    p["run"] = run
    _zdarzenie("ostrzezenie", "weryfikacja", p, "blad", komunikat, kontrole=run.get("checks") or [], kod=kod)


def niepowodzenie(ustawienia: Ustawienia, identyfikator: str, kod: str, komunikat: str, teraz_unix: float, baza: dict[str, Any] | None = None) -> dict[str, Any]:
    """Akcja zgłosiła błąd wykonania (`blad-wykonania`) albo kontrola skutku się nie powiodła: pozycja kończy w stanie `failed`."""
    def zmiana(magazyn: dict[str, Any]) -> dict[str, Any]:
        p = _wymagaj(ustawienia, magazyn, identyfikator)
        _zakoncz_bledem(p, kod, komunikat, teraz_unix, baza)
        return dict(p)

    return _zmien(ustawienia, teraz_unix, zmiana)


def wycofaj(ustawienia: Ustawienia, identyfikator: str, powod: str, komunikat: str, teraz_unix: float) -> dict[str, Any]:
    """`ready` albo `approved` → `withdrawn` (np. `cel-zmienil-sie` przy ponownej walidacji celu)."""
    def zmiana(magazyn: dict[str, Any]) -> dict[str, Any]:
        p = _wymagaj(ustawienia, magazyn, identyfikator)
        _wycofaj_w_magazynie(p, powod, teraz_unix, komunikat)
        return dict(p)

    return _zmien(ustawienia, teraz_unix, zmiana)


def wycofaj_po_odmowie(ustawienia: Ustawienia, identyfikator: str, kod: str, komunikat: str, teraz_unix: float) -> dict[str, Any]:
    """Przygotowanie naprawy przy zatwierdzaniu odmówiło (`cel-niedozwolony`, `cel-zmienil-sie`): pozycja `ready` jest wycofywana z powodem odmowy i
    nie wraca, dopóki problem nie zniknie (inaczej ta sama odmowa powtarzałaby się co krok). Powód widać w „Wymaga decyzji”."""
    def zmiana(magazyn: dict[str, Any]) -> dict[str, Any]:
        p = _wymagaj(ustawienia, magazyn, identyfikator)
        _wycofaj_w_magazynie(p, kod, teraz_unix, komunikat)
        magazyn["wstrzymane"][p["key"]] = {
            "od": iso(teraz_unix), "powod": kod, "preparer": p["preparer"], "reason": komunikat, "problem": p["problem"], "name": p["name"], "kind": p.get("kind"),
            "area": p.get("area"), "alarm_id": p.get("alarm_id"), "server": p["server"],
        }
        return dict(p)

    return _zmien(ustawienia, teraz_unix, zmiana)


def odrzuc(ustawienia: Ustawienia, identyfikator: str, teraz_unix: float, zrodlo: str = "kolejka") -> dict[str, Any]:
    """Odrzucenie przez właściciela: `ready` → `withdrawn` z powodem „odrzucona”; naprawa nie wraca, dopóki problem nie zniknie i nie pojawi się ponownie."""
    def zmiana(magazyn: dict[str, Any]) -> dict[str, Any]:
        p = _wymagaj(ustawienia, magazyn, identyfikator)
        if p["state"] != READY:
            raise BladAkcji("cel-zmienil-sie", f"Ta naprawa ma już stan „{ETYKIETY_STANOW[p['state']]}”, więc nie można jej odrzucić. Odśwież listę.")
        _wycofaj_w_magazynie(p, POWOD_ODRZUCENIA, teraz_unix, "Naprawa odrzucona przez właściciela.")
        magazyn["wstrzymane"][p["key"]] = {"od": iso(teraz_unix), "powod": POWOD_ODRZUCENIA, "preparer": p["preparer"]}
        return dict(p)

    return _zmien(ustawienia, teraz_unix, zmiana)


def mozna_cofnac(p: dict[str, Any]) -> str | None:
    """Powód, dla którego pozycji nie da się cofnąć; None, gdy `Cofnij` jest dostępne (stan `verified` albo `failed`, istnieje cofnięcie, jeszcze nie cofano)."""
    if p["state"] not in (VERIFIED, FAILED):
        return f"Cofnąć można tylko naprawę zweryfikowaną albo nieudaną (ta ma stan „{ETYKIETY_STANOW[p['state']]}”)."
    cofniecie = p["plan"].get("undo")
    if not isinstance(cofniecie, dict) or not isinstance(cofniecie.get("action"), str) or not isinstance(cofniecie.get("target"), dict):
        return p["plan"].get("undo_reason") or "Ta naprawa nie ma cofnięcia."
    cofanie = p.get("undo_run")
    if cofanie and cofanie.get("ok") is not False:
        return "Cofnięcie tej naprawy już wykonano albo trwa."
    return None


def rozpocznij_cofniecie(ustawienia: Ustawienia, identyfikator: str, teraz_unix: float) -> dict[str, Any]:
    def zmiana(magazyn: dict[str, Any]) -> dict[str, Any]:
        p = _wymagaj(ustawienia, magazyn, identyfikator)
        powod = mozna_cofnac(p)
        if powod:
            raise BladAkcji("cel-niedozwolony", powod)
        p["undo_run"] = {"started_at": iso(teraz_unix), "finished_at": None, "ok": None, "message": None, "checks": []}
        p["updated_at"] = iso(teraz_unix)
        return dict(p)

    return _zmien(ustawienia, teraz_unix, zmiana)


def zakoncz_cofniecie(
    ustawienia: Ustawienia, identyfikator: str, ok: bool, kontrole: list[dict[str, Any]], komunikat: str, teraz_unix: float, zrodlo: str = "kolejka", akcja: str | None = None,
) -> dict[str, Any]:
    """Wynik cofnięcia: `ok` (akcja cofająca przeszła i jej kontrole skutku też) → `reverted`; w przeciwnym razie pozycja zostaje w stanie, a wynik cofnięcia jest zapisany."""
    def zmiana(magazyn: dict[str, Any]) -> dict[str, Any]:
        p = _wymagaj(ustawienia, magazyn, identyfikator)
        undo = p.get("undo_run") or {"started_at": iso(teraz_unix), "checks": []}
        undo.update(finished_at=iso(teraz_unix), ok=ok, message=komunikat, checks=kontrole)
        p["undo_run"] = undo
        p["updated_at"] = iso(teraz_unix)
        if ok:
            _przejdz(p, REVERTED, teraz_unix)
            magazyn["wstrzymane"][p["key"]] = {"od": iso(teraz_unix), "powod": "cofnieta", "preparer": p["preparer"]}
        _zdarzenie("info" if ok else "ostrzezenie", "cofniecie", p, "ok" if ok else "blad", komunikat, zrodlo=zrodlo, kontrole=kontrole, akcja_cofajaca=akcja)
        return dict(p)

    return _zmien(ustawienia, teraz_unix, zmiana)


def przelacz_przygotowawce(ustawienia: Ustawienia, identyfikator: str, wlaczony: bool, teraz_unix: float) -> None:
    """Zapisuje nadpisanie włącznika przygotowawcy w danych kolejki (nie w `settings.json`). Wyłączenie wyłącza tylko przygotowywanie, niczego nie wykonuje."""
    if identyfikator not in PRZYGOTOWAWCY_KOLEJKI:
        raise BladAkcji("zle-zadanie", "Nie znam takiego przygotowawcy napraw.")

    def zmiana(magazyn: dict[str, Any]) -> None:
        magazyn["przygotowawcy"][identyfikator] = wlaczony

    _zmien(ustawienia, teraz_unix, zmiana)


# --- sprawdzenie pozycji dla okna potwierdzenia ----------------------------------------------------


def opis_okna(p: dict[str, Any]) -> list[tuple[str, str]]:
    """Szczegóły do okna potwierdzenia: problem, polecenie, kontrole skutku, cofnięcie i ryzyko dokładnie tak, jak zapisano je przy przygotowaniu."""
    plan = p["plan"]
    kontrole = "; ".join(
        f"{k.get('name')}: {k.get('expected')}" + (f" (po {int(k['settle_s'])} s, do {int(k['deadline_s'])} s)" if k.get("deadline_s") else "")
        for k in plan.get("verify", []) if isinstance(k, dict)
    ) or "brak"
    cofniecie = (plan.get("undo") or {}).get("description") if isinstance(plan.get("undo"), dict) else None
    szczegoly = [("Problem", p["problem"]), ("Naprawa", p["name"]), ("Polecenie", str(plan.get("command") or "")), ("Kontrola skutku", kontrole),
                 ("Cofnięcie", cofniecie or plan.get("undo_reason") or "brak")]
    if plan.get("preconditions"):
        szczegoly.append(("Warunki", "; ".join(str(w) for w in plan["preconditions"])))
    if p.get("attempt", 1) > 1:
        szczegoly.append(("Próba", f"druga albo kolejna ({p['attempt']}): poprzednia naprawa tego celu się nie powiodła"))
    return szczegoly


def opis_pozycji(p: dict[str, Any]) -> OpisAkcji:
    plan = p["plan"]
    return OpisAkcji(
        f"Zatwierdzić naprawę „{p['name']}”?", [str(plan.get("command") or p["name"])], plan.get("risk") if plan.get("risk") in RYZYKA else "srednie",
        str(plan.get("risk_reason") or "ryzyko oceniono przy przygotowaniu naprawy"), "tak" if isinstance(plan.get("undo"), dict) else "nie",
        (plan.get("undo") or {}).get("description") if isinstance(plan.get("undo"), dict) else str(plan.get("undo_reason") or "Tej naprawy nie da się cofnąć."),
        opis_okna(p),
    )


# --- krok przygotowywania w pętli stanu ---------------------------------------------------------------


class PrzygotowanieNapraw:
    """Krok przygotowywania napraw po każdej próbce stanu serwera: uruchamia włączonych przygotowawców (tylko odczyt stanu) i uzgadnia ich propozycje z pozycjami.

    Moduł nie ma dostępu do wykonania: przygotowawcy dostają kontekst i stan, a oddają `Propozycja`; nic tu nie woła `wykonaj_lokalnie`. Problem musi trwać
    `condition_min_age_s`, zanim powstanie pozycja (usługa po chwili wstaje sama dzięki `Restart=always`, więc kolejka nie wyprzedza systemd). Błąd jednego
    przygotowawcy zostaje w dzienniku, nie zatrzymuje pozostałych i nie wycofuje jego pozycji."""

    def __init__(self, przygotowawcy: dict[str, Callable[[Any, dict[str, Any], dict[str, Any]], list[Propozycja | Decyzja]]] | None = None) -> None:
        self._przygotowawcy = przygotowawcy
        self._widziane: dict[str, float] = {}
        self._ostatni_krok = 0.0

    def przygotowawcy(self) -> dict[str, Callable[[Any, dict[str, Any], dict[str, Any]], list[Propozycja | Decyzja]]]:
        if self._przygotowawcy is not None:
            return self._przygotowawcy
        from . import repair_preparers  # noqa: PLC0415 — rejestr przygotowawców importuje moduły stanu, a te nie mogą importować kolejki w drugą stronę

        return repair_preparers.PRZYGOTOWAWCY

    def krok(self, k: Any, stan: dict[str, Any], teraz_unix: float | None = None, wymus: bool = False) -> Uzgodnienie | None:
        ustawienia: Ustawienia = k.ustawienia
        kolejka = ustawienia.repair_queue
        teraz = k.teraz_unix() if teraz_unix is None else teraz_unix
        if not kolejka.enabled or (not wymus and teraz - self._ostatni_krok < kolejka.check_interval_s):
            return None
        self._ostatni_krok = teraz
        uruchomione: set[str] = set()
        wylaczone: set[str] = set()
        surowe: list[Propozycja | Decyzja] = []
        for identyfikator, przygotuj in self.przygotowawcy().items():
            if not przygotowawca_wlaczony(ustawienia, identyfikator):
                wylaczone.add(identyfikator)
                continue
            try:
                surowe += przygotuj(k, stan, dict(kolejka.przygotowawca(identyfikator).opcje))
            except Exception as blad:  # noqa: BLE001 — błąd jednego przygotowawcy nie zatrzymuje pozostałych ani nie wycofuje jego pozycji
                dziennik.blad_zrodla(f"przygotowawca-{identyfikator}", blad)
                continue
            uruchomione.add(identyfikator)
        with _BLOKADA:
            magazyn = _wczytaj(ustawienia)
        istniejace = {p["key"] for p in magazyn["pozycje"].values() if p["state"] in STANY_AKTYWNE} | set(magazyn["decyzje"])
        propozycje: list[Propozycja] = []
        decyzje_widoczne: list[Decyzja] = []
        aktualne: set[str] = set()
        for wpis in surowe:
            klucz = wpis.klucz()
            aktualne.add(klucz)
            pierwszy = self._widziane.setdefault(klucz, teraz)
            if klucz in istniejace or teraz - pierwszy >= kolejka.condition_min_age_s:
                (decyzje_widoczne if isinstance(wpis, Decyzja) else propozycje).append(wpis)  # type: ignore[arg-type]
        # Problem, którego przy tym kroku nie ma, zaczyna odliczanie od nowa, gdy wróci; wpisy przygotowawców, którzy nie działali, zostają.
        for klucz in [k_ for k_ in self._widziane if k_ not in aktualne]:
            del self._widziane[klucz]
        return uzgodnij(ustawienia, propozycje, uruchomione, teraz, wylaczone, decyzje_widoczne)


def zapisz_kontrole(ustawienia: Ustawienia, identyfikator: str, kontrole: list[dict[str, Any]], teraz_unix: float) -> None:
    """Zaobserwowane wartości kontroli w trakcie oczekiwania (stan `running` bez zmian): widok pokazuje, na co kolejka jeszcze czeka."""
    def zmiana(magazyn: dict[str, Any]) -> None:
        p = magazyn["pozycje"].get(identyfikator)
        if p is not None and p["state"] == RUNNING and isinstance(p.get("run"), dict):
            p["run"]["checks"] = kontrole
            p["run"]["last_check_at"] = iso(teraz_unix)

    _zmien(ustawienia, teraz_unix, zmiana)
