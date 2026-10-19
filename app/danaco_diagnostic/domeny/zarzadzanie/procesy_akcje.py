"""Akcje na procesach: zakończenie jednego procesu (`zakoncz-proces`), zakończenie pozostałości po sesjach (`zakoncz-pozostalosci`) i odczyt
porządku procesów (`porzadek-procesow`).

Moduł akcji w protokole `ModulAkcji` (`akcje/rejestr.py`): `waliduj_cel`, `przygotuj` (opis dla okna potwierdzenia) i `wykonaj`. Zakończenie idzie
przez uchwyt procesu (`pidfd`): najpierw prośba o zakończenie (SIGTERM), po 10 sekundach zakończenie siłą (SIGKILL); sygnał trafia dokładnie w proces
z listy, a nie w jego następcę o tym samym numerze. Okno potwierdzenia, token i dziennik akcji obsługuje `Akcje`.
"""

import contextlib
import os
import re
import select
import signal
import threading
import time
from typing import Any

from ...rdzen.kontekst import Kontekst, bajty_tekst, czas_trwania, liczba_z_nazwa
from ...rdzen.opis_akcji import OpisAkcji
from ...uwierzytelnianie import BladAkcji
from ...ustawienia import Ustawienia
from ...wspolne import krytyczne
from ...zbieracze import kontenery, porzadek, procesy
from ...zbieracze.procesy import Proces
from . import zakonczenie_grup

ZAKONCZ_PROCES = "zakoncz-proces"
ZAKONCZ_POZOSTALOSCI = "zakoncz-pozostalosci"
PORZADEK_PROCESOW = "porzadek-procesow"
AKCJE = (ZAKONCZ_PROCES, ZAKONCZ_POZOSTALOSCI, PORZADEK_PROCESOW)
ODCZYTU = (PORZADEK_PROCESOW,)
POJEDYNCZO = (ZAKONCZ_POZOSTALOSCI,)
CZAS_PROSBY_O_KONIEC_S = 10.0
CZAS_ZAKONCZENIA_SILA_S = 5.0
OPOZNIENIE_WLASNEGO_KONCA_S = 2.0
POWODY_RYZYKA_PROCESU = {
    "sierota": "proces został po zakończonej sesji albo usuniętym katalogu i nikt na niego nie czeka.",
    "zapomniany": "proces od wielu godzin prawie nic nie robi i wygląda na pozostałość po próbach.",
    "zatrzymany": "proces jest wstrzymany i teraz nic nie robi.",
    "wiszacy": "proces czeka na dysk lub urządzenie i może nie dać się zakończyć, dopóki to oczekiwanie trwa.",
}
RYZYKO_ZWYKLEGO_PROCESU = "to działający proces, który może być komuś potrzebny; program, do którego należy, może przestać działać poprawnie."
# Największy numer procesu w Linuksie (górna granica `pid_max`, 2^22).
MAKS_PID = 4194304
WZOR_GRUPY = re.compile(r"[A-Za-z0-9_.:@-]{1,160}")


def _cel_pusty(cel: Any) -> dict[str, Any]:
    if cel not in ({}, None):
        raise BladAkcji("zle-zadanie", "Ta akcja nie przyjmuje żadnych parametrów.")
    return {}


def _cel_proces(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"pid", "start"}:
        raise BladAkcji("zle-zadanie", "Proces trzeba wskazać numerem (pid) i czasem startu (start).")
    pid, start = cel["pid"], cel["start"]
    if isinstance(pid, bool) or not isinstance(pid, int) or not 1 <= pid <= MAKS_PID:
        raise BladAkcji("zle-zadanie", "Numer procesu jest niepoprawny.")
    if not isinstance(start, str) or not (start.isascii() and start.isdigit()) or len(start) > 20:
        raise BladAkcji("zle-zadanie", "Czas startu procesu jest niepoprawny.")
    return {"pid": pid, "start": start}


def _cel_pozostalosci(cel: Any) -> dict[str, Any]:
    if isinstance(cel, dict) and cel == {"wszystkie": True}:
        return {"wszystkie": True}
    grupa = cel.get("grupa") if isinstance(cel, dict) and set(cel) == {"grupa"} else None
    if not isinstance(grupa, str) or not WZOR_GRUPY.fullmatch(grupa):
        raise BladAkcji("zle-zadanie", "Pozostałości trzeba wskazać identyfikatorem grupy (grupa) albo wszystkie naraz (wszystkie: true).")
    return {"grupa": grupa}


