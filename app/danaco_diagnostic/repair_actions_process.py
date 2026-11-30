# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Naprawy procesów: odebranie zombie przez proces nadrzędny (`zombie-reap`) i wybór procesu przy braku pamięci (`memory-consumer-select`, tylko odczyt).

`zombie-reap` wysyła SIGCHLD do procesu nadrzędnego przez `pidfd` po sprawdzeniu numeru i czasu startu rodzica oraz stanu zombie, a potem do 10 s sprawdza, czy zombie
zniknął z listy procesów. Gdy rodzic nie odbiera sygnału, wynik ma `skutek=brak` i opis procesu nadrzędnego, którego zakończenie jest osobną naprawą (`zakoncz-proces`
z oceną ryzyka z `procesy.ocen_zakonczenie`). Zombie niczego nie zajmuje poza wpisem w tablicy procesów, więc ryzyko jest niskie, a cofanie nie ma sensu.

`memory-consumer-select` niczego nie wykonuje: z próbek pamięci procesów (każde wywołanie dopisuje próbkę, a okno wzrostu to kilka minut) wskazuje największy i rosnący
proces oraz proponuje `zakoncz-proces` (sierota, zapomniany, wstrzymany) albo `restart-uslugi` (usługa niekrytyczna). Po wykonaniu zaproponowanej naprawy
`memory_release_checks` sprawdza, czy `MemAvailable` urosło o co najmniej połowę zwolnionej pamięci procesu.
"""

from __future__ import annotations

import os
import signal
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from . import critical as krytyczne, processes as procesy
from .context import Kontekst, bajty_tekst, iso
from .action_description import OpisAkcji
from .repair_actions_common import (
    SKUTEK_BRAK, SKUTEK_OK, Kontrola, Przebieg, WynikWeryfikacji, action_result, exact_target, refusal, verification,
)
from .settings import Ustawienia
from .authentication import BladAkcji
from .services_management import nazwa_poprawna

REAP = "zombie-reap"
ACTIONS = (REAP,)
WAIT_S = 10.0
POLL_S = 0.5
MEMORY_SAMPLES_KEY = "repair-actions-memory-samples"
MEMORY_MIN_SAMPLE_GAP_S = 20.0
MEMORY_WINDOW_S = 600.0
MEMORY_MIN_SPAN_S = 60.0
MEMORY_GROWTH_MIN_B = 64 << 20
MEMORY_GROWTH_MIN_RATIO = 0.10
MEMORY_DEFAULT_MIN_MIB = 256
MEMORY_RELEASE_RATIO = 0.5
KERNEL_THREAD_FLAG = procesy.PF_KTHREAD
# Podmieniane w testach: oczekiwanie między kontrolami i otwarcie uchwytu procesu.
sleep: Callable[[float], None] = time.sleep


def validate_target(action: str, target: Any) -> dict[str, Any]:
    exact_target(target, {"pid", "rodzic_pid", "rodzic_start"}, "Zombie trzeba wskazać numerem (pid), numerem (rodzic_pid) i czasem startu (rodzic_start) procesu nadrzędnego.")
    pid, parent, start = target["pid"], target["rodzic_pid"], target["rodzic_start"]
    for value in (pid, parent):
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 4194304:
            raise BladAkcji("zle-zadanie", "Numer procesu jest niepoprawny.")
    if not isinstance(start, str) or not (start.isascii() and start.isdigit()) or len(start) > 20:
        raise BladAkcji("zle-zadanie", "Czas startu procesu nadrzędnego jest niepoprawny.")
    return {"pid": pid, "rodzic_pid": parent, "rodzic_start": start}


def _stat(k: Kontekst, pid: int) -> dict[str, Any] | None:
    raw = procesy._odczytaj(k.proc / str(pid) / "stat")
    return procesy._rozbierz_stat(raw.decode("utf-8", errors="replace")) if raw is not None else None


def zombie_gone(k: Kontekst, pid: int, parent: int) -> bool:
    """Zombie zniknął z tablicy procesów (numer wolny, odebrany albo przejęty przez innego rodzica, który go odbierze)."""
    stat = _stat(k, pid)
    return stat is None or stat["stan"] != "Z" or stat["ppid"] != parent


def _check_zombie(k: Kontekst, target: dict[str, Any]) -> tuple[procesy.Proces, dict[int, procesy.Proces]]:
    """Zombie nadal jest zombie tego rodzica, a rodzic to ten sam proces (numer i czas startu); zwraca opis rodzica i tabelę procesów."""
    stat = _stat(k, target["pid"])
    if stat is None:
        raise BladAkcji("proces-zakonczony", f"Proces {target['pid']} już nie istnieje: zombie zniknął sam, więc nie trzeba nic robić. Lista procesów odświeży się teraz.")
    if stat["stan"] != "Z":
        raise BladAkcji("cel-zmienil-sie", f"Proces {target['pid']} nie jest już zombie (stan {stat['stan']}). Odśwież stronę.")
    if stat["ppid"] != target["rodzic_pid"]:
        raise BladAkcji("cel-zmienil-sie", f"Zombie {target['pid']} ma teraz innego rodzica (PID {stat['ppid']}). Odśwież stronę.")
    procesy.sprawdz_tozsamosc(k, target["rodzic_pid"], target["rodzic_start"])
    if target["rodzic_pid"] == 1:
        raise refusal("cel-niedozwolony", "Rodzicem jest systemd (PID 1): odbierze zakończony proces sam.")
    if target["rodzic_pid"] == os.getpid():
        raise refusal("cel-niedozwolony", "Rodzicem jest sama usługa diagnostyki: sygnał do siebie niczego nie odbierze.")
    table = procesy.odczytaj_tabele(k, z_pamiecia=False)
    by_pid = {p.pid: p for p in table}
    parent = by_pid.get(target["rodzic_pid"])
    if parent is None or parent.start != target["rodzic_start"]:
        raise BladAkcji("cel-zmienil-sie", "Proces nadrzędny zombie się zmienił. Odśwież stronę.")
    if parent.jadro:
        raise refusal("cel-niedozwolony", "Rodzicem jest wątek jądra: nie da się wysłać do niego sygnału.")
    procesy.klasyfikuj_podstawowo(k, table, by_pid)
    return parent, by_pid


def prepare(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    parent, by_pid = _check_zombie(k, target)
    assessment = procesy.ocen_zakonczenie(k, parent, by_pid)
    parent_end = f"Jeśli rodzic nie odbierze sygnału, zakończenie programu nadrzędnego jest osobną naprawą (ryzyko: {assessment.ryzyko})."
    details = [
        ("Polecenie", f"SIGCHLD do procesu {parent.pid} przez pidfd (po sprawdzeniu czasu startu {parent.start})"),
        ("Zombie", f"PID {target['pid']}"), ("Program nadrzędny", f"{parent.nazwa} (PID {parent.pid})"), ("Użytkownik rodzica", parent.uzytkownik),
        ("Rodzic działa od", iso(parent.start_s) or "nieznane"),
    ]
    return OpisAkcji(
        f"Poprosić program {parent.nazwa} (PID {parent.pid}) o odebranie zakończonego procesu {target['pid']} na serwerze {settings.serwer}?",
        ["Program nadrzędny dostanie sygnał SIGCHLD, który zwykle każe mu odebrać status zakończonych procesów potomnych. Nic nie jest zabijane.",
         "Wynik zostanie sprawdzony: zombie ma zniknąć z listy procesów w ciągu 10 sekund.", parent_end],
        "niskie", "to zwykłe powiadomienie dla żyjącego programu; zombie nie zajmuje pamięci ani procesora, tylko wpis w tablicy procesów.", "nie",
        "Nie ma czego cofać: zakończony proces i tak nie wróci, a sygnał SIGCHLD jest powiadomieniem, które system wysyła rodzicom stale.", details,
    )


def execute(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    parent, _ = _check_zombie(k, target)
    try:
        handle = os.pidfd_open(parent.pid)
    except OSError as error:
        raise BladAkcji("proces-zakonczony", f"Proces nadrzędny {parent.pid} już nie istnieje. Zombie zniknie po przejęciu przez systemd.") from error
    try:
        # Numer, uchwyt, numer jeszcze raz: sygnał idzie wyłącznie przez uchwyt procesu, który miał ten numer w chwili otwarcia.
        procesy.sprawdz_tozsamosc(k, parent.pid, target["rodzic_start"])
        try:
            signal.pidfd_send_signal(handle, signal.SIGCHLD)
        except ProcessLookupError as error:
            raise BladAkcji("proces-zakonczony", f"Proces nadrzędny {parent.pid} zakończył się przed wysłaniem sygnału.") from error
        except PermissionError as error:
            raise BladAkcji("blad-wykonania", f"System nie pozwolił wysłać sygnału do procesu {parent.nazwa} (PID {parent.pid}).") from error
    finally:
        os.close(handle)
    waited = 0.0
    gone = zombie_gone(k, target["pid"], parent.pid)
    while not gone and waited < WAIT_S:
        sleep(POLL_S)
        waited += POLL_S
        gone = zombie_gone(k, target["pid"], parent.pid)
    checks = [Kontrola("zombie na liście procesów", "zniknął w ciągu 10 s", "zniknął" if gone else "nadal jest", gone)]
    details = {"zombie": target["pid"], "rodzic": f"{parent.nazwa} (PID {parent.pid})", "czas_s": round(waited, 1)}
    if gone:
        return action_result(f"Program {parent.nazwa} (PID {parent.pid}) odebrał zakończony proces {target['pid']} po sygnale SIGCHLD.", SKUTEK_OK, checks, details)
    return action_result(
        f"Program {parent.nazwa} (PID {parent.pid}) nie odebrał zakończonego procesu {target['pid']} po sygnale (czeka {WAIT_S:g} s). "
        "Następny krok to zakończenie programu nadrzędnego osobną naprawą „Zakończ proces”.", SKUTEK_BRAK, checks,
        {**details, "proponowana_naprawa": "zakoncz-proces", "proces_do_zakonczenia": parent.pid},
    )


def baseline(k: Kontekst, target: dict[str, Any]) -> dict[str, Any]:
    return {}


def verify(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    cel = run.cel
    gone = zombie_gone(k, cel["pid"], cel["rodzic_pid"])
    return verification([Kontrola("zombie na liście procesów", "zniknął", "zniknął" if gone else "nadal jest", gone)])


# --- wybór procesu przy braku pamięci (tylko odczyt) ---------------------------------------------

def _meminfo(k: Kontekst) -> dict[str, int]:
    values: dict[str, int] = {}
    raw = procesy._odczytaj(k.proc / "meminfo", 1 << 16)
    for line in (raw or b"").decode("ascii", errors="replace").splitlines():
        name, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            values[name] = int(parts[0]) * 1024
    return values


def _history(k: Kontekst) -> deque[tuple[float, dict[tuple[int, str], int]]]:
    return k.pamiec(MEMORY_SAMPLES_KEY, lambda: deque(maxlen=60))


def _record_sample(k: Kontekst, table: list[procesy.Proces]) -> None:
    history = _history(k)
    now = k.teraz_unix()
    if not history or now - history[-1][0] >= MEMORY_MIN_SAMPLE_GAP_S:
        history.append((now, {(p.pid, p.start): p.pss_b for p in table if not p.jadro and p.stan != "Z"}))
    while history and now - history[0][0] > MEMORY_WINDOW_S:
        history.popleft()


def _growth(k: Kontekst, process: procesy.Proces) -> tuple[int | None, float | None]:
    """(przyrost pamięci w oknie próbek, rozpiętość okna w sekundach) albo (None, None), gdy próbek jest za mało."""
    history = _history(k)
    key = (process.pid, process.start)
    earlier = [(moment, sample[key]) for moment, sample in history if key in sample]
    if len(earlier) < 2:
        return None, None
    span = earlier[-1][0] - earlier[0][0]
    if span < MEMORY_MIN_SPAN_S:
        return None, span
    return earlier[-1][1] - earlier[0][1], span


def _proposal(k: Kontekst, process: procesy.Proces, by_pid: dict[int, procesy.Proces]) -> tuple[dict[str, Any] | None, str | None]:
    """(propozycja naprawy, powód braku propozycji) dla procesu: `restart-uslugi` dla usługi niekrytycznej, `zakoncz-proces` dla sieroty, zapomnianego i wstrzymanego."""
    assessment = procesy.ocen_zakonczenie(k, process, by_pid)
    if not assessment.dozwolone:
        return None, assessment.niemozliwe
    unit = procesy.jednostka_cgroup(process.cgroup)
    if process.rodzaj_grupy in ("kontener", "maszyna"):
        return None, f"proces działa w {process.nazwa_grupy}: pamięć zwalnia się naprawą kontenera albo maszyny"
    if unit is not None:
        if assessment.krytycznosc is not None or krytyczne.usluga(unit) is not None or unit == procesy.JEDNOSTKA_DIAGNOSTYKI:
            return None, f"usługa {unit} jest krytyczna dla serwera"
        if not nazwa_poprawna(unit):
            return None, f"nazwa usługi {unit} jest niedozwolona"
        return {"akcja": "restart-uslugi", "cel": {"jednostka": unit}, "opis": f"Uruchom ponownie usługę {unit}", "ryzyko": "srednie"}, None
    if assessment.krytycznosc is not None:
        return None, "proces krytyczny dla serwera"
    if any(reason in process.powody for reason in ("sierota", "zapomniany", "zatrzymany")):
        return {"akcja": "zakoncz-proces", "cel": {"pid": process.pid, "start": process.start}, "opis": f"Zakończ proces {process.nazwa} (PID {process.pid})", "ryzyko": assessment.ryzyko}, None
    return None, "zwykły proces użytkownika, który nie jest sierotą, zapomnianym ani wstrzymanym: wymaga decyzji właściciela"


def record_memory_sample(k: Kontekst, table: list[procesy.Proces]) -> None:
    """Dopisuje próbkę pamięci procesów (najwyżej jedna na 20 s): wzrost procesu widać dopiero po kilku próbkach, więc przygotowawca kolejki dopisuje je stale."""
    _record_sample(k, table)


def select_memory_consumer(k: Kontekst, parameters: dict[str, Any] | None = None, table: list[procesy.Proces] | None = None) -> dict[str, Any]:
    """Największy i rosnący proces z próbek pamięci oraz propozycja naprawy. Niczego nie zmienia na serwerze (odczyt).

    `table` to tabela procesów z tej samej próbki stanu (już sklasyfikowana: sieroty, zapomniane); bez niej odczyt czyta cały `/proc` od nowa."""
    options = parameters or {}
    min_mib = options.get("min_mib", MEMORY_DEFAULT_MIN_MIB)
    top = options.get("top", 5)
    if isinstance(min_mib, bool) or not isinstance(min_mib, int) or not 1 <= min_mib <= 1048576 or isinstance(top, bool) or not isinstance(top, int) or not 1 <= top <= 20:
        raise BladAkcji("zle-zadanie", "Parametry min_mib (1–1048576) i top (1–20) muszą być liczbami całkowitymi z tych zakresów.")
    if table is None:
        try:
            table = procesy.odczytaj_tabele(k)
        except OSError as error:
            raise BladAkcji("blad-wykonania", "Nie udało się odczytać listy procesów z systemu.") from error
        by_pid = {p.pid: p for p in table}
        procesy.klasyfikuj_podstawowo(k, table, by_pid)
        procesy.zastosuj_ostatnie_powody(k, table)
    else:
        by_pid = {p.pid: p for p in table}
    _record_sample(k, table)
    candidates = []
    for process in table:
        if process.jadro or process.stan == "Z" or process.pss_b + process.swap_b < min_mib << 20:
            continue
        growth, span = _growth(k, process)
        previous = process.pss_b - growth if growth is not None else None
        growing = growth is not None and (growth >= MEMORY_GROWTH_MIN_B or (bool(previous) and growth >= MEMORY_GROWTH_MIN_B // 4 and growth / previous >= MEMORY_GROWTH_MIN_RATIO))
        proposal, reason = _proposal(k, process, by_pid)
        candidates.append({
            "pid": process.pid, "start": process.start, "nazwa": process.nazwa, "uzytkownik": process.uzytkownik, "grupa": process.nazwa_grupy,
            "pamiec_b": process.pss_b, "swap_b": process.swap_b, "przyrost_b": growth, "okno_s": round(span) if span is not None else None, "rosnie": bool(growing),
            "powod_listy": next(iter(process.powody.values()), None), "propozycja": proposal, "powod_braku_propozycji": reason,
        })
    candidates.sort(key=lambda c: (not c["rosnie"], c["propozycja"] is None, -(c["pamiec_b"] + c["swap_b"])))
    memory = _meminfo(k)
    chosen = next((c for c in candidates if c["propozycja"] is not None), None)
    if chosen is not None:
        note = "rośnie" if chosen["rosnie"] else "największy"
        summary = f"{chosen['nazwa']} (PID {chosen['pid']}) {note}: {bajty_tekst(chosen['pamiec_b'])} pamięci; propozycja: {chosen['propozycja']['opis']}."
    else:
        summary = "Nie ma procesu, który można bezpiecznie zaproponować do zakończenia albo restartu; zostaje decyzja właściciela."
    return {
        "zmierzono": iso(k.teraz_unix()), "podsumowanie": summary, "wybrany": chosen, "kandydaci": candidates[:top],
        "pamiec": {"razem_b": memory.get("MemTotal"), "dostepne_b": memory.get("MemAvailable")}, "probki": len(_history(k)),
        "uwaga": "Wzrost liczony z próbek pamięci zebranych przy kolejnych odczytach (okno do 10 minut); bez próbek starszych niż minuta proces nie jest uznany za rosnący.",
    }


def memory_release_checks(k: Kontekst, baseline_values: dict[str, Any]) -> list[Kontrola]:
    """Kontrole skutku zakończenia procesu albo restartu usługi przy braku pamięci: `MemAvailable` urosło o ≥ 50 % zwolnionej pamięci procesu.

    `baseline_values`: `pamiec_procesu_b` (PSS zwolnionego procesu) i `dostepne_przed_b` (MemAvailable przed naprawą)."""
    released = int(baseline_values.get("pamiec_procesu_b") or 0)
    before = int(baseline_values.get("dostepne_przed_b") or 0)
    now = _meminfo(k).get("MemAvailable")
    if now is None:
        return [Kontrola("pamięć dostępna", "odczyt MemAvailable", "brak odczytu", False)]
    needed = int(released * MEMORY_RELEASE_RATIO)
    gain = now - before
    return [Kontrola("pamięć dostępna", f"wzrost o co najmniej {bajty_tekst(needed)}", f"wzrost o {bajty_tekst(max(gain, 0))}" if gain >= 0 else f"spadek o {bajty_tekst(-gain)}", gain >= needed)]


PREPARE = {REAP: prepare}
EXECUTE = {REAP: execute}
VERIFY = {REAP: verify}
BASELINE = {REAP: baseline}
WINDOWS = {REAP: (0.0, 10.0)}
