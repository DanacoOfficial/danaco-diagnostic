# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Naprawy kopii zapasowej Veeam: ręczne uruchomienie zadania i założenie katalogu pamięci różnicowej (migawki).

Badanie na sucho (21.10.2026, tylko odczyt `veeamconfig job list/info`, `session list/log`, pliki w `/var/log/veeam` i `/etc/veeam/veeam.ini`):

* Oba serwery mają jedno zadanie `…-14d_retention` (cała maszyna, codziennie 22:00 UTC, tryb `Read-only`, `Snapshot required`) i katalog migawek ustawiony
  w `[snapshot] location` pliku `/etc/veeam/veeam.ini` (danaco-server: `/danaco-server/danaco-cache/backup-snapshots`, danaco-nexus:
  `/danaco-nexus/danaco-cache/system/backup-snapshots`). Katalog zakłada reguła tmpfiles z danaco-config (`d … 0700 root root`); agent nie zakłada go sam.
* Nieudane sesje: danaco-server 13.10 „The difference storage path […] not found” (katalog nie istniał, nexus miał ten sam błąd 11.10 przy starej ścieżce);
  16–19.10 „Snapshot is corrupt”, „Gateway is not available” i „Gateway list … is empty” (po stronie bramy chmurowej OVH); danaco-nexus 18.10 „Gateway is not
  available”. Sesje 20.10 na obu serwerach: Success. Alarm „kod wyjścia 3” nie jest w stanie obu serwerów (21.10, 18:07 UTC) ani w dzienniku z ostatnich 26 godzin.
* `veeamconfig` działa tylko jako root, więc polecenia idą przez `poza_sandbox` (jak odczyt w `backups.py`).

