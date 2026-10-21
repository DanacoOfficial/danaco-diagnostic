"""Kontrakt weryfikacji skutku napraw: wynik `skutek` akcji, zapis wyniku w historii i weryfikator akcji.

Każda akcja, która może trafić do kolejki napraw, ma weryfikator `verify(kontekst, przebieg) → WynikWeryfikacji`. Stan „zweryfikowana”
powstaje wyłącznie po `passed=True`. Sama akcja zgłasza dodatkowo `skutek` (`ok`, `czesciowo`, `brak`) znany w chwili jej końca, żeby
w historii nie pojawiało się fałszywe „ok” przy naprawie, która nic nie naprawiła (audyt napraw, rozdz. 5.1 W1 i 5.3).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

SKUTEK_OK = "ok"
SKUTEK_CZESCIOWO = "czesciowo"
SKUTEK_BRAK = "brak"
SKUTKI = (SKUTEK_OK, SKUTEK_CZESCIOWO, SKUTEK_BRAK)
# Zapis w dzienniku akcji: `ok`, `czesciowo` albo `blad:<kod>`; brak skutku jest błędem naprawy, a nie odmową.
KOD_BRAKU_SKUTKU = "brak-skutku"
# Kody `BladAkcji`, które oznaczają naprawę wykonaną, ale nieudaną; pozostałe kody to odmowy (zła walidacja, zmiana celu, brak uprawnienia).
KODY_BLEDOW_WYKONANIA = frozenset({"blad-wykonania"})


def skutek_z_wyniku(wynik: dict[str, Any] | None) -> str | None:
    """Skutek zgłoszony przez akcję; wartość spoza słownika jest ignorowana (nieznany skutek nie może udawać sukcesu)."""
    skutek = wynik.get("skutek") if isinstance(wynik, dict) else None
    return skutek if skutek in SKUTKI else None


def wynik_zapisu(wynik: dict[str, Any] | None) -> str:
    """Wartość pola `wynik` wpisu `wykonanie`: `ok` (także gdy akcja nie zgłasza skutku), `czesciowo` albo `blad:brak-skutku`."""
    skutek = skutek_z_wyniku(wynik)
    if skutek == SKUTEK_CZESCIOWO:
        return "czesciowo"
    if skutek == SKUTEK_BRAK:
        return f"blad:{KOD_BRAKU_SKUTKU}"
    return "ok"


def wynik_odmowy(kod: str) -> str:
    """Zapis nieudanego wykonania: `blad:<kod>` dla błędu wykonania (W5), `odmowa:<kod>` dla odmowy."""
    return f"blad:{kod}" if kod in KODY_BLEDOW_WYKONANIA else f"odmowa:{kod}"


def skutek_z_liczb(wymagane: int, osiagniete: int) -> str:
    """`ok` gdy osiągnięto wszystko, `czesciowo` gdy coś, `brak` gdy nic (przy zerze wymaganych — `ok`)."""
    if wymagane <= 0 or osiagniete >= wymagane:
        return SKUTEK_OK
    return SKUTEK_CZESCIOWO if osiagniete > 0 else SKUTEK_BRAK


@dataclass(frozen=True)
class Kontrola:
    """Jedna kontrola skutku: nazwa, oczekiwana i zaobserwowana wartość, wynik."""

    nazwa: str
    oczekiwane: str
    zaobserwowane: str
    ok: bool

    def jako_slownik(self) -> dict[str, Any]:
        return {"nazwa": self.nazwa, "oczekiwane": self.oczekiwane, "zaobserwowane": self.zaobserwowane, "ok": self.ok}


@dataclass
class WynikWeryfikacji:
    """Wynik weryfikatora. `trwa=True` oznacza, że kontrole jeszcze nie osiągnęły stanu końcowego (np. czekanie do `deadline_s`)."""

    passed: bool
    checks: list[Kontrola] = field(default_factory=list)
    trwa: bool = False

    def jako_slownik(self) -> dict[str, Any]:
        return {"passed": self.passed, "trwa": self.trwa, "checks": [c.jako_slownik() for c in self.checks]}


@dataclass
class Przebieg:
    """Co wykonano: dane dla weryfikatora (akcja, cel, serwer, chwila startu i wynik akcji)."""

    akcja: str
    serwer: str
    cel: dict[str, Any]
    start_unix: float
    wynik: dict[str, Any] = field(default_factory=dict)
    kolejka: str | None = None
    # Odczyty z chwili końca akcji (np. licznik restartów), z którymi weryfikator porównuje stan później.
    baza: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Okno:
    """Czas ustalenia i termin kontroli: weryfikacja zaczyna się po `settle_s`, a ostatecznie kończy po `deadline_s` od końca akcji."""

    settle_s: float = 60.0
    deadline_s: float = 180.0


Weryfikator = Callable[[Any, Przebieg], WynikWeryfikacji]
REJESTR_WERYFIKATOROW: dict[str, Weryfikator] = {}
OKNA_WERYFIKACJI: dict[str, Okno] = {}


def okno_pozycji(akcja: str, plan: dict[str, Any], domyslne: Okno) -> Okno:
    """Czas ustalenia i termin kontroli: z planu pozycji (największe `settle_s` i `deadline_s` kontroli), inaczej okno akcji, inaczej wartości domyślne ustawień."""
    kontrole = [k for k in (plan.get("verify") or []) if isinstance(k, dict)]
    bazowe = OKNA_WERYFIKACJI.get(akcja, domyslne)
    settle = max([float(k.get("settle_s") or 0) for k in kontrole], default=bazowe.settle_s)
    deadline = max([float(k.get("deadline_s") or 0) for k in kontrole], default=bazowe.deadline_s)
    return Okno(settle, max(deadline, settle))


def uruchom(k: Any, przebieg: Przebieg, okno: Okno, teraz_unix: float | None = None) -> WynikWeryfikacji:
    """Jedna ocena skutku naprawy: weryfikator ocenia stan teraz (migawka kontroli), a ta funkcja pilnuje czasu.

    `passed` powstaje dopiero po upływie `settle_s` od końca akcji, gdy wszystkie kontrole przechodzą (stabilność, a nie chwilowy stan). Kontrola, która
    nie przechodzi przed `deadline_s`, daje `trwa=True` (oczekiwanie), a po terminie — porażkę. Brak weryfikatora albo błąd odczytu to porażka, nie sukces."""
    from .kontekst import BladZrodla  # noqa: PLC0415 — moduł kontraktu nie zależy od zbieraczy stanu przy imporcie

    teraz = k.teraz_unix() if teraz_unix is None else teraz_unix
    uplynelo = teraz - przebieg.start_unix
    weryfikator = REJESTR_WERYFIKATOROW.get(przebieg.akcja)
    if weryfikator is None:
        return WynikWeryfikacji(False, [Kontrola("weryfikator", "istnieje dla tej akcji", "brak", False)])
    try:
        wynik = weryfikator(k, przebieg)
    except (BladZrodla, OSError, ValueError) as blad:
        wynik = WynikWeryfikacji(False, [Kontrola("odczyt stanu", "odczyt powiódł się", str(blad)[:200], False)])
    wszystkie_ok = bool(wynik.checks) and all(c.ok for c in wynik.checks)
    if wszystkie_ok and uplynelo >= okno.settle_s:
        return WynikWeryfikacji(True, wynik.checks)
    if uplynelo < okno.deadline_s:
        return WynikWeryfikacji(False, wynik.checks, trwa=True)
    return WynikWeryfikacji(False, wynik.checks)


def przebieg_z_pozycji(p: dict[str, Any]) -> Przebieg:
    """Przebieg odtworzony z zapisanej pozycji (wątek weryfikacji po restarcie usługi nie zna pamięci wykonania)."""
    from .kontekst import unix_z_iso  # noqa: PLC0415

    run = p.get("run") or {}
    return Przebieg(
        akcja=p["action"], serwer=p["server"], cel=p["target"], start_unix=unix_z_iso(run.get("action_finished_at")) or unix_z_iso(p.get("updated_at")) or 0.0,
        wynik={"komunikat": run.get("message"), "skutek": run.get("effect")}, kolejka=p["id"], baza=dict(run.get("baseline") or {}),
    )


def komunikat_porazki(kontrole: list[Kontrola]) -> str:
    niezgodne = [c for c in kontrole if not c.ok]
    if not niezgodne:
        return "Kontrole skutku nie zostały ocenione."
    return "; ".join(f"{c.nazwa}: oczekiwano „{c.oczekiwane}”, jest „{c.zaobserwowane}”" for c in niezgodne[:4])


def sprawdz_pozycje(ustawienia: Any, k: Any, pozycja: dict[str, Any], teraz_unix: float | None = None) -> str:
    """Jedna ocena pozycji w stanie `running`: `trwa` (kontrole się zapisują, stan bez zmian), `verified` albo `failed` (zmiana stanu i zdarzenie `weryfikacja`)."""
    from . import repair_queue  # noqa: PLC0415 — kolejka nie zna weryfikacji, a weryfikacja zmienia stan kolejki

    teraz = k.teraz_unix() if teraz_unix is None else teraz_unix
    domyslne = Okno(float(ustawienia.repair_queue.verify_defaults.settle_s), float(ustawienia.repair_queue.verify_defaults.deadline_s))
    wynik = uruchom(k, przebieg_z_pozycji(pozycja), okno_pozycji(pozycja["action"], pozycja["plan"], domyslne), teraz)
    kontrole = [c.jako_slownik() for c in wynik.checks]
    if wynik.trwa:
        repair_queue.zapisz_kontrole(ustawienia, pozycja["id"], kontrole, teraz)
        return "trwa"
    repair_queue.zakoncz(ustawienia, pozycja["id"], wynik.passed, kontrole, None if wynik.passed else komunikat_porazki(wynik.checks), teraz)
    return repair_queue.VERIFIED if wynik.passed else repair_queue.FAILED


# Odczyty bazowe z chwili końca akcji (np. licznik restartów usługi), z którymi weryfikator porównuje stan później: akcja → funkcja (kontekst, cel) → słownik.
BAZY_WERYFIKACJI: dict[str, Callable[[Any, dict[str, Any]], dict[str, Any]]] = {}


def zbierz_baze(k: Any, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    """Odczyty bazowe dla akcji; błąd odczytu nie przerywa naprawy (weryfikator ocenia wtedy bez bazy)."""
    zbierz = BAZY_WERYFIKACJI.get(akcja)
    if zbierz is None:
        return {}
    try:
        return dict(zbierz(k, cel))
    except Exception:  # noqa: BLE001 — brak bazy tylko osłabia porównanie weryfikatora, a naprawa już się wykonała
        return {}
