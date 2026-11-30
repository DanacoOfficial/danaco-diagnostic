# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Kontrakt weryfikacji skutku napraw: wynik `skutek` akcji, zapis wyniku w historii i weryfikator akcji.

Każda akcja, która może trafić do kolejki napraw, ma weryfikator `verify(kontekst, przebieg) → WynikWeryfikacji`. Stan „zweryfikowana”
powstaje wyłącznie po `passed=True`. Sama akcja zgłasza dodatkowo `skutek` (`ok`, `czesciowo`, `brak`) znany w chwili jej końca, żeby
w historii nie pojawiało się fałszywe „ok” przy naprawie, która nic nie naprawiła.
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
    """Zapis nieudanego wykonania: `blad:<kod>` dla błędu wykonania, `odmowa:<kod>` dla odmowy."""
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
    """Wynik weryfikatora. `trwa=True` oznacza, że kontrole jeszcze nie osiągnęły stanu końcowego (np. czekanie do `deadline_s`); `finalny=True` — że niezaliczona kontrola
    jest już rozstrzygnięta (np. kopia zakończona błędem), więc porażka następuje od razu, bez czekania do terminu."""

    passed: bool
    checks: list[Kontrola] = field(default_factory=list)
    trwa: bool = False
    finalny: bool = False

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
    # Chwila zatwierdzenia (początek wykonania): zadanie, które skończyło się przed końcem akcji, ale po zatwierdzeniu, nadal jest wynikiem tej naprawy.
    rozpoczeto_unix: float = 0.0


@dataclass(frozen=True)
class Okno:
    """Czas ustalenia i termin kontroli: weryfikacja zaczyna się po `settle_s`, a ostatecznie kończy po `deadline_s` od końca akcji."""

    settle_s: float = 60.0
    deadline_s: float = 180.0


Weryfikator = Callable[[Any, Przebieg], WynikWeryfikacji]
REJESTR_WERYFIKATOROW: dict[str, Weryfikator] = {}
OKNA_WERYFIKACJI: dict[str, Okno] = {}
# Dodatkowe kontrole wskazane w planie pozycji (`plan.verify_extra`: lista `{id, params}`): dopisują się do wyniku weryfikatora akcji, np. wzrost pamięci dostępnej
# po zakończeniu procesu albo odpowiedź agenta kopii po jego restarcie. Rejestr wypełniają moduły z kontrolami (`repair_verification_system`).
KontrolaDodatkowa = Callable[[Any, "Przebieg", dict[str, Any]], list[Kontrola]]
DODATKOWE_KONTROLE: dict[str, KontrolaDodatkowa] = {}


def okno_pozycji(akcja: str, plan: dict[str, Any], domyslne: Okno) -> Okno:
    """Czas ustalenia i termin kontroli: z planu pozycji (największe `settle_s` i `deadline_s` kontroli), inaczej okno akcji, inaczej wartości domyślne ustawień."""
    kontrole = [k for k in (plan.get("verify") or []) if isinstance(k, dict)]
    bazowe = OKNA_WERYFIKACJI.get(akcja, domyslne)
    settle = max([float(k.get("settle_s") or 0) for k in kontrole], default=bazowe.settle_s)
    deadline = max([float(k.get("deadline_s") or 0) for k in kontrole], default=bazowe.deadline_s)
    return Okno(settle, max(deadline, settle))


def kontrole_dodatkowe(k: Any, przebieg: Przebieg) -> list[Kontrola]:
    """Kontrole z `plan.verify_extra` pozycji (w `przebieg.baza["verify_extra"]`); nieznana kontrola albo błąd odczytu to kontrola niezaliczona, nie pominięta."""
    from .context import BladZrodla  # noqa: PLC0415
    from .authentication import BladAkcji  # noqa: PLC0415

    wynik: list[Kontrola] = []
    for wpis in przebieg.baza.get("verify_extra") or []:
        if not isinstance(wpis, dict) or not isinstance(wpis.get("id"), str):
            continue
        kontrola = DODATKOWE_KONTROLE.get(wpis["id"])
        if kontrola is None:
            wynik.append(Kontrola(wpis["id"], "kontrola istnieje", "brak kontroli o tym identyfikatorze", False))
            continue
        try:
            wynik += kontrola(k, przebieg, dict(wpis.get("params") or {}))
        except (BladZrodla, BladAkcji, OSError, ValueError) as blad:
            wynik.append(Kontrola(wpis["id"], "odczyt powiódł się", str(getattr(blad, "komunikat", blad))[:200], False))
    return wynik


