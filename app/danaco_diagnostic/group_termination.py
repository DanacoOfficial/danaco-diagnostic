# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zakończenie pozostałości: plan (które procesy i dlaczego), podgląd dla okna potwierdzenia i wysłanie sygnałów całej grupie naraz.

Plan powstaje z tej samej oceny co lista na stronie (`porzadek.oblicz`), więc obejmuje wyłącznie grupy oznaczone jako pozostałość
i tylko te procesy, które wolno zakończyć ze strony (selekcja `porzadek.oblicz`: bez procesów żywych sesji, krytycznych dla serwera i takich, którym sygnał nic nie zrobi). Wykonanie powtarza ocenę na żywych
danych i kończy część wspólną z podglądem, rozpoznając proces po numerze i czasie startu; numer użyty przez inny program jest pomijany.
"""

import json
import os
import select
import signal
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from . import directory_check as porzadek, processes as procesy
from .files import zapisz_atomowo
from .context import Kontekst, bajty_tekst, czas_trwania, liczba_z_nazwa
from .processes import Proces
from .authentication import BladAkcji

CZAS_PROSBY_S = 10.0
CZAS_SILY_S = 5.0
WAZNOSC_PODGLADU_S = 600.0
LIMIT_WIERSZY_PODGLADU = 60
LIMIT_PIDOW_W_KOMUNIKACIE = 15
PLIK_PLANOW = "plany-pozostalosci.json"
_BLOKADA_PLANOW = threading.Lock()


@dataclass
class Plan:
    grupy: list[dict[str, Any]]
    procesy: list[Proces] = field(default_factory=list)

    @property
    def klucze(self) -> frozenset[tuple[int, str]]:
        return frozenset((p.pid, p.start) for p in self.procesy)


@dataclass
class Wynik:
    po_prosbie: list[Proces] = field(default_factory=list)
    silowo: list[Proces] = field(default_factory=list)
    zniknely: list[Proces] = field(default_factory=list)
    inny_program: list[Proces] = field(default_factory=list)
    nadal_dzialaja: list[Proces] = field(default_factory=list)
    odmowa: list[Proces] = field(default_factory=list)


def _wczytaj_plany(k: Kontekst) -> dict[str, Any]:
    try:
        dane = json.loads((k.ustawienia.katalog_stanu / PLIK_PLANOW).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dane if isinstance(dane, dict) else {}


def zapisz_plan(k: Kontekst, klucz: str, klucze: frozenset[tuple[int, str]]) -> None:
    """Zapamiętuje numery i czasy startu procesów z podglądu na dysku (0600): wykonanie bywa osobnym procesem (polecenie podpisane przez SSH)."""
    teraz = time.time()
    with _BLOKADA_PLANOW:
        plany = {n: v for n, v in _wczytaj_plany(k).items() if isinstance(v, dict) and teraz - float(v.get("czas", 0)) <= WAZNOSC_PODGLADU_S}
        plany[klucz] = {"czas": teraz, "procesy": sorted([pid, start] for pid, start in klucze)}
        zapisz_atomowo(k.ustawienia.katalog_stanu / PLIK_PLANOW, json.dumps(plany), 0o600)


def pobierz_plan(k: Kontekst, klucz: str) -> frozenset[tuple[int, str]] | None:
    """Plan z podglądu (jednorazowo: po odczycie znika); None, gdy go nie ma albo wygasł."""
    teraz = time.time()
    with _BLOKADA_PLANOW:
        plany = _wczytaj_plany(k)
        wpis = plany.pop(klucz, None)
        if wpis is not None:
            zapisz_atomowo(k.ustawienia.katalog_stanu / PLIK_PLANOW, json.dumps(plany), 0o600)
    if not isinstance(wpis, dict) or teraz - float(wpis.get("czas", 0)) > WAZNOSC_PODGLADU_S:
        return None
    return frozenset((int(pid), str(start)) for pid, start in wpis.get("procesy", []))


def klucz_celu(cel: dict[str, Any]) -> str:
    return "wszystkie" if cel.get("wszystkie") else f"grupa:{cel['grupa']}"


def zbuduj_plan(k: Kontekst, cel: dict[str, Any]) -> Plan:
    """Pozostałości do zakończenia dla wskazanej grupy albo dla wszystkich; wyjątek, gdy nie ma czego kończyć."""
    tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
    k.tabela_procesow = tabela
    po_pid = {p.pid: p for p in tabela}
    procesy.klasyfikuj_podstawowo(k, tabela, po_pid)
    procesy.zastosuj_ostatnie_powody(k, tabela)
    grupy = [g for g in porzadek.oblicz(k, tabela)["grupy"] if g["pozostalosc"] and g["mozna_zakonczyc"]]
    if not cel.get("wszystkie"):
        grupy = [g for g in grupy if g["id"] == cel["grupa"]]
    plan = Plan(grupy)
    widziane: set[int] = set()
    for grupa in grupy:
        for p in grupa["_do_zakonczenia"]:
            if p.pid not in widziane:
                widziane.add(p.pid)
                plan.procesy.append(p)
    if not plan.procesy:
        raise BladAkcji("cel-zmienil-sie", "Nie ma teraz takich pozostałości do zakończenia: grupa zniknęła, jej sesja wróciła do pracy albo procesy nie nadają się do zbiorczego zakończenia. Odśwież stronę.")
    return plan


def opis_podgladu(k: Kontekst, plan: Plan) -> dict[str, Any]:
    """Pola dla okna potwierdzenia: grupy, liczba procesów, pamięć i lista procesów (PID, nazwa, pamięć)."""
    czas_rozruchu = procesy.czas_rozruchu_s(k)
    pamiec: dict[int, int] = {}
    for p in plan.procesy:
        z_pamiecia = procesy.odczytaj_proces(k, p.pid, czas_rozruchu, {}, True)
        pamiec[p.pid] = z_pamiecia.pss_b if z_pamiecia is not None else 0
    razem = sum(pamiec.values())
    szczegoly: list[tuple[str, str]] = [
        ("Grupy", "; ".join(f"{g['nazwa']} ({liczba_z_nazwa(len(g['_do_zakonczenia']), 'proces', 'procesy', 'procesów')})" for g in plan.grupy)),
        ("Procesów razem", f"{len(plan.procesy)}, pamięć {bajty_tekst(razem)}"),
    ]
    for grupa in plan.grupy[:5]:
        if grupa["powod"]:
            szczegoly.append((f"Dlaczego: {grupa['nazwa']}", grupa["powod"]))
    for p in sorted(plan.procesy, key=lambda x: pamiec[x.pid], reverse=True)[:LIMIT_WIERSZY_PODGLADU]:
        szczegoly.append((f"PID {p.pid}", f"{p.nazwa}, pamięć {bajty_tekst(pamiec[p.pid])}, działa od {czas_trwania(k.teraz_unix() - p.start_s)}"))
    if len(plan.procesy) > LIMIT_WIERSZY_PODGLADU:
        szczegoly.append(("Pozostałe procesy", f"jeszcze {len(plan.procesy) - LIMIT_WIERSZY_PODGLADU}, mniejsze od pokazanych"))
    pominiete = sum(g["pominiete"] for g in plan.grupy)
    if pominiete:
        szczegoly.append(("Pominięte w zbiorczym zakończeniu", liczba_z_nazwa(pominiete, "proces", "procesy", "procesów")))
    return {"szczegoly": szczegoly, "razem_b": razem}


def _czekaj(uchwyty: dict[int, Proces], czas_s: float) -> set[int]:
    """Numery uchwytów, których procesy zakończyły się w ciągu `czas_s`; zakończony proces (także czekający na odebranie) uchwyt oznacza jako gotowy."""
    odpytywanie = select.poll()
    for uchwyt in uchwyty:
        odpytywanie.register(uchwyt, select.POLLIN)
    gotowe: set[int] = set()
    koniec = time.monotonic() + czas_s
    while len(gotowe) < len(uchwyty):
        zostalo = koniec - time.monotonic()
        if zostalo <= 0:
            break
        for uchwyt, _ in odpytywanie.poll(zostalo * 1000):
            gotowe.add(uchwyt)
            odpytywanie.unregister(uchwyt)
    return gotowe


def _wyslij(uchwyt: int, sygnal: int) -> bool | None:
    """True po wysłaniu, False gdy proces już nie istnieje, None gdy system odmówił."""
    try:
        signal.pidfd_send_signal(uchwyt, sygnal)
    except ProcessLookupError:
        return False
    except PermissionError:
        return None
    return True


def _nadal_dziala(k: Kontekst, p: Proces, czas_rozruchu: float) -> bool:
    biezacy = procesy.odczytaj_proces(k, p.pid, czas_rozruchu, {}, False)
    return biezacy is not None and biezacy.start == p.start and biezacy.stan != "Z"


def zakoncz_zestaw(k: Kontekst, do_zakonczenia: list[Proces], czas_prosby_s: float = CZAS_PROSBY_S, czas_sily_s: float = CZAS_SILY_S) -> Wynik:
    """SIGTERM wszystkim naraz, po `czas_prosby_s` SIGKILL tym, które żyją, na końcu ponowne sprawdzenie po numerze i czasie startu.

    Sygnały idą przez pidfd otwarty przed sprawdzeniem czasu startu, więc numer procesu nie może wskazać innego programu.
    """
    wynik = Wynik()
    czas_rozruchu = procesy.czas_rozruchu_s(k)
    uchwyty: dict[int, Proces] = {}
    try:
        for p in do_zakonczenia:
            try:
                uchwyt = os.pidfd_open(p.pid)
            except OSError:
                wynik.zniknely.append(p)
                continue
            biezacy = procesy.odczytaj_proces(k, p.pid, czas_rozruchu, {}, False)
            if biezacy is None or biezacy.start != p.start:
                os.close(uchwyt)
                wynik.inny_program.append(p)
                continue
            if biezacy.stan == "Z":
                os.close(uchwyt)
                wynik.zniknely.append(p)
                continue
            uchwyty[uchwyt] = p
        for uchwyt, p in list(uchwyty.items()):
            wyslano = _wyslij(uchwyt, signal.SIGTERM)
            if wyslano is None or wyslano is False:
                (wynik.odmowa if wyslano is None else wynik.zniknely).append(p)
                # Uchwyt usunięty ze słownika nie byłby zamknięty w `finally`, więc zamykam go tutaj.
                os.close(uchwyt)
                del uchwyty[uchwyt]
        gotowe = _czekaj(uchwyty, czas_prosby_s)
        wynik.po_prosbie += [p for uchwyt, p in uchwyty.items() if uchwyt in gotowe]
        zywe = {uchwyt: p for uchwyt, p in uchwyty.items() if uchwyt not in gotowe}
        for uchwyt in list(zywe):
            wyslano = _wyslij(uchwyt, signal.SIGKILL)
            if wyslano is not True:
                (wynik.odmowa if wyslano is None else wynik.po_prosbie).append(zywe.pop(uchwyt))
        gotowe_silowo = _czekaj(zywe, czas_sily_s)
        wynik.silowo += [p for uchwyt, p in zywe.items() if uchwyt in gotowe_silowo]
        wynik.nadal_dzialaja = [p for uchwyt, p in zywe.items() if uchwyt not in gotowe_silowo and _nadal_dziala(k, p, czas_rozruchu)]
    finally:
        for uchwyt in uchwyty:
            try:
                os.close(uchwyt)
            except OSError:
                pass
    return wynik


def _pidy(lista: list[Proces]) -> str:
    pidy = ", ".join(str(p.pid) for p in lista[:LIMIT_PIDOW_W_KOMUNIKACIE])
    return pidy + (f" i {len(lista) - LIMIT_PIDOW_W_KOMUNIKACIE} innych" if len(lista) > LIMIT_PIDOW_W_KOMUNIKACIE else "")


def opis_wyniku(wynik: Wynik, plan: Plan, pominiete_nowe: int) -> dict[str, Any]:
    """Komunikat po polsku i liczby do pokazania na stronie oraz zapisania w dzienniku akcji (z numerami zakończonych procesów)."""
    zakonczone = wynik.po_prosbie + wynik.silowo
    czesci = [f"Zakończono {liczba_z_nazwa(len(zakonczone), 'proces', 'procesy', 'procesów')} z {len(plan.procesy)}"]
    if zakonczone:
        czesci.append(f"PID {_pidy(zakonczone)}")
    komunikat = " — ".join(czesci) + "."
    if wynik.silowo:
        komunikat += f" {liczba_z_nazwa(len(wynik.silowo), 'proces nie zareagował', 'procesy nie zareagowały', 'procesów nie zareagowało')} na prośbę, więc zakończono je siłą."
    if wynik.zniknely or wynik.inny_program:
        komunikat += f" Pominięto {len(wynik.zniknely) + len(wynik.inny_program)}: zniknęły same albo ich numer dostał inny program."
    if pominiete_nowe:
        komunikat += f" Nie ruszono {liczba_z_nazwa(pominiete_nowe, 'nowej pozostałości', 'nowych pozostałości', 'nowych pozostałości')}, której nie było w podglądzie."
    if wynik.odmowa:
        komunikat += f" System nie pozwolił zakończyć: PID {_pidy(wynik.odmowa)}."
    if wynik.nadal_dzialaja:
        komunikat += f" Nadal działają: PID {_pidy(wynik.nadal_dzialaja)}."
    return {
        "komunikat": komunikat,
        "skutek": skutek(wynik),
        "szczegoly": {
            "grupy": len(plan.grupy), "zakonczone": len(zakonczone), "po_prosbie": len(wynik.po_prosbie), "silowo": len(wynik.silowo),
            "nadal_dzialaja": len(wynik.nadal_dzialaja), "pominiete": len(wynik.zniknely) + len(wynik.inny_program) + len(wynik.odmowa),
        },
    }


def skutek(wynik: Wynik) -> str:
    """Skutek zakończenia pozostałości: `ok`, gdy żaden proces nie został (zakończone albo zniknęły same); `czesciowo`, gdy część została
    (system odmówił albo proces nie odpowiada), a część zniknęła; `brak`, gdy żaden proces nie zniknął. Komunikat sam nie wystarcza:
    wynik „ok” przy odmowie systemu byłby fałszywym sukcesem."""
    zostalo = len(wynik.odmowa) + len(wynik.nadal_dzialaja)
    zniknelo = len(wynik.po_prosbie) + len(wynik.silowo) + len(wynik.zniknely) + len(wynik.inny_program)
    if not zostalo:
        return "ok"
    return "czesciowo" if zniknelo else "brak"
