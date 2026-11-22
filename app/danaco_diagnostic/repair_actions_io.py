# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Ograniczenie zapisu na dysk (`io-throttle`) przy alarmie „dysk nie nadąża” (`dysk:psi-io_full10`) i jego cofnięcie (`io-throttle-restore`).

Wybór mechanizmu zależy od planisty dysku (`/sys/block/<urządzenie>/queue/scheduler`; dla md i dm sprawdzani są członkowie):

* BFQ → `ionice -c 3 -p <pid>` (klasa „idle”, działa tylko przy BFQ; zapisujemy poprzednią klasę, cofnięcie przywraca ją);
* inny planista (u nas oba serwery mają NVMe z planistą `none`) i proces w jednostce systemd → `systemctl set-property --runtime <jednostka>
  IOWriteBandwidthMax=<urządzenie> <limit>` (kontroler `io` cgroup; zapisujemy poprzednie limity jednostki, cofnięcie je przywraca);
* inaczej naprawa jest odmawiana z wyjaśnieniem, bo zapisu tego procesu nie da się ograniczyć.

Wykluczone są procesy krytyczne dla serwera (SSH, Docker i kontenery, bazy danych, usługa diagnostyki, PID 1) oraz agent kopii Veeam (kopia robi migawkę dysku).
Skutek sprawdza `verify`: ograniczenie jest ustawione, a `psi_io_full10` spadło poniżej progu ostrzeżenia i utrzymuje się 60 s (okno ustalania w kolejce napraw).
`io-throttle-select` (tylko odczyt) wskazuje proces z największym zapisem z dwóch odczytów `/proc/<pid>/io`.
"""

from __future__ import annotations

import fnmatch
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import critical as krytyczne, processes as procesy
from .context import Kontekst, bajty_tekst
from .action_description import OpisAkcji
from .outside_sandbox import ostatni_wiersz
from .repair_actions_common import (
    SKUTEK_BRAK, SKUTEK_OK, Kontrola, Przebieg, RunStore, WynikWeryfikacji, action_result, exact_target, execution_error, read_command, refusal,
    run_as_root, run_for_undo, shorten, validate_run_id, verification,
)
from .settings import Ustawienia
from .authentication import BladAkcji

THROTTLE = "io-throttle"
RESTORE = "io-throttle-restore"
ACTIONS = (THROTTLE, RESTORE)
DEVICE = re.compile(r"^/dev/[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+){0,2}$")
UNIT = re.compile(r"^[A-Za-z0-9:_.@\\-]{1,200}\.(?:service|scope)$")
LIMIT_MIB_MIN = 5
LIMIT_MIB_MAX = 4096
LIMIT_MIB_DEFAULT = 50
IONICE_CLASSES = {"none": 0, "realtime": 1, "best-effort": 2, "idle": 3}
DATABASES = ("postgres", "postmaster", "mariadbd", "mysqld", "valkey", "redis", "qdrant", "meilisearch", "mongod", "clickhouse")
DATABASE_UNITS = ("postgresql*", "mariadb*", "mysql*", "valkey*", "redis*", "qdrant*", "meilisearch*", "mongod*", "clickhouse*")
BACKUP_AGENTS = ("veeam*",)
SAMPLE_GAP_S = 2.0
COMMAND_LIMIT_S = 30.0
VERIFY_SETTLE_S = 60.0
VERIFY_DEADLINE_S = 180.0
# Podmieniane w testach: przerwa między dwoma odczytami `/proc/<pid>/io`.
sleep: Callable[[float], None] = time.sleep


def validate_target(action: str, target: Any) -> dict[str, Any]:
    if action == RESTORE:
        return {"przebieg": validate_run_id(exact_target(target, {"przebieg"}, "Cofnięcie trzeba wskazać przebiegiem (przebieg).")["przebieg"])}
    exact_target(target, {"pid", "start", "limit_mib", "urzadzenie"}, "Proces trzeba wskazać numerem (pid) i czasem startu (start), a ograniczenie limitem (limit_mib) i urządzeniem (urzadzenie).")
    pid, start, limit, device = target["pid"], target["start"], target["limit_mib"], target["urzadzenie"]
    if isinstance(pid, bool) or not isinstance(pid, int) or not 2 <= pid <= 4194304:
        raise BladAkcji("zle-zadanie", "Numer procesu jest niepoprawny.")
    if not isinstance(start, str) or not (start.isascii() and start.isdigit()) or len(start) > 20:
        raise BladAkcji("zle-zadanie", "Czas startu procesu jest niepoprawny.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not LIMIT_MIB_MIN <= limit <= LIMIT_MIB_MAX:
        raise BladAkcji("zle-zadanie", f"Limit zapisu musi być liczbą MiB/s od {LIMIT_MIB_MIN} do {LIMIT_MIB_MAX}.")
    if not isinstance(device, str) or not DEVICE.fullmatch(device) or ".." in device.split("/"):
        raise BladAkcji("zle-zadanie", "Urządzenie musi być ścieżką w /dev.")
    return {"pid": pid, "start": start, "limit_mib": limit, "urzadzenie": device}


# --- planista dysku i jednostka procesu ----------------------------------------------------------

def _block_dir(k: Kontekst, name: str) -> Path | None:
    for candidate in (k.sys / "block" / name, k.sys / "class" / "block" / name):
        if candidate.is_dir():
            if (candidate / "partition").exists():
                return candidate.resolve().parent
            return candidate
    return None


def active_schedulers(k: Kontekst, name: str, depth: int = 0) -> list[str]:
    """Aktywni planiści urządzenia (nazwa w nawiasach kwadratowych w `queue/scheduler`); dla md i dm — członków (`slaves`)."""
    directory = _block_dir(k, name)
    if directory is None or depth > 3:
        return []
    try:
        text = (directory / "queue" / "scheduler").read_text(encoding="ascii", errors="replace")
    except OSError:
        text = ""
    match = re.search(r"\[([A-Za-z0-9_-]+)\]", text)
    if match:
        return [match.group(1)]
    found: list[str] = []
    try:
        members = sorted(p.name for p in (directory / "slaves").iterdir())
    except OSError:
        members = []
    for member in members:
        found.extend(active_schedulers(k, member, depth + 1))
    return found


def device_name(k: Kontekst, device: str) -> str:
    resolved = (k.korzen / device.lstrip("/")).resolve()
    return resolved.name


def io_controller_available(k: Kontekst) -> bool:
    try:
        return "io" in (k.sys / "fs" / "cgroup" / "cgroup.controllers").read_text(encoding="ascii").split()
    except OSError:
        return False


def process_unit(process: procesy.Proces) -> str | None:
    """Jednostka systemd (usługa albo zakres) procesu z jego cgroup; None dla procesu poza jednostką użytkownika systemu."""
    names = [part for part in process.cgroup.split("/") if part.endswith((".service", ".scope")) and part != "init.scope"]
    unit = names[-1] if names else None
    return unit if unit and UNIT.fullmatch(unit) else None


def exclusion_reason(process: procesy.Proces, by_pid: dict[int, procesy.Proces], k: Kontekst) -> str | None:
    """Dlaczego procesu nie wolno ograniczać (SSH, Docker, bazy danych, agent kopii, krytyczne dla serwera); None, gdy wolno."""
    if process.jadro or process.pid <= 1:
        return "to wątek jądra albo PID 1"
    if process.stan == "Z":
        return "proces już zakończył pracę (zombie)"
    unit = process_unit(process)
    names = {process.comm.lower(), process.nazwa.lower().split(" ")[0].rsplit("/", 1)[-1]}
    if process.rodzaj_grupy in ("kontener", "maszyna") or (unit and unit in ("docker.service", "containerd.service")):
        return "proces działa w kontenerze albo w Dockerze"
    if any(n.startswith(("sshd", "ssh-")) for n in names) or (unit and krytyczne.usluga(unit) is not None and "ssh" in unit):
        return "to SSH: ograniczenie mogłoby utrudnić dostęp do serwera"
    if any(n.startswith(DATABASES) for n in names) or (unit and any(fnmatch.fnmatchcase(unit, w) for w in DATABASE_UNITS)):
        return "to baza danych: spowolnienie zapisu grozi przeciążeniem aplikacji"
    if any(n.startswith("veeam") for n in names) or (unit and any(fnmatch.fnmatchcase(unit, w) for w in BACKUP_AGENTS)):
        return "to agent kopii zapasowej: w trakcie migawki dysku nie wolno go spowalniać"
    assessment = procesy.ocen_zakonczenie(k, process, by_pid)
    if assessment.krytycznosc not in (None, "sesja-aktywna"):
        return "to proces krytyczny dla serwera"
    if unit and krytyczne.usluga(unit) is not None:
        return f"usługa {unit} jest krytyczna dla serwera"
    return None


def read_unit_limits(k: Kontekst, unit: str) -> list[list[Any]]:
    """Dotychczasowe limity zapisu jednostki: pary [urządzenie, bajty na sekundę]; nieskończone limity są pomijane."""
    code, text = read_command(k, ["systemctl", "show", "-p", "IOWriteBandwidthMax", "--value", unit])
    if code != 0:
        raise execution_error(f"Nie udało się odczytać limitów zapisu jednostki {unit}: {shorten(text, 120)}")
    limits: list[list[Any]] = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].isdigit() and int(parts[1]) < 1 << 62:
            limits.append([parts[0], int(parts[1])])
    return limits


def read_ionice(k: Kontekst, pid: int) -> tuple[str, int | None]:
    """(klasa, priorytet) procesu według `ionice -p`; „none: prio 4”, „idle”, „best-effort: prio 4”."""
    code, text = read_command(k, ["ionice", "-p", str(pid)])
    if code != 0:
        raise execution_error(f"Nie udało się odczytać klasy I/O procesu {pid}: {shorten(text, 120)}")
    match = re.match(r"^([a-z-]+)(?:: prio (\d))?", text.strip())
    if not match or match.group(1) not in IONICE_CLASSES:
        raise execution_error(f"Nieznana odpowiedź ionice: {shorten(text, 80)}")
    return match.group(1), int(match.group(2)) if match.group(2) else None


def current_psi(k: Kontekst) -> float | None:
    """`avg10` wiersza `full` z `/proc/pressure/io` (odsetek czasu, w którym wszystkie zadania czekały na dysk)."""
    raw = procesy._odczytaj(k.proc / "pressure" / "io", 4096)
    for line in (raw or b"").decode("ascii", errors="replace").splitlines():
        if line.startswith("full "):
            for part in line.split():
                if part.startswith("avg10="):
                    try:
                        return float(part[6:])
                    except ValueError:
                        return None
    return None


def psi_threshold(settings: Ustawienia) -> float:
    return float(settings.progi["psi_io_full10"][0])


def write_bytes(k: Kontekst, pid: int) -> int | None:
    raw = procesy._odczytaj(k.proc / str(pid) / "io", 4096)
    for line in (raw or b"").decode("ascii", errors="replace").splitlines():
        if line.startswith("write_bytes:"):
            value = line.split(":", 1)[1].strip()
            return int(value) if value.isdigit() else None
    return None


# --- wybór procesu z największym zapisem (odczyt) -----------------------------------------------

def _plan(k: Kontekst, process: procesy.Proces, limit_mib: int, device: str | None) -> dict[str, Any]:
    """Mechanizm i ewentualny powód odmowy dla procesu; urządzenie podane albo ustalone z systemu plików katalogu roboczego procesu."""
    if device is None:
        code, text = read_command(k, ["findmnt", "-no", "SOURCE", "--target", process.cwd or "/"])
        device = text.strip().splitlines()[0] if code == 0 and text.strip() else None
    if device is None or not DEVICE.fullmatch(device):
        return {"mechanizm": None, "powod": "nie udało się ustalić urządzenia, na którym proces zapisuje", "urzadzenie": device}
    name = device_name(k, device)
    schedulers = active_schedulers(k, name)
    unit = process_unit(process)
    if schedulers and all(s == "bfq" for s in schedulers):
        return {"mechanizm": "ionice", "powod": None, "urzadzenie": device, "planista": "bfq", "jednostka": unit}
    if unit is None:
        return {"mechanizm": None, "powod": f"proces nie należy do jednostki systemd, a planista dysku to {', '.join(sorted(set(schedulers))) or 'nieznany'} (klasa idle działa tylko przy BFQ)",
                "urzadzenie": device, "planista": ",".join(sorted(set(schedulers))) or None}
    if not io_controller_available(k):
        return {"mechanizm": None, "powod": "kontroler io grup cgroup nie jest włączony w jądrze", "urzadzenie": device}
    return {"mechanizm": "cgroup", "powod": None, "urzadzenie": device, "planista": ",".join(sorted(set(schedulers))) or None, "jednostka": unit,
            "limit_mib": limit_mib}


def select_io_writer(k: Kontekst, parameters: dict[str, Any] | None = None) -> dict[str, Any]:
    """Proces z największym zapisem (różnica `write_bytes` w ciągu kilku sekund) i propozycja ograniczenia. Niczego nie zmienia na serwerze."""
    options = parameters or {}
    limit = options.get("limit_mib", LIMIT_MIB_DEFAULT)
    if isinstance(limit, bool) or not isinstance(limit, int) or not LIMIT_MIB_MIN <= limit <= LIMIT_MIB_MAX:
        raise BladAkcji("zle-zadanie", f"Parametr limit_mib musi być liczbą od {LIMIT_MIB_MIN} do {LIMIT_MIB_MAX}.")
    table = procesy.odczytaj_tabele(k, z_pamiecia=False)
    by_pid = {p.pid: p for p in table}
    procesy.klasyfikuj_podstawowo(k, table, by_pid)
    first = {p.pid: (p.start, write_bytes(k, p.pid)) for p in table if not p.jadro and p.stan != "Z"}
    sleep(SAMPLE_GAP_S)
    ranking = []
    for process in table:
        before = first.get(process.pid)
        after = write_bytes(k, process.pid)
        if before is None or before[0] != process.start or before[1] is None or after is None or after <= before[1]:
            continue
        ranking.append((after - before[1], process))
    ranking.sort(key=lambda item: -item[0])
    candidates = []
    for delta, process in ranking[:10]:
        reason = exclusion_reason(process, by_pid, k)
        plan = _plan(k, process, limit, None) if reason is None else {"mechanizm": None, "powod": reason}
        candidates.append({
            "pid": process.pid, "start": process.start, "nazwa": process.nazwa, "uzytkownik": process.uzytkownik, "zapis_b_na_s": round(delta / SAMPLE_GAP_S),
            "jednostka": process_unit(process), "mechanizm": plan["mechanizm"], "powod_braku_propozycji": plan["powod"], "urzadzenie": plan.get("urzadzenie"),
            "propozycja": {"akcja": "io-throttle", "cel": {"pid": process.pid, "start": process.start, "limit_mib": limit, "urzadzenie": plan["urzadzenie"]}} if plan["mechanizm"] else None,
        })
    chosen = next((c for c in candidates if c["propozycja"] is not None), None)
    return {
        "psi_io_full10": current_psi(k), "kandydaci": candidates[:5], "wybrany": chosen,
        "podsumowanie": (f"{chosen['nazwa']} (PID {chosen['pid']}) zapisuje {bajty_tekst(chosen['zapis_b_na_s'])}/s; mechanizm: {chosen['mechanizm']}."
                         if chosen else "Nie ma procesu, którego zapis wolno ograniczyć (wykluczenia: SSH, Docker, bazy danych, agent kopii, procesy krytyczne)."),
    }


# --- ograniczenie zapisu ------------------------------------------------------------------------

def _inspect(k: Kontekst, settings: Ustawienia, target: dict[str, Any]) -> tuple[procesy.Proces, dict[str, Any]]:
    procesy.sprawdz_tozsamosc(k, target["pid"], target["start"])
    table = procesy.odczytaj_tabele(k, z_pamiecia=False)
    by_pid = {p.pid: p for p in table}
    process = by_pid.get(target["pid"])
    if process is None or process.start != target["start"]:
        raise BladAkcji("proces-zakonczony", f"Proces {target['pid']} już nie istnieje. Lista procesów odświeży się teraz.")
    procesy.klasyfikuj_podstawowo(k, table, by_pid)
    reason = exclusion_reason(process, by_pid, k)
    if reason is not None:
        raise refusal("cel-niedozwolony", f"Zapisu procesu {process.nazwa} (PID {process.pid}) nie wolno ograniczać: {reason}.")
    device_path = k.korzen / target["urzadzenie"].lstrip("/")
    if not device_path.exists():
        raise BladAkcji("cel-zmienil-sie", f"Urządzenia {target['urzadzenie']} nie ma w systemie. Odśwież stronę.")
    plan = _plan(k, process, target["limit_mib"], target["urzadzenie"])
    if plan["mechanizm"] is None:
        raise refusal("cel-niedozwolony", f"Nie ma sposobu ograniczenia zapisu tego procesu: {plan['powod']}.")
    return process, plan


def prepare_throttle(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    process, plan = _inspect(k, settings, target)
    limit_bytes = target["limit_mib"] << 20
    if plan["mechanizm"] == "ionice":
        command = f"ionice -c 3 -p {process.pid}"
        what = [f"Proces {process.nazwa} (PID {process.pid}) dostanie klasę I/O „idle”: jego zapisy ustąpią innym (planista BFQ).",
                "Poprzednia klasa procesu zostanie zapisana i przywrócona przez cofnięcie."]
    else:
        command = f"systemctl set-property --runtime {plan['jednostka']} IOWriteBandwidthMax={target['urzadzenie']} {limit_bytes}"
        what = [f"Jednostka {plan['jednostka']} dostanie do końca działania serwera limit zapisu {target['limit_mib']} MiB/s na {target['urzadzenie']} (cgroup io); "
                "limit dotyczy wszystkich procesów tej jednostki, nie tylko wybranego.",
                "Poprzednie limity jednostki zostaną zapisane i przywrócone przez cofnięcie; limit ustawiony tylko na czas działania (--runtime) znika też po restarcie serwera."]
    what.append(f"Skutek sprawdzi weryfikacja: ograniczenie ma być ustawione, a wskaźnik psi_io_full10 ma spaść poniżej {psi_threshold(settings):g}% i tak zostać przez 60 sekund.")
    details = [("Polecenie", command), ("Proces", f"{process.nazwa} (PID {process.pid})"), ("Użytkownik", process.uzytkownik), ("Mechanizm", plan["mechanizm"]),
               ("Planista dysku", plan.get("planista") or "nieznany"), ("Urządzenie", target["urzadzenie"]), ("psi_io_full10 teraz", f"{current_psi(k)}" if current_psi(k) is not None else "brak odczytu")]
    return OpisAkcji(
        f"Ograniczyć zapis procesu {process.nazwa} (PID {process.pid}) na serwerze {settings.serwer}?", what, "niskie",
        "ograniczenie spowalnia zapis wskazanego procesu, ale niczego nie zatrzymuje ani nie usuwa; jest odwracalne.", "tak",
        "Cofnięcie przywraca poprzednią klasę I/O albo poprzednie limity jednostki; zapisano je przed zmianą.", details,
    )


def execute_throttle(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    process, plan = _inspect(k, settings, target)
    started_at = k.teraz_unix()
    data: dict[str, Any] = {"mechanizm": plan["mechanizm"], "pid": process.pid, "start": process.start, "urzadzenie": target["urzadzenie"], "limit_mib": target["limit_mib"],
                            "nazwa": process.nazwa}
    if plan["mechanizm"] == "ionice":
        previous_class, previous_priority = read_ionice(k, process.pid)
        # Klasy „none” i „idle” nie mają priorytetu (ionice zgłasza o nim ostrzeżenie), więc zapisujemy go tylko dla realtime i best-effort.
        data.update(poprzednia_klasa=previous_class, poprzedni_priorytet=previous_priority if previous_class in ("realtime", "best-effort") else None)
        code, text = run_as_root(k, ["ionice", "-c", "3", "-p", str(process.pid)], COMMAND_LIMIT_S)
        if code != 0:
            raise execution_error(f"ionice nie zmienił klasy procesu {process.pid}: {ostatni_wiersz(text)}")
        now_class, _ = read_ionice(k, process.pid)
        checks = [Kontrola("klasa I/O procesu", "idle", now_class, now_class == "idle")]
    else:
        unit = plan["jednostka"]
        previous = read_unit_limits(k, unit)
        data.update(jednostka=unit, poprzednie_limity=previous)
        limit_bytes = target["limit_mib"] << 20
        code, text = run_as_root(k, ["systemctl", "set-property", "--runtime", unit, f"IOWriteBandwidthMax={target['urzadzenie']} {limit_bytes}"], COMMAND_LIMIT_S)
        if code != 0:
            raise execution_error(f"systemctl nie ustawił limitu jednostki {unit}: {ostatni_wiersz(text)}")
        now = read_unit_limits(k, unit)
        expected = [name for name, value in now if value == limit_bytes]
        checks = [Kontrola("limit zapisu jednostki", f"{target['urzadzenie']} {limit_bytes}", ", ".join(f"{n} {v}" for n, v in now) or "brak limitu", bool(expected))]
    effect = SKUTEK_OK if all(c.ok for c in checks) else SKUTEK_BRAK
    run_id = RunStore(settings).record(THROTTLE, target, settings.serwer, started_at, data)
    psi = current_psi(k)
    lines = [f"psi_io_full10 w chwili ograniczenia: {psi if psi is not None else 'brak odczytu'} (skutek oceni weryfikacja po 60 s)"]
    return action_result(
        f"Zapis procesu {process.nazwa} (PID {process.pid}) ograniczony ({'klasa idle' if plan['mechanizm'] == 'ionice' else str(target['limit_mib']) + ' MiB/s'}).", effect, checks,
        {"proces": f"{process.nazwa} (PID {process.pid})", "mechanizm": plan["mechanizm"], "przebieg": run_id}, lines,
    )


def baseline_throttle(k: Kontekst, target: dict[str, Any]) -> dict[str, Any]:
    return {"przebieg": (RunStore(k.ustawienia).latest(THROTTLE, target) or {}).get("id"), "psi_io_full10": current_psi(k)}


def _run_for(k: Kontekst, run: Przebieg, action: str) -> dict[str, Any] | None:
    store = RunStore(k.ustawienia)
    run_id = run.baza.get("przebieg")
    return (store.get(run_id) if run_id else None) or store.latest(action, run.cel)


def throttle_applied(k: Kontekst, data: dict[str, Any]) -> Kontrola:
    if data["mechanizm"] == "ionice":
        try:
            procesy.sprawdz_tozsamosc(k, data["pid"], data["start"])
            current, _ = read_ionice(k, data["pid"])
        except BladAkcji as error:
            return Kontrola("klasa I/O procesu", "idle", shorten(error.komunikat, 100), False)
        return Kontrola("klasa I/O procesu", "idle", current, current == "idle")
    limits = read_unit_limits(k, data["jednostka"])
    expected = data["limit_mib"] << 20
    return Kontrola("limit zapisu jednostki", f"{data['urzadzenie']} {expected}", ", ".join(f"{n} {v}" for n, v in limits) or "brak limitu", any(v == expected for _, v in limits))


def verify_throttle(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    entry = _run_for(k, run, THROTTLE)
    if entry is None:
        return verification([Kontrola("zapis przebiegu", "istnieje", "brak", False)])
    psi = current_psi(k)
    threshold = psi_threshold(k.ustawienia)
    return verification([
        throttle_applied(k, entry["dane"]),
        Kontrola("psi_io_full10", f"poniżej {threshold:g}", f"{psi:g}" if psi is not None else "brak odczytu", psi is not None and psi < threshold),
    ])


# --- cofnięcie ----------------------------------------------------------------------------------

def _restore_entry(settings: Ustawienia, target: dict[str, Any]) -> dict[str, Any]:
    return run_for_undo(RunStore(settings), target["przebieg"], (THROTTLE,))


def prepare_restore(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    entry = _restore_entry(settings, target)
    data = entry["dane"]
    if data["mechanizm"] == "ionice":
        procesy.sprawdz_tozsamosc(k, data["pid"], data["start"])
        prio = f" -n {data['poprzedni_priorytet']}" if data.get("poprzedni_priorytet") is not None else ""
        command = f"ionice -c {IONICE_CLASSES[data['poprzednia_klasa']]}{prio} -p {data['pid']}"
        what = [f"Proces {data['nazwa']} (PID {data['pid']}) wróci do klasy I/O „{data['poprzednia_klasa']}”."]
    else:
        previous = data["poprzednie_limity"]
        command = f"systemctl set-property --runtime {data['jednostka']} IOWriteBandwidthMax=" + ("" if not previous else f" (potem {len(previous)} poprzednich)")
        what = [f"Jednostka {data['jednostka']} wróci do poprzednich limitów zapisu ({', '.join(f'{n} {v}' for n, v in previous) or 'bez limitu'})."]
    return OpisAkcji(
        f"Cofnąć ograniczenie zapisu ({data['nazwa']}) na serwerze {settings.serwer}?", what, "niskie", "przywracane są wartości zapisane przed ograniczeniem.", "tak",
        "Ograniczenie można ustawić ponownie osobną naprawą.", [("Polecenie", command), ("Przebieg", entry["id"])],
    )


def execute_restore(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    entry = _restore_entry(settings, target)
    data = entry["dane"]
    if data["mechanizm"] == "ionice":
        procesy.sprawdz_tozsamosc(k, data["pid"], data["start"])
        argv = ["ionice", "-c", str(IONICE_CLASSES[data["poprzednia_klasa"]])]
        if data.get("poprzedni_priorytet") is not None:
            argv += ["-n", str(data["poprzedni_priorytet"])]
        code, text = run_as_root(k, [*argv, "-p", str(data["pid"])], COMMAND_LIMIT_S)
        if code != 0:
            raise execution_error(f"ionice nie przywrócił klasy procesu {data['pid']}: {ostatni_wiersz(text)}")
        current, _ = read_ionice(k, data["pid"])
        checks = [Kontrola("klasa I/O procesu", data["poprzednia_klasa"], current, current == data["poprzednia_klasa"])]
    else:
        unit = data["jednostka"]
        code, text = run_as_root(k, ["systemctl", "set-property", "--runtime", unit, "IOWriteBandwidthMax="], COMMAND_LIMIT_S)
        if code != 0:
            raise execution_error(f"systemctl nie zdjął limitu jednostki {unit}: {ostatni_wiersz(text)}")
        for device, value in data["poprzednie_limity"]:
            code, text = run_as_root(k, ["systemctl", "set-property", "--runtime", unit, f"IOWriteBandwidthMax={device} {value}"], COMMAND_LIMIT_S)
            if code != 0:
                raise execution_error(f"systemctl nie przywrócił limitu {device} {value} jednostki {unit}: {ostatni_wiersz(text)}")
        now = sorted((n, v) for n, v in read_unit_limits(k, unit))
        previous = sorted((n, v) for n, v in data["poprzednie_limity"])
        checks = [Kontrola("limity zapisu jednostki", ", ".join(f"{n} {v}" for n, v in previous) or "brak limitu", ", ".join(f"{n} {v}" for n, v in now) or "brak limitu", now == previous)]
    ok = all(c.ok for c in checks)
    if ok:
        RunStore(settings).mark_reverted(entry["id"], {"by": RESTORE})
    return action_result("Ograniczenie zapisu cofnięte." if ok else "Cofnięcie ograniczenia nie przywróciło poprzedniego stanu.", SKUTEK_OK if ok else SKUTEK_BRAK, checks,
                         {"przebieg": entry["id"], "mechanizm": data["mechanizm"]})


def verify_restore(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    entry = RunStore(k.ustawienia).get(run.cel["przebieg"])
    if entry is None:
        return verification([Kontrola("zapis przebiegu", "istnieje", "brak", False)])
    data = entry["dane"]
    if data["mechanizm"] == "ionice":
        current, _ = read_ionice(k, data["pid"])
        return verification([Kontrola("klasa I/O procesu", data["poprzednia_klasa"], current, current == data["poprzednia_klasa"])])
    now = sorted((n, v) for n, v in read_unit_limits(k, data["jednostka"]))
    previous = sorted((n, v) for n, v in data["poprzednie_limity"])
    return verification([Kontrola("limity zapisu jednostki", str(previous), str(now), now == previous)])


PREPARE = {THROTTLE: prepare_throttle, RESTORE: prepare_restore}
EXECUTE = {THROTTLE: execute_throttle, RESTORE: execute_restore}
VERIFY = {THROTTLE: verify_throttle, RESTORE: verify_restore}
BASELINE = {THROTTLE: baseline_throttle}
WINDOWS = {THROTTLE: (VERIFY_SETTLE_S, VERIFY_DEADLINE_S), RESTORE: (0.0, 30.0)}