def uruchom(k: Any, przebieg: Przebieg, okno: Okno, teraz_unix: float | None = None) -> WynikWeryfikacji:
    """Jedna ocena skutku naprawy: weryfikator ocenia stan teraz (migawka kontroli), a ta funkcja odmierza czas.

    `passed` powstaje dopiero po upływie `settle_s` od końca akcji, gdy wszystkie kontrole przechodzą (stabilność, a nie chwilowy stan). Kontrola, która
    nie przechodzi przed `deadline_s`, daje `trwa=True` (oczekiwanie), a po terminie — porażkę. Brak weryfikatora albo błąd odczytu to porażka, nie sukces."""
    from .context import BladZrodla  # noqa: PLC0415 — moduł kontraktu nie zależy od zbieraczy stanu przy imporcie
    from .authentication import BladAkcji  # noqa: PLC0415

    teraz = k.teraz_unix() if teraz_unix is None else teraz_unix
    uplynelo = teraz - przebieg.start_unix
    weryfikator = REJESTR_WERYFIKATOROW.get(przebieg.akcja)
    if weryfikator is None:
        return WynikWeryfikacji(False, [Kontrola("weryfikator", "istnieje dla tej akcji", "brak", False)])
    try:
        wynik = weryfikator(k, przebieg)
    except (BladZrodla, BladAkcji, OSError, ValueError) as blad:
        wynik = WynikWeryfikacji(False, [Kontrola("odczyt stanu", "odczyt powiódł się", str(getattr(blad, "komunikat", blad))[:200], False)])
    finalny = bool(getattr(wynik, "finalny", False))
    dodatkowe = kontrole_dodatkowe(k, przebieg)
    if dodatkowe:
        wynik = WynikWeryfikacji(wynik.passed and all(c.ok for c in dodatkowe), [*wynik.checks, *dodatkowe], getattr(wynik, "trwa", False), finalny)
    wszystkie_ok = bool(wynik.checks) and all(c.ok for c in wynik.checks)
    if wszystkie_ok and uplynelo >= okno.settle_s:
        return WynikWeryfikacji(True, wynik.checks)
    if finalny and not wszystkie_ok:
        return WynikWeryfikacji(False, wynik.checks)  # porażka rozstrzygnięta (np. kopia zakończona błędem): bez czekania do terminu
    if uplynelo < okno.deadline_s:
        return WynikWeryfikacji(False, wynik.checks, trwa=True)
    return WynikWeryfikacji(False, wynik.checks)