WALIDATORY = {ZAKONCZ_PROCES: _cel_proces, ZAKONCZ_POZOSTALOSCI: _cel_pozostalosci, PORZADEK_PROCESOW: _cel_pusty}


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    return WALIDATORY[akcja](cel)


def porzadek_procesow(k: Kontekst) -> dict[str, Any]:
    """Grupy procesów z powiązaniem z sesjami na tym serwerze (ostatnia próbka usługi albo świeże obliczenie)."""
    return porzadek.szczegoly(k)


def _z_kontenerami(k: Kontekst) -> Kontekst:
    """Kontekst z nazwami kontenerów, żeby procesy kontenerów były opisane po nazwie, a nie po numerze."""
    kontenery.zbierz(k)
    return k


def _znajdz_proces(k: Kontekst, pid: int, start: str) -> tuple[Proces, procesy.Ocena, dict[int, Proces]]:
    # Lista procesów na stronie jest migawką sprzed kilkudziesięciu sekund (a gdy zbieranie stanu zwalnia, nawet sprzed kilku minut), więc
    # krótki proces (budowa, wyszukiwanie) często kończy się sam, zanim właściciel kliknie. Tożsamość sprawdza świeży odczyt jednego numeru,
    # a nie wiek stanu: brak procesu i numer przejęty przez inny program to dwie różne, jawne odpowiedzi, a nie błąd naprawy.
    procesy.sprawdz_tozsamosc(k, pid, start)
    tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
    po_pid = {p.pid: p for p in tabela}
    proces = po_pid.get(pid)
    if proces is None or proces.start != start:
        procesy.sprawdz_tozsamosc(k, pid, start)
        raise BladAkcji("proces-zakonczony", f"Proces {pid} już nie istnieje: zakończył się sam, więc nie trzeba go kończyć. Lista procesów odświeży się teraz.")
    procesy.klasyfikuj_podstawowo(k, tabela, po_pid)
    procesy.zastosuj_ostatnie_powody(k, tabela)
    ocena = procesy.ocen_zakonczenie(k, proces, po_pid)
    if not ocena.dozwolone:
        raise BladAkcji("cel-niedozwolony", ocena.niemozliwe or "Tego procesu nie da się zakończyć.")
    return proces, ocena, po_pid