Uruchomienie zadania jest odmawiane, gdy trwa kopia, ostatni błąd to `Snapshot overflow` (powtórzy się) albo brakuje katalogu migawek; weryfikacja (sesja kończy się
`Success`) jest odroczona do 2 godzin, a akcja zwraca identyfikator sesji. Katalog migawek wolno założyć tylko pod ścieżką z `veeam.ini` (`install -d -m 0700`);
cofnięcie to `rmdir` pustego katalogu.
"""

from __future__ import annotations

import os
import re
import stat
import time
from collections.abc import Callable
from typing import Any

from . import backups as kopie
from .context import Kontekst, unix_z_iso
from .action_description import OpisAkcji
from .outside_sandbox import ostatni_wiersz
from .repair_actions_common import (
    SKUTEK_BRAK, SKUTEK_CZESCIOWO, SKUTEK_OK, Kontrola, Przebieg, RunStore, WynikWeryfikacji, action_result, exact_target, execution_error, refusal,
    run_as_root, run_for_undo, shorten, validate_run_id, verification,
)
from .settings import Ustawienia
from .authentication import BladAkcji

START = "veeam-job-start"
CREATE_STORAGE = "veeam-difference-storage-create"
REMOVE_STORAGE = "veeam-difference-storage-remove"
ACTIONS = (START, CREATE_STORAGE, REMOVE_STORAGE)
JOB_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,119}$")
DIRECTORY = re.compile(r"^/[A-Za-z0-9._@+-]+(?:/[A-Za-z0-9._@+-]+){0,12}$")
DIFFERENCE_STORAGE_ERROR = re.compile(r"difference storage path \[([^\]\n]+)\] not found", re.IGNORECASE)
INI_PATH = "etc/veeam/veeam.ini"
LIMIT_S = 30.0
START_LIMIT_S = 90.0
SESSION_SEARCH_ATTEMPTS = 5
SESSION_SEARCH_PAUSE_S = 3.0
VERIFY_DEADLINE_S = 7200.0
FINISHED_STATES = ("success", "warning", "failed")
GOOD_STATES = ("success", "warning")
# Podmieniane w testach: oczekiwanie między próbami odnalezienia nowej sesji.
sleep: Callable[[float], None] = time.sleep


def validate_target(action: str, target: Any) -> dict[str, Any]:
    if action == START:
        value = exact_target(target, {"zadanie"}, "Zadanie kopii trzeba wskazać nazwą (zadanie).")["zadanie"]
        if not isinstance(value, str) or not JOB_NAME.fullmatch(value):
            raise BladAkcji("zle-zadanie", "Nazwa zadania kopii jest niepoprawna.")
        return {"zadanie": value}
    if action == CREATE_STORAGE:
        value = exact_target(target, {"katalog"}, "Katalog trzeba wskazać ścieżką (katalog).")["katalog"]
        if not isinstance(value, str) or not DIRECTORY.fullmatch(value) or ".." in value.split("/"):
            raise BladAkcji("zle-zadanie", "Ścieżka katalogu pamięci różnicowej jest niepoprawna.")
        return {"katalog": value}
    return {"przebieg": validate_run_id(exact_target(target, {"przebieg"}, "Cofnięcie trzeba wskazać przebiegiem (przebieg).")["przebieg"])}


# --- odczyt agenta ------------------------------------------------------------------------------

def _veeam(k: Kontekst, argv: list[str], limit_s: float = LIMIT_S) -> tuple[int, str]:
    return run_as_root(k, ["veeamconfig", *argv], limit_s)


def _jobs(k: Kontekst) -> list[str]:
    code, text = _veeam(k, ["job", "list"])
    if code != 0:
        raise refusal("cel-niedozwolony", f"Agent kopii Veeam nie odpowiada (veeamconfig job list: {ostatni_wiersz(text)}). Najpierw sprawdź usługę veeamservice.")
    return [row["Name"] for row in kopie._tabela(text) if row.get("Name")]


def _sessions(k: Kontekst) -> list[dict[str, Any]]:
    code, text = _veeam(k, ["session", "list"])
    if code != 0:
        raise refusal("cel-niedozwolony", f"Agent kopii Veeam nie podał listy sesji ({ostatni_wiersz(text)}).")
    return kopie._sesje(text)


def _session_error(k: Kontekst, session: dict[str, Any]) -> str | None:
    return kopie._blad_sesji(lambda argv, czas: _veeam(k, argv[1:], czas), str(session["id"]))


def _snapshot_location(k: Kontekst) -> str | None:
    """`[snapshot] location` z `/etc/veeam/veeam.ini` (wiersze zakomentowane są pomijane) albo None."""
    try:
        text = (k.korzen / INI_PATH).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    in_section = False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            in_section = line.lower() == "[snapshot]"
        elif in_section and not line.startswith("#"):
            name, separator, value = line.partition("=")
            if separator and name.strip().lower() == "location":
                return value.strip() or None
    return None


def _directory_exists(k: Kontekst, path: str) -> bool:
    return (k.korzen / path.lstrip("/")).is_dir()


def _latest_job_session(sessions: list[dict[str, Any]], job: str, states: tuple[str, ...] | None = None) -> dict[str, Any] | None:
    for session in sessions:
        if session.get("zadanie") == job and (session.get("rodzaj") or "").lower() == "backup" and (states is None or session.get("stan") in states):
            return session
    return None


def read_start_state(k: Kontekst, job: str) -> dict[str, Any]:
    """Warunki uruchomienia zadania (sprawdzane przy przygotowaniu i jeszcze raz przy wykonaniu); odmowa mówi, czego brakuje."""
    if job not in _jobs(k):
        raise BladAkcji("cel-zmienil-sie", f"Agent kopii nie ma zadania {job}. Odśwież stronę.")
    sessions = _sessions(k)
    running = [s for s in sessions if s.get("stan") == "running" and (s.get("rodzaj") or "").lower() == "backup"]
    if running:
        raise refusal("cel-niedozwolony", f"Kopia już trwa (zadanie {running[0].get('zadanie')}, sesja {kopie.identyfikator(str(running[0].get('id')))}). Uruchomienie drugiej przerwałoby obie.")
    last = _latest_job_session(sessions, job, FINISHED_STATES)
    error = _session_error(k, last) if last is not None and last["stan"] == "failed" else None
    if error and "snapshot overflow" in error.lower():
        raise refusal("cel-niedozwolony", "Ostatnia kopia przerwana błędem „Snapshot overflow” (zabrakło miejsca na migawkę). Ponowne uruchomienie powtórzy błąd: "
                      "najpierw zwolnij miejsce albo zmniejsz zapisy na dysku.")
    storage = DIFFERENCE_STORAGE_ERROR.search(error or "")
    if storage and not _directory_exists(k, storage.group(1)):
        raise refusal("cel-niedozwolony", f"Brakuje katalogu pamięci różnicowej {storage.group(1)}: kopia zakończy się tym samym błędem. "
                      f"Najpierw przygotuj naprawę „{CREATE_STORAGE}”.")
    return {"sesje": sessions, "ostatnia": last, "blad": error, "udana": _latest_job_session(sessions, job, GOOD_STATES)}


def _describe_session(session: dict[str, Any] | None, error: str | None = None) -> str:
    if session is None:
        return "brak"
    text = f"{session.get('stan')} {session.get('rozpoczeto') or '?'}"
    return text + (f" — {shorten(error, 120)}" if error else "")


# --- uruchomienie zadania -----------------------------------------------------------------------

def prepare_start(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    job = target["zadanie"]
    state = read_start_state(k, job)
    warnings = [
        "Kopia ruszy poza harmonogramem: obciąży dyski i łącze serwera, a na czas kopii agent zrobi migawkę dysku (moduł blksnap).",
        "Skutek zostanie sprawdzony później: sesja ma zakończyć się stanem Success (odczyt odroczony do 2 godzin). Wykonanie zwróci identyfikator sesji.",
    ]
    if state["ostatnia"] is not None and state["ostatnia"]["stan"] in GOOD_STATES:
        warnings.append(f"Ostatnia kopia tego zadania się udała ({state['ostatnia'].get('zakonczono') or 'czas nieznany'}): sprawdź, czy kolejna jest potrzebna.")
    details = [
        ("Polecenie", f"veeamconfig job start --name {job}"), ("Zadanie", job), ("Serwer", settings.serwer),
        ("Ostatnia próba", _describe_session(state["ostatnia"], state["blad"])), ("Ostatnia udana kopia", _describe_session(state["udana"])),
    ]
    return OpisAkcji(
        f"Uruchomić kopię zapasową zadania {job} na serwerze {settings.serwer}?", warnings, "srednie",
        "kopia obciąża dyski i łącze, a w jej trakcie działa migawka dysku.", "nie",
        "Uruchomionej kopii nie cofa się z tej strony (powstaje nowy punkt przywracania). Trwającą kopię można przerwać w panelu kopii OVH.", details,
    )


def execute_start(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    job = target["zadanie"]
    state = read_start_state(k, job)
    known = {str(s["id"]) for s in state["sesje"]}
    started_at = k.teraz_unix()
    code, text = _veeam(k, ["job", "start", "--name", job], START_LIMIT_S)
    if code != 0:
        raise execution_error(f"Agent kopii nie uruchomił zadania {job}: {ostatni_wiersz(text)}")
    session = None
    for attempt in range(SESSION_SEARCH_ATTEMPTS):
        if attempt:
            sleep(SESSION_SEARCH_PAUSE_S)
        candidates = [s for s in _sessions(k) if str(s["id"]) not in known and s.get("zadanie") == job and (s.get("rodzaj") or "").lower() == "backup"]
        if candidates:
            session = candidates[0]
            break
    if session is None:
        checks = [Kontrola("nowa sesja kopii", "sesja zadania widoczna na liście", "polecenie przyjęte, sesji jeszcze nie widać", False)]
        return action_result(f"Agent przyjął polecenie uruchomienia zadania {job}, ale nowej sesji nie widać na liście. Sprawdź listę sesji za chwilę.", SKUTEK_CZESCIOWO, checks,
                             {"zadanie": job})
    session_id = kopie.identyfikator(str(session["id"])) or str(session["id"])
    checks = [Kontrola("nowa sesja kopii", "sesja zadania widoczna na liście", f"sesja {session_id}, stan {session['stan']}", session["stan"] != "failed")]
    if session["stan"] == "failed":
        error = _session_error(k, session) or "brak opisu błędu"
        return action_result(f"Kopia zadania {job} zakończyła się błędem zaraz po uruchomieniu: {shorten(error, 160)}", SKUTEK_BRAK, checks,
                             {"zadanie": job, "sesja": session_id, "stan": session["stan"]})
    store = RunStore(settings)
    run_id = store.record(START, target, settings.serwer, started_at, {"sesja": session_id, "zadanie": job})
    return action_result(
        f"Kopia zadania {job} ruszyła (sesja {session_id}). Wynik będzie znany po jej zakończeniu — weryfikacja sprawdza stan sesji do 2 godzin.", SKUTEK_OK, checks,
        {"zadanie": job, "sesja": session_id, "stan": session["stan"], "przebieg": run_id},
    )


def baseline_start(k: Kontekst, target: dict[str, Any]) -> dict[str, Any]:
    """Odczyt bazowy po wykonaniu: najnowsza sesja zadania (do niej weryfikator dopytuje się o stan)."""
    session = _latest_job_session(_sessions(k), target["zadanie"])
    return {"sesja": kopie.identyfikator(str(session["id"])) if session else None}


def verify_start(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    job = run.cel.get("zadanie", "")
    try:
        sessions = _sessions(k)
    except BladAkcji as error:
        return verification([Kontrola("lista sesji", "agent podał listę", shorten(error.komunikat, 120), False)])
    wanted = run.baza.get("sesja")
    if wanted:
        session = next((s for s in sessions if kopie.identyfikator(str(s["id"])) == wanted), None)
    else:
        session = next((s for s in sessions if s.get("zadanie") == job and (s.get("rodzaj") or "").lower() == "backup"
                        and (unix_z_iso(s.get("rozpoczeto")) or 0) >= run.start_unix - 300), None)
    if session is None:
        return verification([Kontrola("sesja kopii", "sesja widoczna na liście", "sesji nie ma na liście", False)])
    state = str(session.get("stan"))
    if state == "running":
        return verification([Kontrola("sesja kopii", "Success", "trwa (Running)", False)], running=True)
    check = Kontrola("sesja kopii", "Success", f"{state} ({session.get('zakonczono') or 'bez czasu końca'})", state in GOOD_STATES)
    if state == "failed":
        # Kopia zakończona błędem to porażka rozstrzygnięta: kolejka nie czeka z nią do terminu 2 godzin.
        return verification([check, Kontrola("przyczyna błędu", "brak błędu", shorten(_session_error(k, session) or "brak opisu w dzienniku sesji", 160), False)], final=True)
    return verification([check])


# --- katalog pamięci różnicowej -----------------------------------------------------------------

def _check_storage_path(k: Kontekst, path: str) -> None:
    location = _snapshot_location(k)
    if location is None:
        raise refusal("cel-niedozwolony", "Nie da się odczytać lokalizacji migawek z /etc/veeam/veeam.ini, więc nie wiadomo, czy ten katalog jest właściwy.")
    if os.path.normpath(location) != path:
        raise refusal("cel-niedozwolony", f"Katalog {path} nie jest lokalizacją migawek agenta (w ustawieniach: {location}). Założyć wolno tylko katalog z ustawień.")
    target = k.korzen / path.lstrip("/")
    if os.path.lexists(target):
        raise BladAkcji("cel-zmienil-sie", f"Katalog {path} już istnieje. Odśwież stronę i sprawdź stan kopii.")
    parent = target.parent
    if not parent.is_dir() or parent.is_symlink():
        raise refusal("cel-niedozwolony", f"Katalog nadrzędny {os.path.dirname(path)} nie istnieje albo jest dowiązaniem, więc agent nie dostanie katalogu migawek w tym miejscu. Sprawdź dysk z pamięcią podręczną.")


def prepare_create_storage(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    path = target["katalog"]
    _check_storage_path(k, path)
    return OpisAkcji(
        f"Założyć katalog pamięci różnicowej kopii {path} na serwerze {settings.serwer}?",
        ["Agent Veeam nie zakłada tego katalogu sam: bez niego kopia nocna kończy się błędem „The difference storage path … not found”.",
         "Katalog dostanie prawa 0700 i właściciela root, jak w regule tmpfiles z danaco-config. Niczego innego nie zmienia."],
        "niskie", "pusty katalog bez wpływu na inne programy; właściciel i prawa jak w konfiguracji serwera.", "tak",
        "Cofnięcie usuwa ten katalog poleceniem rmdir, ale tylko gdy jest pusty (po zapisie porcji migawki przez agenta nie da się go cofnąć).",
        [("Polecenie", f"install -d -m 0700 -o root -g root {path}"), ("Katalog", path), ("Serwer", settings.serwer)],
    )


def execute_create_storage(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    path = target["katalog"]
    _check_storage_path(k, path)
    started_at = k.teraz_unix()
    code, text = run_as_root(k, ["install", "-d", "-m", "0700", "-o", "root", "-g", "root", "--", path], LIMIT_S)
    if code != 0:
        raise execution_error(f"Nie udało się założyć katalogu {path}: {ostatni_wiersz(text)}")
    checks = storage_checks(k, path)
    effect = SKUTEK_OK if all(c.ok for c in checks) else SKUTEK_BRAK
    run_id = RunStore(settings).record(CREATE_STORAGE, target, settings.serwer, started_at, {"katalog": path})
    return action_result(f"Katalog pamięci różnicowej {path} istnieje i ma prawa 0700.", effect, checks, {"katalog": path, "przebieg": run_id})


def storage_checks(k: Kontekst, path: str) -> list[Kontrola]:
    target = k.korzen / path.lstrip("/")
    real_root = str(k.korzen) == "/"
    try:
        info = os.lstat(target)
    except OSError:
        return [Kontrola("katalog migawek", "istnieje", "brak", False)]
    return [
        Kontrola("katalog migawek", "zwykły katalog", "katalog" if stat.S_ISDIR(info.st_mode) else "inny obiekt", stat.S_ISDIR(info.st_mode)),
        Kontrola("prawa katalogu", "0700", f"{stat.S_IMODE(info.st_mode):04o}", stat.S_IMODE(info.st_mode) == 0o700),
        Kontrola("właściciel", "root (0)", str(info.st_uid), info.st_uid == 0 or not real_root),
    ]


def baseline_create_storage(k: Kontekst, target: dict[str, Any]) -> dict[str, Any]:
    """Numer przebiegu z zapisu naprawy: kolejka napraw bierze z niego cel cofnięcia (`veeam-difference-storage-remove`)."""
    return {"przebieg": (RunStore(k.ustawienia).latest(CREATE_STORAGE, target) or {}).get("id")}


def verify_create_storage(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    return verification(storage_checks(k, run.cel["katalog"]))


def prepare_remove_storage(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    entry = _undo_entry(settings, target)
    path = entry["dane"]["katalog"]
    _check_empty(k, path)
    return OpisAkcji(
        f"Usunąć pusty katalog pamięci różnicowej {path} na serwerze {settings.serwer}?",
        ["Katalog zostanie usunięty poleceniem rmdir, które działa tylko na pustym katalogu.", "Kolejna kopia zakończy się błędem „difference storage path not found”, dopóki katalog nie powstanie ponownie."],
        "niskie", "usuwany jest pusty katalog założony tą naprawą.", "tak", "Katalog można założyć ponownie naprawą „Załóż katalog pamięci różnicowej”.",
        [("Polecenie", f"rmdir -- {path}"), ("Katalog", path), ("Przebieg", entry["id"])],
    )


def _undo_entry(settings: Ustawienia, target: dict[str, Any]) -> dict[str, Any]:
    return run_for_undo(RunStore(settings), target["przebieg"], (CREATE_STORAGE,))


def _check_empty(k: Kontekst, path: str) -> None:
    directory = k.korzen / path.lstrip("/")
    if not directory.is_dir() or directory.is_symlink():
        raise BladAkcji("cel-zmienil-sie", f"Katalogu {path} już nie ma. Nie ma czego cofać.")
    if any(directory.iterdir()):
        raise refusal("cel-niedozwolony", f"Katalog {path} nie jest pusty (agent zapisał w nim porcje migawki), więc nie wolno go usuwać z tej strony.")


def execute_remove_storage(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    entry = _undo_entry(settings, target)
    path = entry["dane"]["katalog"]
    _check_empty(k, path)
    code, text = run_as_root(k, ["rmdir", "--", path], LIMIT_S)
    if code != 0:
        raise execution_error(f"Nie udało się usunąć katalogu {path}: {ostatni_wiersz(text)}")
    gone = not os.path.lexists(k.korzen / path.lstrip("/"))
    checks = [Kontrola("katalog migawek", "usunięty", "usunięty" if gone else "nadal istnieje", gone)]
    if gone:
        RunStore(settings).mark_reverted(entry["id"], {"by": REMOVE_STORAGE})
    return action_result(f"Katalog {path} usunięty." if gone else f"Katalog {path} nadal istnieje.", SKUTEK_OK if gone else SKUTEK_BRAK, checks, {"katalog": path, "przebieg": entry["id"]})


def verify_remove_storage(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    entry = RunStore(k.ustawienia).get(run.cel["przebieg"])
    path = (entry or {}).get("dane", {}).get("katalog")
    if not path:
        return verification([Kontrola("zapis przebiegu", "istnieje", "brak", False)])
    gone = not os.path.lexists(k.korzen / path.lstrip("/"))
    return verification([Kontrola("katalog migawek", "usunięty", "usunięty" if gone else "nadal istnieje", gone)])


PREPARE = {START: prepare_start, CREATE_STORAGE: prepare_create_storage, REMOVE_STORAGE: prepare_remove_storage}
EXECUTE = {START: execute_start, CREATE_STORAGE: execute_create_storage, REMOVE_STORAGE: execute_remove_storage}
VERIFY = {START: verify_start, CREATE_STORAGE: verify_create_storage, REMOVE_STORAGE: verify_remove_storage}
BASELINE = {START: baseline_start, CREATE_STORAGE: baseline_create_storage}
WINDOWS = {START: (0.0, VERIFY_DEADLINE_S), CREATE_STORAGE: (0.0, 30.0), REMOVE_STORAGE: (0.0, 30.0)}