def przebieg_z_pozycji(p: dict[str, Any]) -> Przebieg:
    """Przebieg odtworzony z zapisanej pozycji (wątek weryfikacji po restarcie usługi nie zna pamięci wykonania)."""
    from .context import unix_z_iso  # noqa: PLC0415

    run = p.get("run") or {}
    plan = p.get("plan") or {}
    # Odczyty bazowe z planu (wartości sprzed naprawy, np. pamięć dostępna) są pod odczytami z końca akcji; kontrole dodatkowe planu idą do weryfikatora w `verify_extra`.
    baza = {**(plan.get("baseline") or {}), **(run.get("baseline") or {}), "alarm_id": p.get("alarm_id")}
    if plan.get("verify_extra"):
        baza["verify_extra"] = plan["verify_extra"]
    return Przebieg(
        akcja=p["action"], serwer=p["server"], cel=p["target"], start_unix=unix_z_iso(run.get("action_finished_at")) or unix_z_iso(p.get("updated_at")) or 0.0,
        wynik={"komunikat": run.get("message"), "skutek": run.get("effect")}, kolejka=p["id"], baza=baza, rozpoczeto_unix=unix_z_iso(run.get("started_at")) or 0.0,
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


# --- weryfikatory akcji kolejki napraw: migawki stanu, czas odmierza `uruchom` ----------------------------------------------------------------


def weryfikator(*akcje: str, okno: Okno | None = None) -> Callable[[Weryfikator], Weryfikator]:
    """Rejestruje weryfikator dla akcji (i, opcjonalnie, jej okno czasu: ustalenie i termin)."""
    def zapisz(funkcja: Weryfikator) -> Weryfikator:
        for akcja in akcje:
            REJESTR_WERYFIKATOROW[akcja] = funkcja
            if okno is not None:
                OKNA_WERYFIKACJI[akcja] = okno
        return funkcja

    return zapisz


def _fabryka_sond(k: Any) -> Any:
    """Sondy testu połączeń dla weryfikacji (testy podstawiają własne): wykonawca poleceń kontekstu i tunel tego serwera."""
    from . import connections as polaczenia  # noqa: PLC0415
    from .access import Dostep  # noqa: PLC0415

    return polaczenia.Sondy(wykonawca=k.wykonawca, tunel=Dostep(k.ustawienia).tunel)


FABRYKA_SOND: Callable[[Any], Any] = _fabryka_sond


def _alarm_zniknal(k: Any, alarm_id: str | None) -> Kontrola | None:
    """Kontrola „alarm zniknął z listy alarmów” (ostatnia próbka stanu); None, gdy pozycja nie ma powiązanego alarmu."""
    from .alert_mutes import KLUCZ_PAMIECI, OstatnieAlarmy  # noqa: PLC0415

    if not alarm_id:
        return None
    ostatnie = k.pamiec(KLUCZ_PAMIECI, OstatnieAlarmy)
    if not ostatnie.zebrano:
        return Kontrola("Alarm", "zniknął z listy alarmów", "brak próbki alarmów po naprawie", False)
    obecny = alarm_id in ostatnie.alarmy
    return Kontrola("Alarm", "zniknął z listy alarmów", "nadal jest na liście" if obecny else "zniknął", not obecny)


def _z_alarmem(k: Any, przebieg: Przebieg, kontrole: list[Kontrola]) -> WynikWeryfikacji:
    alarm = _alarm_zniknal(k, przebieg.baza.get("alarm_id"))
    if alarm is not None:
        kontrole = [*kontrole, alarm]
    return WynikWeryfikacji(all(c.ok for c in kontrole), kontrole)


def _liczba(tekst: Any) -> int | None:
    return int(tekst) if isinstance(tekst, str) and tekst.isdigit() else None


# usługi systemd

def _odczyt_uslugi(k: Any, jednostka: str) -> dict[str, str]:
    from . import units as jednostki  # noqa: PLC0415

    return jednostki.odczytaj_jedna(k, jednostka, ("ActiveState", "SubState", "NRestarts", "Result"))


def _baza_uslugi(k: Any, cel: dict[str, Any]) -> dict[str, Any]:
    return {"NRestarts": _liczba(_odczyt_uslugi(k, cel["jednostka"]).get("NRestarts"))}


@weryfikator("uruchom-usluge", "restart-uslugi", okno=Okno(60.0, 180.0))
def _usluga_dziala(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    w = _odczyt_uslugi(k, przebieg.cel["jednostka"])
    stan = w.get("ActiveState", "?")
    kontrole = [Kontrola("ActiveState", "active", f"{stan}/{w.get('SubState', '?')}", stan == "active")]
    baza, restarty = przebieg.baza.get("NRestarts"), _liczba(w.get("NRestarts"))
    if isinstance(baza, int) and restarty is not None:
        kontrole.append(Kontrola("NRestarts", f"bez wzrostu (≤ {baza})", str(restarty), restarty <= baza))
    return _z_alarmem(k, przebieg, kontrole)


@weryfikator("zatrzymaj-usluge", okno=Okno(5.0, 60.0))
def _usluga_zatrzymana(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    w = _odczyt_uslugi(k, przebieg.cel["jednostka"])
    stan = w.get("ActiveState", "?")
    kontrole = [Kontrola("ActiveState", "inactive", f"{stan}/{w.get('SubState', '?')}", stan in ("inactive", "failed"))]
    baza, restarty = przebieg.baza.get("NRestarts"), _liczba(w.get("NRestarts"))
    if isinstance(baza, int) and restarty is not None:
        kontrole.append(Kontrola("NRestarts", f"bez nowych restartów (≤ {baza})", str(restarty), restarty <= baza))
    return _z_alarmem(k, przebieg, kontrole)


# zadania zaplanowane

@weryfikator("uruchom-zadanie-teraz", okno=Okno(0.0, 900.0))
def _zadanie_uruchomione(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    from . import tasks as zadania  # noqa: PLC0415
    from .context import unix_z_iso  # noqa: PLC0415

    z = zadania.jedno(k, przebieg.cel["jednostka"])
    if z is None:
        return WynikWeryfikacji(False, [Kontrola("Zadanie", "istnieje na serwerze", "nie ma go", False)])
    if z.get("dziala_teraz"):
        return WynikWeryfikacji(False, [Kontrola("Zadanie", "zakończone", "trwa", False)])
    koniec = unix_z_iso(z.get("zakonczono"))
    po_naprawie = koniec is not None and koniec >= (przebieg.rozpoczeto_unix or przebieg.start_unix) - 2
    kontrole = [
        Kontrola("Przebieg zadania", "zakończony po zatwierdzeniu naprawy", z.get("zakonczono") or "brak", po_naprawie),
        Kontrola("Wynik zadania", "sukces", str(z.get("wynik")), po_naprawie and z.get("wynik") == "sukces"),
    ]
    return _z_alarmem(k, przebieg, kontrole)


@weryfikator("wlacz-zadanie", okno=Okno(0.0, 30.0))
def _zadanie_wlaczone(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    from . import tasks as zadania  # noqa: PLC0415

    z = zadania.jedno(k, przebieg.cel["jednostka"])
    if z is None:
        return WynikWeryfikacji(False, [Kontrola("Zadanie", "istnieje na serwerze", "nie ma go", False)])
    kontrole = [
        Kontrola("Timer zadania", "włączony i działa", "włączony" if z.get("wlaczone") else "wyłączony", bool(z.get("wlaczone"))),
        Kontrola("Następne uruchomienie", "ustalone", z.get("nastepne") or "brak", bool(z.get("nastepne"))),
    ]
    return _z_alarmem(k, przebieg, kontrole)


@weryfikator("wylacz-zadanie", okno=Okno(0.0, 30.0))
def _zadanie_wylaczone(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    from . import tasks as zadania  # noqa: PLC0415

    z = zadania.jedno(k, przebieg.cel["jednostka"])
    if z is None:
        return WynikWeryfikacji(False, [Kontrola("Zadanie", "istnieje na serwerze", "nie ma go", False)])
    wylaczone = not z.get("wlaczone") and not z.get("autostart")
    return WynikWeryfikacji(wylaczone, [Kontrola("Timer zadania", "wyłączony", "wyłączony" if wylaczone else "nadal włączony", wylaczone)])


# kontenery

def _baza_kontenera(k: Any, cel: dict[str, Any]) -> dict[str, Any]:
    from . import containers_actions as kontenery_akcje  # noqa: PLC0415

    return {"RestartCount": kontenery_akcje.liczba_restartow(kontenery_akcje._inspekcja(cel["kontener"]))}  # noqa: SLF001


@weryfikator("uruchom-kontener", "restartuj-kontener", okno=Okno(60.0, 180.0))
def _kontener_dziala(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    from . import containers_actions as kontenery_akcje  # noqa: PLC0415

    s = kontenery_akcje._inspekcja(przebieg.cel["kontener"])  # noqa: SLF001
    dziala = kontenery_akcje._dziala(s)  # noqa: SLF001
    kontrole = [Kontrola("Stan kontenera", "działa", kontenery_akcje._status(s) or "nieznany", dziala)]  # noqa: SLF001
    zdrowie = kontenery_akcje.zdrowie(s)
    if zdrowie is not None:
        kontrole.append(Kontrola("Zdrowie kontenera", "healthy", zdrowie, zdrowie == "healthy"))
    else:
        baza, restarty = przebieg.baza.get("RestartCount"), kontenery_akcje.liczba_restartow(s)
        if isinstance(baza, int):
            kontrole.append(Kontrola("Restarty kontenera", f"bez wzrostu (≤ {baza})", str(restarty), restarty <= baza))
    return _z_alarmem(k, przebieg, kontrole)


@weryfikator("zatrzymaj-kontener", okno=Okno(5.0, 60.0))
def _kontener_zatrzymany(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    from . import containers_actions as kontenery_akcje  # noqa: PLC0415

    s = kontenery_akcje._inspekcja(przebieg.cel["kontener"])  # noqa: SLF001
    zatrzymany = not kontenery_akcje._dziala(s)  # noqa: SLF001
    kontrole = [Kontrola("Stan kontenera", "zatrzymany", kontenery_akcje._status(s) or "nieznany", zatrzymany)]  # noqa: SLF001
    baza, restarty = przebieg.baza.get("RestartCount"), kontenery_akcje.liczba_restartow(s)
    if isinstance(baza, int):
        kontrole.append(Kontrola("Restarty kontenera", f"bez ponownych startów (≤ {baza})", str(restarty), restarty <= baza))
    return _z_alarmem(k, przebieg, kontrole)


# pozostałości po sesjach

@weryfikator("zakoncz-pozostalosci", okno=Okno(5.0, 30.0))
def _pozostalosci_zakonczone(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    from . import directory_check as porzadek  # noqa: PLC0415

    grupy = [g for g in porzadek.szczegoly(k).get("grupy", []) if g.get("pozostalosc") and g.get("mozna_zakonczyc")]
    return WynikWeryfikacji(not grupy, [Kontrola("Pozostałości po sesjach", "brak grup do zakończenia", f"{len(grupy)} grup", not grupy)])


# połączenia

@weryfikator("napraw-polaczenia", okno=Okno(6.0, 60.0))
def _polaczenia_dzialaja(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    from . import connections as polaczenia  # noqa: PLC0415

    wyniki = polaczenia.testuj(k.ustawienia, FABRYKA_SOND(k), przebieg.cel.get("polaczenie"))
    if not wyniki:
        return WynikWeryfikacji(False, [Kontrola("Połączenie", "jest na liście testu", "brak", False)])
    kontrole = [Kontrola(str(w["nazwa"]), "działa", str(w["wynik"]), w["stan"] == "ok") for w in wyniki if przebieg.cel.get("polaczenie") or w["stan"] != "ok" or len(wyniki) == 1]
    return _z_alarmem(k, przebieg, kontrole or [Kontrola("Połączenia", "wszystkie działają", "działają", True)])


# aktualizacje i restart serwera

def _uslugi_dzialajace(k: Any) -> list[str]:
    kod, tekst = k.uruchom(["systemctl", "list-units", "--type=service", "--state=running", "--plain", "--no-legend", "--no-pager"], 15.0)
    return sorted({w.split()[0] for w in tekst.splitlines() if w.split()}) if kod == 0 else []


def _baza_aktualizacji(k: Any, cel: dict[str, Any]) -> dict[str, Any]:
    return {"aktywne_uslugi": _uslugi_dzialajace(k)}


@weryfikator("aktualizuj-bezpieczenstwa", okno=Okno(0.0, 3600.0))
def _poprawki_zainstalowane(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    from . import updates as aktualizacje  # noqa: PLC0415
    from .context import unix_z_iso  # noqa: PLC0415

    z = aktualizacje.zadanie(k)
    if z.get("stan") == "trwa":
        return WynikWeryfikacji(False, [Kontrola("Zadanie instalacji", "zakończone bez błędu", "trwa", False)])
    po_naprawie = (unix_z_iso(z.get("start")) or 0.0) >= (przebieg.rozpoczeto_unix or przebieg.start_unix) - 5
    udane = z.get("stan") == "gotowe" and z.get("rodzaj") == "bezpieczenstwa" and po_naprawie
    kontrole = [Kontrola("Zadanie instalacji", "zakończone bez błędu", f"{z.get('stan')}" + (f": {z['przyczyna']}" if z.get("przyczyna") else ""), udane)]
    if udane:
        oczekujace = aktualizacje.zmierz_pakiety(k.wykonawca)["liczby"]["bezpieczenstwa"]
        kontrole.append(Kontrola("Poprawki bezpieczeństwa", "0 oczekujących", str(oczekujace), oczekujace == 0))
        kod, tekst = k.uruchom(["dpkg", "--audit"], 30.0)
        kontrole.append(Kontrola("dpkg --audit", "bez błędów", "bez błędów" if kod == 0 and not tekst.strip() else (tekst.strip()[:120] or f"kod {kod}"), kod == 0 and not tekst.strip()))
        wczesniej = set(przebieg.baza.get("aktywne_uslugi") or [])
        brakuje = sorted(wczesniej - set(_uslugi_dzialajace(k)))
        kontrole.append(Kontrola("Usługi aktywne przed instalacją", "nadal aktywne", "wszystkie aktywne" if not brakuje else "nie działają: " + ", ".join(brakuje[:5]), not brakuje))
    return WynikWeryfikacji(all(c.ok for c in kontrole), kontrole)


def _czas_rozruchu(k: Any) -> float | None:
    try:
        for wiersz in (k.proc / "stat").read_text(encoding="ascii").splitlines():
            if wiersz.startswith("btime "):
                return float(wiersz.split()[1])
    except (OSError, ValueError, IndexError):
        return None
    return None


@weryfikator("restart-serwera", okno=Okno(600.0, 1800.0))
def _serwer_uruchomiony_ponownie(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    from . import updates as aktualizacje  # noqa: PLC0415
    from .context import iso  # noqa: PLC0415
    from .alert_mutes import KLUCZ_PAMIECI, OstatnieAlarmy  # noqa: PLC0415

    rozruch = _czas_rozruchu(k)
    wykonany = rozruch is not None and rozruch > przebieg.start_unix
    kontrole = [Kontrola("Restart wykonany", "serwer wystartował po wykonaniu naprawy", iso(rozruch) or "nieznany czas rozruchu", wykonany)]
    if wykonany:
        potrzebny = aktualizacje.restart(k)["potrzebny"]
        kontrole.append(Kontrola("Restart po aktualizacji", "nie jest już potrzebny", "nadal potrzebny" if potrzebny else "niepotrzebny", not potrzebny))
        ostatnie = k.pamiec(KLUCZ_PAMIECI, OstatnieAlarmy)
        krytyczne = sorted(a for a in ostatnie.alarmy if a.startswith("usluga:") and a.endswith(":krytyczny"))
        kontrole.append(Kontrola("Usługi krytyczne", "bez alarmów krytycznych", "brak próbki alarmów po starcie" if not ostatnie.zebrano else (f"{len(krytyczne)} alarmów" if krytyczne else "brak"),
                                 ostatnie.zebrano and not krytyczne))
    return WynikWeryfikacji(all(c.ok for c in kontrole), kontrole)


# maszyny wirtualne

def _maszyna(k: Any, strefa: str, gniazdo: int | None) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    from . import vms as maszyny  # noqa: PLC0415

    strefy = maszyny.zbierz(k).get("strefy", [])
    wpis = next((s for s in strefy if s.get("strefa") == strefa), None)
    lista = list(wpis.get("maszyny", [])) if wpis else []
    return next((m for m in lista if m.get("gniazdo") == gniazdo), None), lista


@weryfikator("zatrzymaj-maszyne", okno=Okno(5.0, 60.0))
def _maszyna_zatrzymana(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    m, _ = _maszyna(k, przebieg.cel["strefa"], przebieg.cel["gniazdo"])
    if m is None:
        return WynikWeryfikacji(False, [Kontrola("Gniazdo maszyny", "wolne, sesja zakończona", "nie udało się odczytać gniazda", False)])
    wolne = m.get("sesja") is None and m.get("stan") == "zatrzymana"
    return WynikWeryfikacji(wolne, [Kontrola("Gniazdo maszyny", "wolne, sesja zakończona", f"{m.get('stan')}" + (f", sesja {m['sesja']}" if m.get("sesja") else ""), wolne)])


@weryfikator("uruchom-maszyne", okno=Okno(5.0, 120.0))
def _maszyna_uruchomiona(k: Any, przebieg: Przebieg) -> WynikWeryfikacji:
    _, lista = _maszyna(k, przebieg.cel["strefa"], None)
    dziala = any(m.get("uruchomiona_stad") and m.get("stan") == "dziala" for m in lista)
    return WynikWeryfikacji(dziala, [Kontrola("Maszyna ze strefy", "działa (uruchomiona z tej strony)", "działa" if dziala else "jeszcze nie działa", dziala)])


BAZY_WERYFIKACJI.update({
    "uruchom-usluge": _baza_uslugi, "restart-uslugi": _baza_uslugi, "zatrzymaj-usluge": _baza_uslugi,
    "uruchom-kontener": _baza_kontenera, "restartuj-kontener": _baza_kontenera, "zatrzymaj-kontener": _baza_kontenera,
    "aktualizuj-bezpieczenstwa": _baza_aktualizacji,
})


# Weryfikatory nowych akcji napraw (`repair_actions`: Veeam, zombie, I/O, dysk, konfiguracja) z odczytami bazowymi i oknami oraz weryfikatory Caddy, procesu i dostępu.
# Importy na końcu modułu, bo oba moduły korzystają z definicji powyżej.
from . import repair_actions, repair_verification_system  # noqa: E402, F401, PLC0415

repair_actions.register_verifiers(REJESTR_WERYFIKATOROW, OKNA_WERYFIKACJI, Okno, BAZY_WERYFIKACJI)


# --- wątek weryfikacji odroczonej ---------------------------------------------------------------------------------------------------


class WatekWeryfikacji:
    """Co kilka sekund ocenia pozycje kolejki w stanie `running` (czas ustalenia, terminy kontroli dłuższe niż żądanie HTTP, restart usługi w trakcie kontroli).

    Pozycja `running` jest w pliku kolejki, więc po restarcie usługi wątek wznawia ocenę od zapisanej chwili końca akcji, a nie od nowa. Wątek niczego nie wykonuje:
    tylko odczytuje stan i zapisuje wynik kontroli (`verified` albo `failed`)."""

    def __init__(self, ustawienia: Callable[[], Any], kontekst: Callable[[], Any], zatrzymanie: Any, co_ile_s: float = 5.0) -> None:
        self._ustawienia, self._kontekst, self._zatrzymanie, self._co_ile_s = ustawienia, kontekst, zatrzymanie, co_ile_s

    def krok(self) -> int:
        """Jedna ocena wszystkich pozycji `running`; zwraca liczbę ocenionych. Błąd oceny jednej pozycji zostaje w dzienniku i nie wstrzymuje pozostałych."""
        from . import repair_queue  # noqa: PLC0415 — kolejka nie zna weryfikacji, a weryfikacja zmienia stan kolejki
        from .log import dziennik  # noqa: PLC0415

        ustawienia = self._ustawienia()
        if not ustawienia.repair_queue.enabled:
            return 0
        ocenione = 0
        for p in [p for p in repair_queue.pozycje(ustawienia) if p["state"] == repair_queue.RUNNING]:
            try:
                sprawdz_pozycje(ustawienia, self._kontekst(), p)
                ocenione += 1
            except Exception as blad:  # noqa: BLE001 — błąd oceny jednej pozycji nie może zatrzymać oceny pozostałych
                dziennik.blad_zrodla("kolejka-napraw-weryfikacja", blad)
        return ocenione

    def petla(self) -> None:
        while not self._zatrzymanie.is_set():
            try:
                self.krok()
            except Exception as blad:  # noqa: BLE001
                from .log import dziennik  # noqa: PLC0415

                dziennik.blad_zrodla("kolejka-napraw-weryfikacja", blad)
            self._zatrzymanie.wait(self._co_ile_s)