def _przygotuj_proces(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    k = _z_kontenerami(k)
    proces, ocena, _ = _znajdz_proces(k, cel["pid"], cel["start"])
    z_pamiecia = procesy.odczytaj_proces(k, proces.pid, procesy.czas_rozruchu_s(k), {}, True)
    pamiec = bajty_tekst(z_pamiecia.pss_b) if z_pamiecia is not None else "nieznana"
    ostrzezenia = [krytyczne.ostrzezenie(ocena.skutek)] if ocena.skutek and ocena.krytycznosc else ([ocena.skutek] if ocena.skutek else [])
    ostrzezenia.append(
        "Proces dostanie najpierw prośbę o zakończenie. Jeśli nie zareaguje w ciągu 10 sekund, zostanie zakończony siłą "
        "i nie zdąży zapisać swoich danych."
    )
    if ocena.krytycznosc == "diagnostyka":
        ostrzezenia.append("Sygnał zostanie wysłany po chwili, żeby strona zdążyła pokazać wynik. Potem przestanie odpowiadać.")
    jednostka = procesy.jednostka_cgroup(proces.cgroup)
    if jednostka:
        odwracalnosc = (
            f"Zakończonego procesu nie da się wznowić. System uruchomi usługę {jednostka} ponownie sam tylko wtedy, gdy ma to ustawione."
        )
    elif "sierota" in proces.powody:
        odwracalnosc = "Zakończonego procesu nie da się wznowić, ale ten proces został po zakończonej sesji albo usuniętym katalogu — nikt na niego nie czeka."
    else:
        odwracalnosc = "Zakończonego procesu nie da się wznowić. Jeśli ten program jest potrzebny, trzeba go uruchomić od nowa."
    szczegoly = [
        ("Polecenie", proces.polecenie), ("Użytkownik", proces.uzytkownik), ("Działa od", czas_trwania(k.teraz_unix() - proces.start_s)),
        ("Pamięć", pamiec), ("Należy do", proces.nazwa_grupy),
    ]
    if proces.powody:
        szczegoly.insert(0, ("Dlaczego jest na liście", next(iter(proces.powody.values()))))
    powod_ryzyka = ocena.skutek or next(
        (POWODY_RYZYKA_PROCESU[powod] for powod in proces.powody if powod in POWODY_RYZYKA_PROCESU), RYZYKO_ZWYKLEGO_PROCESU,
    )
    return OpisAkcji(
        f"Zakończyć proces {proces.nazwa} (PID {proces.pid}) na serwerze {u.serwer}?",
        ostrzezenia, ocena.ryzyko, powod_ryzyka, "nie", odwracalnosc, szczegoly,
        krytyczne=ocena.skutek if ocena.krytycznosc else None,
    )


def _zakoncz_proces(k: Kontekst, cel: dict[str, Any]) -> dict[str, Any]:
    k = _z_kontenerami(k)
    # Numer, uchwyt i numer jeszcze raz: uchwyt wskazuje proces, który miał ten numer w chwili otwarcia, a dwa zgodne odczyty czasu startu
    # wokół otwarcia dowodzą, że to był proces z listy, a nie jego następca (sygnał idzie wyłącznie przez uchwyt).
    procesy.sprawdz_tozsamosc(k, cel["pid"], cel["start"])
    try:
        uchwyt = os.pidfd_open(cel["pid"])
    except OSError as blad:
        raise BladAkcji("proces-zakonczony", f"Proces {cel['pid']} już nie istnieje: zakończył się sam, więc nie trzeba go kończyć. Lista procesów odświeży się teraz.") from blad
    zamknij = True
    try:
        procesy.sprawdz_tozsamosc(k, cel["pid"], cel["start"])
        proces, ocena, _ = _znajdz_proces(k, cel["pid"], cel["start"])
        if ocena.krytycznosc == "diagnostyka":
            # Sygnał zabiłby usługę, zanim wyśle odpowiedź i wpis do dziennika napraw, więc idzie po chwili z osobnego wątku.
            zamknij = False
            threading.Timer(OPOZNIENIE_WLASNEGO_KONCA_S, _wyslij_opoznione, args=(uchwyt, proces)).start()
            return {
                "komunikat": (
                    f"Proces {proces.nazwa} (PID {proces.pid}) dostanie sygnał zakończenia za chwilę. "
                    "Strona diagnostyki tego serwera przestanie działać do ponownego uruchomienia usługi."
                ),
                "szczegoly": {"sygnal": None, "czas_s": 0.0},
            }
        return _wyslij_sygnaly(uchwyt, proces)
    finally:
        if zamknij:
            os.close(uchwyt)


def _wyslij_opoznione(uchwyt: int, proces: Proces) -> None:
    try:
        _wyslij_sygnaly(uchwyt, proces)
    except BladAkcji:
        pass
    finally:
        with contextlib.suppress(OSError):
            os.close(uchwyt)


def _przygotuj_pozostalosci(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    k = _z_kontenerami(k)
    plan = zakonczenie_grup.zbuduj_plan(k, cel)
    podglad = zakonczenie_grup.opis_podgladu(k, plan)
    zakonczenie_grup.zapisz_plan(k, zakonczenie_grup.klucz_celu(cel), plan.klucze)
    liczba = liczba_z_nazwa(len(plan.procesy), "proces", "procesy", "procesów")
    ostrzezenia = [
        "Każdy proces dostanie najpierw prośbę o zakończenie. Jeśli nie zareaguje w ciągu 10 sekund, zostanie zakończony siłą i nie zapisze swoich danych.",
        "Przed wykonaniem strona jeszcze raz sprawdzi, że to nadal te same procesy (numer i czas startu) i że nadal są pozostałością. Procesów żywej sesji ani procesów krytycznych dla serwera nie obejmie: te kończy się osobno, przyciskiem przy procesie.",
    ]
    powod_ryzyka = "to procesy po zakończonej sesji (koniec udowodniony) i nikt na nie nie czeka."
    nazwa_celu = plan.grupy[0]["nazwa"] if len(plan.grupy) == 1 else f"{len(plan.grupy)} grup"
    return OpisAkcji(
        f"Zakończyć {liczba} ({nazwa_celu}) na serwerze {u.serwer}?",
        ostrzezenia, "niskie", powod_ryzyka, "nie",
        "Zakończonych procesów nie da się wznowić. Jeśli któryś był jednak potrzebny, trzeba uruchomić go od nowa.",
        podglad["szczegoly"],
    )


def _zakoncz_pozostalosci(k: Kontekst, cel: dict[str, Any]) -> dict[str, Any]:
    k = _z_kontenerami(k)
    zapamietany = zakonczenie_grup.pobierz_plan(k, zakonczenie_grup.klucz_celu(cel))
    if zapamietany is None:
        raise BladAkcji("cel-zmienil-sie", "Podgląd pozostałości wygasł albo usługa została uruchomiona od nowa. Przygotuj zakończenie jeszcze raz.")
    plan = zakonczenie_grup.zbuduj_plan(k, cel)
    wspolne = [p for p in plan.procesy if (p.pid, p.start) in zapamietany]
    if not wspolne:
        raise BladAkcji("cel-zmienil-sie", "Procesy z podglądu już nie są pozostałością albo zniknęły. Odśwież stronę.")
    wynik = zakonczenie_grup.zakoncz_zestaw(k, wspolne)
    return zakonczenie_grup.opis_wyniku(wynik, plan, len(plan.procesy) - len(wspolne))


def przygotuj(k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    if akcja in ODCZYTU:
        raise BladAkcji("zle-zadanie", "To czynność tylko do odczytu: nie wymaga potwierdzenia.")
    return (_przygotuj_proces if akcja == ZAKONCZ_PROCES else _przygotuj_pozostalosci)(k, u, cel)


def wykonaj(k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    if akcja == PORZADEK_PROCESOW:
        return {"komunikat": "Odczytano porządek procesów.", "szczegoly": porzadek_procesow(k)}
    return (_zakoncz_proces if akcja == ZAKONCZ_PROCES else _zakoncz_pozostalosci)(k, cel)


def _sekundy(czas: float) -> str:
    return f"{czas:g}".replace(".", ",") + " s"


def _czekaj_na_koniec(uchwyt: int, czas_s: float) -> bool:
    odpytywanie = select.poll()
    odpytywanie.register(uchwyt, select.POLLIN)
    return bool(odpytywanie.poll(czas_s * 1000))


def _wyslij_sygnaly(uchwyt: int, proces: Proces) -> dict[str, Any]:
    """SIGTERM, po 10 s SIGKILL; operacje idą przez pidfd, więc numer procesu nie może wskazać innego programu."""
    nazwa = f"{proces.nazwa} (PID {proces.pid})"
    poczatek = time.monotonic()
    try:
        signal.pidfd_send_signal(uchwyt, signal.SIGTERM)
    except ProcessLookupError:
        return {"komunikat": f"Proces {nazwa} zdążył zakończyć się sam.", "szczegoly": {"sygnal": None, "czas_s": 0.0}}
    except PermissionError as blad:
        raise BladAkcji("blad-wykonania", f"System nie pozwolił zakończyć procesu {nazwa}.") from blad
    if _czekaj_na_koniec(uchwyt, CZAS_PROSBY_O_KONIEC_S):
        czas = round(time.monotonic() - poczatek, 1)
        return {"komunikat": f"Proces {nazwa} został zakończony po prośbie o zakończenie (po {_sekundy(czas)}).", "szczegoly": {"sygnal": "SIGTERM", "czas_s": czas}}
    try:
        signal.pidfd_send_signal(uchwyt, signal.SIGKILL)
    except ProcessLookupError:
        return {"komunikat": f"Proces {nazwa} zakończył się sam w ostatniej chwili.", "szczegoly": {"sygnal": "SIGTERM", "czas_s": CZAS_PROSBY_O_KONIEC_S}}
    if _czekaj_na_koniec(uchwyt, CZAS_ZAKONCZENIA_SILA_S):
        czas = round(time.monotonic() - poczatek, 1)
        return {"komunikat": f"Proces {nazwa} nie reagował na prośbę, więc został zakończony siłą (po {_sekundy(czas)}).", "szczegoly": {"sygnal": "SIGKILL", "czas_s": czas}}
    raise BladAkcji("blad-wykonania", f"Proces {nazwa} nie odpowiada nawet na zakończenie siłą (czeka na dysk lub urządzenie). Nie udało się go zakończyć.")
