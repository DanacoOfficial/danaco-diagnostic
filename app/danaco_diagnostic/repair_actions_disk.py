# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Sprzątanie dysku: `disk-cleanup-run` (istniejące zadanie `danaco-disk-usage cleanup`), jego cofnięcie z kosza (`disk-cleanup-restore`) i `trash-empty`.

`danaco-disk-usage cleanup` czyści pamięci podręczne po wieku i limitach (reguły `/danaco-nexus/danaco-services/danaco-diagnostic/config/disk-usage.json`) oraz Docker, a pliki kasuje przez nakładkę kosza z
konfiguracji. Okno przygotowania pokazuje plan z `cleanup --dry-run --all` (lista i rozmiar po regułach); filtr `obszar` (identyfikator reguły z konfiguracji albo
`docker`) działa przez tymczasową konfigurację z jedną regułą (`--config`), bo sam program nie ma opcji `--area`. Z przebiegu zapisywane są wpisy kosza (lista `kosz-lista`
po przebiegu, wpisy spod ścieżek planu): cofnięcie przywraca je przez `kosz-przywroc`, a weryfikacja sprawdza kod 0, zniknięcie pozycji z planu i przyrost kosza.
Na danaco-server konfiguracja mówi, że katalog pamięci podręcznych leży poza zakresem nakładki kosza (usunięcie od razu): wtedy przyrostu kosza nie będzie, wynik ma
`skutek=czesciowo` i nie ma czego cofać. Polecenia narzędzi bez trybu próbnego (np. `uv cache prune`) i Docker są nieodwracalne.

`trash-empty` opróżnia kosz na stałe (`kosz-oproznij`), ryzyko wysokie, nieodwracalne; wolno go przygotować tylko gdy kosz ma więcej niż 10 GiB, a dysk kosza jest na
progu krytycznym. Skutek: wpisy usunięte i dysk poniżej progu krytycznego.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from typing import Any

from . import trash as kosz, server_files as pliki_serwerow, outside_sandbox as poza_sandbox
from .context import SRODOWISKO_POLECEN, BladLimituCzasu, BladPolecenia, Kontekst, bajty_tekst, unix_z_iso
from .action_description import OpisAkcji
from .files import zapisz_atomowo
from .outside_sandbox import ostatni_wiersz
from .repair_actions_common import (
    SKUTEK_BRAK, SKUTEK_CZESCIOWO, SKUTEK_OK, Kontrola, Przebieg, RunStore, WynikWeryfikacji, action_result, effect_from_checks, exact_target, execution_error,
    read_command, refusal, run_as_root, run_for_undo, shorten, validate_run_id, verification,
)
from .settings import Ustawienia
from .authentication import BladAkcji

CLEANUP = "disk-cleanup-run"
RESTORE = "disk-cleanup-restore"
TRASH_EMPTY = "trash-empty"
ACTIONS = (CLEANUP, RESTORE, TRASH_EMPTY)
PROGRAM = "/usr/local/sbin/danaco-disk-usage"
CONFIG = "etc/danaco/disk-usage.json"
AREA = re.compile(r"^[a-z0-9-]{1,60}$")
MOUNT = re.compile(r"^/[A-Za-z0-9._@+-]+(?:/[A-Za-z0-9._@+-]+){0,6}$|^/$")
DRY_RUN_LIMIT_S = 25.0
CLEANUP_LIMIT_S = 120.0
FILES_LIMIT_S = 120.0
TRASH_MIN_GIB = 10
RESTORE_BATCH = 100
MAX_PLAN_ITEMS = 20000
MAX_RECORDED_ENTRIES = 5000
UNITS = {"B": 1, "kB": 10**3, "MB": 10**6, "GB": 10**9, "TB": 10**12}
SIZE = r"\d+(?:,\d)?\s?(?:B|kB|MB|GB|TB)"
HEADER = re.compile(rf"^\[(?P<id>[a-z0-9-]+)\] (?P<path>/.+?): (?P<total>{SIZE}), do usunięcia (?P<free>{SIZE}) w (?P<count>\d+) pozycjach")
COMMAND = re.compile(r"^\[(?P<id>[a-z0-9-]+)\] (?P<path>/.+?): uruchomiłby `(?P<command>[^`]+)`")
DOCKER = re.compile(rf"^\[docker\] obrazy bez znacznika starsze niż \d+ d: (?P<count>\d+) szt\., (?P<size>{SIZE})")
ITEM = re.compile(rf"^\s{{4}}\s*(?P<size>{SIZE})\s+(?P<age>\d+ [a-z]+)\s+(?P<path>/.+)$")
DELETED = re.compile(r"^\[(?P<id>[a-z0-9-]+)\] (?P<path>/.+?): przez nakładkę kosza (?P<done>\d+) z (?P<planned>\d+) pozycji")
TOTAL = re.compile(rf"^Razem zwolni(?:ł|ono)\w* (?P<size>{SIZE})")
BLOCKER_UNITS = ("danaco-disk-usage-cleanup.service",)


def validate_target(action: str, target: Any) -> dict[str, Any]:
    if action == RESTORE:
        return {"przebieg": validate_run_id(exact_target(target, {"przebieg"}, "Cofnięcie trzeba wskazać przebiegiem (przebieg).")["przebieg"])}
    if action == TRASH_EMPTY:
        if target not in ({}, None):
            raise BladAkcji("zle-zadanie", "Opróżnienie kosza nie przyjmuje parametrów.")
        return {}
    if not isinstance(target, dict) or "obszar" not in target or not set(target) <= {"obszar", "punkt"}:
        raise BladAkcji("zle-zadanie", "Sprzątanie trzeba wskazać obszarem (obszar: identyfikator reguły, docker albo wszystkie), opcjonalnie dyskiem (punkt).")
    area = target["obszar"]
    if not isinstance(area, str) or not (area == "wszystkie" or AREA.fullmatch(area)):
        raise BladAkcji("zle-zadanie", "Obszar sprzątania jest niepoprawny.")
    result: dict[str, Any] = {"obszar": area}
    if "punkt" in target:
        if not isinstance(target["punkt"], str) or not MOUNT.fullmatch(target["punkt"]) or ".." in target["punkt"].split("/"):
            raise BladAkcji("zle-zadanie", "Punkt dysku jest niepoprawny.")
        result["punkt"] = target["punkt"]
    return result


# --- narzędzia: rozmiary, dyski, operacje na plikach i koszu -------------------------------------

def parse_size(text: str) -> int:
    match = re.fullmatch(r"(\d+(?:,\d)?)\s?(B|kB|MB|GB|TB)", text.strip())
    if not match:
        return 0
    return int(float(match.group(1).replace(",", ".")) * UNITS[match.group(2)])


def disk_usage_percent(path: str) -> float | None:
    """Zajętość systemu plików jak w `df`: zajęte / (zajęte + dostępne dla użytkownika)."""
    try:
        info = os.statvfs(path)
    except OSError:
        return None
    used = info.f_blocks - info.f_bfree
    total = used + info.f_bavail
    return round(100.0 * used / total, 1) if total else None


def files_operation(k: Kontekst, operation: str, parameters: dict[str, Any], limit_s: float = FILES_LIMIT_S) -> dict[str, Any]:
    """Operacja kosza modułu plików (`danaco-diagnostic pliki <operacja> -` jako root poza sandboxem, jak robi to strona kosza); JSON z wynikiem."""
    argv = [*pliki_serwerow.URUCHOM_POZA_SANDBOX, "--description=danaco-diagnostic-repair-actions", pliki_serwerow.NAKLADKA, "pliki", operation, pliki_serwerow.ARGUMENT_PARAMETROW]
    try:
        result = subprocess.run(argv, input=json.dumps(parameters).encode("ascii") + b"\n", capture_output=True, timeout=limit_s, env=SRODOWISKO_POLECEN, check=False)
    except subprocess.TimeoutExpired as error:
        raise execution_error(f"Operacja kosza {operation} nie skończyła się w {limit_s:g} s.") from error
    except OSError as error:
        raise execution_error(f"Nie udało się uruchomić operacji kosza {operation}.") from error
    if result.returncode != 0:
        raise pliki_serwerow.odmowa_modulu(result.returncode, result.stderr, k.ustawienia.serwer)
    try:
        data = json.loads(result.stdout)
    except ValueError as error:
        raise execution_error("Operacja kosza zwróciła niepoprawną odpowiedź.") from error
    if not isinstance(data, dict):
        raise execution_error("Operacja kosza zwróciła niepoprawną odpowiedź.")
    return data


def load_config(k: Kontekst) -> dict[str, Any]:
    try:
        data = json.loads((k.korzen / CONFIG).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise refusal("cel-niedozwolony", f"Nie da się odczytać konfiguracji czyszczenia {k.korzen / CONFIG}.") from error
    if not isinstance(data, dict):
        raise refusal("cel-niedozwolony", f"Konfiguracja czyszczenia {k.korzen / CONFIG} jest uszkodzona.")
    return data


def cleanable_areas(config: dict[str, Any]) -> list[str]:
    """Obszary, które `cleanup` rzeczywiście czyści: reguły `pliki`, `jednostki` i `polecenie` (nie `obserwuj`) oraz `docker`."""
    areas = [r["id"] for r in config.get("reguly", []) if isinstance(r, dict) and r.get("rodzaj") in ("pliki", "jednostki", "polecenie") and isinstance(r.get("id"), str)]
    if isinstance(config.get("docker"), dict):
        areas.append("docker")
    return areas


def area_config_path(k: Kontekst, settings: Ustawienia, config: dict[str, Any], area: str) -> str | None:
    """Tymczasowa konfiguracja z jedną regułą (albo samym Dockerem); `None` dla `wszystkie` (program czyta domyślną konfigurację)."""
    if area == "wszystkie":
        return None
    if area not in cleanable_areas(config):
        raise BladAkcji("cel-zmienil-sie", f"Konfiguracja czyszczenia nie zawiera obszaru {area}. Odśwież stronę.")
    reduced = {key: value for key, value in config.items() if key not in ("reguly", "docker")}
    reduced["reguly"] = [r for r in config.get("reguly", []) if r.get("id") == area]
    if area == "docker":
        reduced["docker"] = config["docker"]
    path = settings.katalog_danych / "repair-actions-disk-usage-area.json"
    zapisz_atomowo(path, json.dumps(reduced, ensure_ascii=False, indent=1), 0o600)
    return str(path)


def parse_plan(text: str) -> dict[str, Any]:
    """Plan z wyjścia `cleanup --dry-run --all`: reguły z liczbą i rozmiarem pozycji, polecenia narzędzi bez trybu próbnego, Docker i suma."""
    rules: list[dict[str, Any]] = []
    commands: list[dict[str, str]] = []
    docker_bytes = docker_count = 0
    current: dict[str, Any] | None = None
    total = 0
    for line in text.splitlines()[:MAX_PLAN_ITEMS + 500]:
        header = HEADER.match(line)
        if header:
            current = {"id": header["id"], "sciezka": header["path"], "razem_b": parse_size(header["total"]), "do_usuniecia_b": parse_size(header["free"]),
                       "pozycji": int(header["count"]), "pozycje": []}
            rules.append(current)
            continue
        command = COMMAND.match(line)
        if command:
            commands.append({"id": command["id"], "sciezka": command["path"], "polecenie": command["command"]})
            current = None
            continue
        docker = DOCKER.match(line)
        if docker:
            docker_count, docker_bytes = int(docker["count"]), parse_size(docker["size"])
            current = None
            continue
        item = ITEM.match(line)
        if item and current is not None and len(current["pozycje"]) < MAX_PLAN_ITEMS:
            current["pozycje"].append({"sciezka": item["path"], "rozmiar_b": parse_size(item["size"])})
            continue
        summary = TOTAL.match(line)
        if summary:
            total = parse_size(summary["size"])
    return {"reguly": [r for r in rules if r["pozycji"] > 0], "wszystkie_reguly": rules, "polecenia": commands, "docker_b": docker_bytes, "docker_szt": docker_count, "razem_b": total}


def dry_run(k: Kontekst, settings: Ustawienia, area: str) -> dict[str, Any]:
    if not (k.korzen / PROGRAM.lstrip("/")).exists():
        raise refusal("cel-niedozwolony", "Na tym serwerze nie ma programu danaco-disk-usage.")
    config = load_config(k)
    config_path = area_config_path(k, settings, config, area)
    argv = [PROGRAM, *(["--config", config_path] if config_path else []), "cleanup", "--dry-run", "--all"]
    code, text = run_as_root(k, argv, DRY_RUN_LIMIT_S)
    if code != 0:
        raise refusal("cel-niedozwolony", f"Plan sprzątania (cleanup --dry-run) nie powiódł się (kod {code}): {ostatni_wiersz(text)}")
    plan = parse_plan(text)
    plan["konfiguracja"] = config_path
    plan["obszar"] = area
    return plan


def plan_is_empty(plan: dict[str, Any]) -> bool:
    return not plan["reguly"] and not plan["polecenia"] and plan["docker_szt"] == 0 and plan["docker_b"] == 0


def check_not_running(k: Kontekst) -> None:
    for unit in BLOCKER_UNITS:
        code, text = read_command(k, ["systemctl", "is-active", unit])
        if code == 0 and text.strip() in ("active", "activating"):
            raise refusal("cel-niedozwolony", f"Zadanie czyszczenia ({unit}) właśnie trwa. Poczekaj na jego koniec.")


def check_disk_over_threshold(k: Kontekst, settings: Ustawienia, target: dict[str, Any]) -> float | None:
    point = target.get("punkt")
    if point is None:
        return None
    usage = disk_usage_percent(str(k.korzen / point.lstrip("/")))
    if usage is None:
        raise BladAkcji("cel-zmienil-sie", f"Dysku {point} nie ma w systemie. Odśwież stronę.")
    warning = float(settings.progi["dysk_proc"][0])
    if usage < warning:
        raise BladAkcji("cel-zmienil-sie", f"Dysk {point} jest zapełniony w {usage:g}% (próg ostrzeżenia {warning:g}%): alarm już minął, nie ma czego sprzątać.")
    return usage


# --- sprzątanie ---------------------------------------------------------------------------------

def prepare_cleanup(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    check_not_running(k)
    usage = check_disk_over_threshold(k, settings, target)
    plan = dry_run(k, settings, target["obszar"])
    if plan_is_empty(plan):
        raise refusal("cel-niedozwolony", "Plan sprzątania jest pusty: żadna reguła nie wskazuje pozycji do usunięcia (pliki młodsze niż okres ochrony zostają).")
    count = sum(r["pozycji"] for r in plan["reguly"])
    free = sum(r["do_usuniecia_b"] for r in plan["reguly"])
    warnings = [
        "Zadanie usunie pozycje z planu poniżej. Pliki z pamięci podręcznych kasuje przez nakładkę kosza: tam, gdzie trafiają do kosza, można je przywrócić do jego opróżnienia (do 48 godzin).",
        "Miejsce wraca na dysk dopiero po opróżnieniu kosza (osobna naprawa „Opróżnij kosz”, nieodwracalna).",
    ]
    if plan["docker_szt"] or plan["docker_b"]:
        warnings.append(f"Docker: obrazy bez znacznika ({plan['docker_szt']} szt., {bajty_tekst(plan['docker_b'])}) i stara pamięć budowania zostaną usunięte od razu — tego nie da się cofnąć.")
    if plan["polecenia"]:
        warnings.append("Polecenia narzędzi bez trybu próbnego (rozmiar nieznany, nie do cofnięcia): " + "; ".join(c["polecenie"] for c in plan["polecenia"][:4]) + ".")
    details = [("Polecenie", f"danaco-disk-usage cleanup{' (tylko obszar ' + target['obszar'] + ')' if target['obszar'] != 'wszystkie' else ''}"), ("Obszar", target["obszar"]),
               ("Pozycji do usunięcia", str(count)), ("Do zwolnienia", bajty_tekst(free)), ("Plan (dry-run) razem", bajty_tekst(plan["razem_b"]))]
    if usage is not None:
        details.append(("Zajętość dysku teraz", f"{usage:g}%"))
    for rule in plan["reguly"][:12]:
        details.append((f"Reguła {rule['id']}", f"{rule['pozycji']} poz., {bajty_tekst(rule['do_usuniecia_b'])} z {bajty_tekst(rule['razem_b'])}"))
        for item in rule["pozycje"][:3]:
            details.append(("  największa pozycja", f"{bajty_tekst(item['rozmiar_b'])} {item['sciezka']}"))
    risky = bool(plan["docker_szt"] or plan["polecenia"]) or target["obszar"] == "wszystkie"
    return OpisAkcji(
        f"Uruchomić sprzątanie pamięci podręcznych ({'wszystkie obszary' if target['obszar'] == 'wszystkie' else 'obszar ' + target['obszar']}) na serwerze {settings.serwer}?",
        warnings, "srednie" if risky else "niskie",
        "usuwa tylko pliki starsze niż okres ochrony z reguł pamięci podręcznych; kasowanie przechodzi przez kosz, ale Docker i polecenia narzędzi są nieodwracalne." if risky
        else "usuwa tylko pliki starsze niż okres ochrony z jednej pamięci podręcznej przez kosz; pamięć odbuduje się przy następnym użyciu.",
        "częściowo", "Pliki skasowane przez nakładkę kosza przywraca naprawa „Cofnij sprzątanie” do opróżnienia kosza. Docker, polecenia narzędzi i pliki usunięte poza koszem nie wracają.", details,
    )


def list_run_entries(k: Kontekst, plan_paths: list[str], since: float) -> tuple[list[str], bool]:
    """Wpisy kosza z przebiegu: ścieżki w koszu wpisów z czasem usunięcia nie wcześniejszym niż `since` i źródłem pod ścieżką planu."""
    result = files_operation(k, "kosz-lista", {}, 60.0)
    if not result.get("dostepny", True):
        return [], False
    prefixes = tuple(p.rstrip("/") + "/" for p in plan_paths)
    entries = []
    for entry in result.get("wpisy", []):
        removed = unix_z_iso(entry.get("usunieto")) if isinstance(entry, dict) else None
        source = entry.get("zrodlo") if isinstance(entry, dict) else None
        if removed is not None and removed >= since - 2 and isinstance(source, str) and source.startswith(prefixes) and isinstance(entry.get("sciezka"), str):
            entries.append(entry["sciezka"])
    return entries, bool(result.get("obcieto"))


def parse_run(text: str) -> dict[str, Any]:
    done = planned = 0
    errors = []
    for line in text.splitlines():
        match = DELETED.match(line)
        if match:
            done += int(match["done"])
            planned += int(match["planned"])
        elif line.startswith("BŁĄD"):
            errors.append(shorten(line, 160))
    return {"usuniete": done, "planowane": planned, "bledy": errors}


def execute_cleanup(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    check_not_running(k)
    check_disk_over_threshold(k, settings, target)
    plan = dry_run(k, settings, target["obszar"])
    if plan_is_empty(plan):
        raise BladAkcji("cel-zmienil-sie", "Plan sprzątania zrobił się pusty od otwarcia okna: nie ma już czego usuwać. Odśwież stronę.")
    plan_paths = [r["sciezka"] for r in plan["reguly"]]
    started_at = k.teraz_unix()
    argv = [PROGRAM, *(["--config", plan["konfiguracja"]] if plan["konfiguracja"] else []), "cleanup"]
    timed_out = False
    try:
        code, text = poza_sandbox.uruchom(k, argv, CLEANUP_LIMIT_S)
    except BladLimituCzasu:
        code, text, timed_out = -1, "", True
    except BladPolecenia as error:
        raise execution_error(str(error)) from error
    summary = parse_run(text)
    if timed_out:
        entries, truncated = list_run_entries(k, plan_paths, started_at)
        run_id = RunStore(settings).record(CLEANUP, target, settings.serwer, started_at, {
            "kod": None, "wpisy_kosza": entries[:MAX_RECORDED_ENTRIES], "obcieto": truncated, "sciezki_planu": plan_paths, "plan_pozycji": sum(r["pozycji"] for r in plan["reguly"]),
            "usuniete": None, "docker": bool(plan["docker_szt"]), "polecenia": len(plan["polecenia"])})
        checks = [Kontrola("kod wyjścia czyszczenia", "0", f"zadanie działa dłużej niż {CLEANUP_LIMIT_S:g} s i kończy się w tle", False)]
        return action_result("Czyszczenie trwa dłużej niż limit tej strony i dokończy się w tle. Wynik sprawdzi weryfikacja.", SKUTEK_CZESCIOWO, checks,
                             {"przebieg": run_id, "wpisow_kosza": len(entries)})
    if code == 2:
        raise execution_error(f"Czyszczenie przerwane (kod 2): {summary['bledy'][0] if summary['bledy'] else ostatni_wiersz(text)}")
    entries, truncated = list_run_entries(k, plan_paths, started_at)
    planned_items = sum(r["pozycji"] for r in plan["reguly"])
    checks = [Kontrola("kod wyjścia czyszczenia", "0", str(code), code == 0)]
    if planned_items:
        checks.append(Kontrola("pozycje usunięte", f"{planned_items}", str(summary["usuniete"]), summary["usuniete"] >= planned_items))
        checks.append(Kontrola("przyrost kosza", "wpisy z tego przebiegu w koszu", f"{len(entries)} wpisów" + (" (lista obcięta)" if truncated else ""), len(entries) > 0))
    run_id = RunStore(settings).record(CLEANUP, target, settings.serwer, started_at, {
        "kod": code, "wpisy_kosza": entries[:MAX_RECORDED_ENTRIES], "obcieto": truncated, "sciezki_planu": plan_paths, "plan_pozycji": planned_items,
        "usuniete": summary["usuniete"], "docker": bool(plan["docker_szt"]), "polecenia": len(plan["polecenia"]),
        "probka_pozycji": [i["sciezka"] for r in plan["reguly"] for i in r["pozycje"]][:50]})
    effect = effect_from_checks(checks)
    if code != 0 and effect == SKUTEK_OK:
        effect = SKUTEK_CZESCIOWO
    parts = [f"Czyszczenie zakończone kodem {code}: usunięto {summary['usuniete']} z {planned_items} pozycji, w koszu {len(entries)} wpisów."]
    if planned_items and not entries:
        parts.append("Pliki zostały usunięte poza koszem (pamięć podręczna leży poza zakresem nakładki kosza), więc nie ma czego cofać.")
    return action_result(" ".join(parts), effect, checks, {"przebieg": run_id, "usuniete": summary["usuniete"], "wpisow_kosza": len(entries), "kod": code}, summary["bledy"])


def baseline_cleanup(k: Kontekst, target: dict[str, Any]) -> dict[str, Any]:
    return {"przebieg": (RunStore(k.ustawienia).latest(CLEANUP, target) or {}).get("id")}


def _entry_for(k: Kontekst, run: Przebieg, action: str) -> dict[str, Any] | None:
    store = RunStore(k.ustawienia)
    run_id = run.baza.get("przebieg")
    return (store.get(run_id) if run_id else None) or store.latest(action, run.cel)


def verify_cleanup(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    entry = _entry_for(k, run, CLEANUP)
    if entry is None:
        return verification([Kontrola("zapis przebiegu", "istnieje", "brak", False)])
    data = entry["dane"]
    checks = [Kontrola("kod wyjścia czyszczenia", "0", "nieznany (zadanie trwało dłużej niż limit)" if data["kod"] is None else str(data["kod"]), data["kod"] == 0)]
    sample = data.get("probka_pozycji", [])
    if sample:
        remaining = [p for p in sample if os.path.lexists(k.korzen / p.lstrip("/"))]
        checks.append(Kontrola("pozycje z planu", "zniknęły z dysku", f"zostało {len(remaining)} z {len(sample)} sprawdzonych", not remaining))
    if data["plan_pozycji"]:
        trash_now = [p for p in data.get("wpisy_kosza", []) if os.path.lexists(k.korzen / p.lstrip("/"))]
        checks.append(Kontrola("przyrost kosza", "wpisy z przebiegu w koszu", f"{len(trash_now)} z {len(data.get('wpisy_kosza', []))}", bool(trash_now)))
    return verification(checks)


# --- cofnięcie sprzątania -----------------------------------------------------------------------

def _restore_entry(settings: Ustawienia, target: dict[str, Any]) -> dict[str, Any]:
    return run_for_undo(RunStore(settings), target["przebieg"], (CLEANUP,))


def _present_entries(k: Kontekst, entry: dict[str, Any]) -> list[str]:
    return [p for p in entry["dane"].get("wpisy_kosza", []) if os.path.lexists(k.korzen / p.lstrip("/"))]


def prepare_restore(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    entry = _restore_entry(settings, target)
    present = _present_entries(k, entry)
    if not entry["dane"].get("wpisy_kosza"):
        raise refusal("cel-niedozwolony", "Ten przebieg nie zostawił wpisów w koszu (pliki usunięto poza koszem albo to Docker i polecenia narzędzi): nie ma czego przywracać.")
    if not present:
        raise refusal("cel-niedozwolony", "Wpisy tego przebiegu zniknęły z kosza (kosz został opróżniony): przywrócenie nie jest już możliwe.")
    return OpisAkcji(
        f"Przywrócić z kosza {len(present)} pozycji usuniętych sprzątaniem na serwerze {settings.serwer}?",
        ["Pozycje wrócą na swoje miejsca w pamięciach podręcznych. Pozycja, której miejsce zajął nowy plik, zostanie pominięta (konflikt) i opisana w wyniku.",
         "Cofnięcie nie dotyczy Dockera ani poleceń narzędzi, które wykonały się w tym przebiegu."],
        "niskie", "przywracane są pliki pamięci podręcznych z kosza na ich dawne miejsce.", "tak",
        "Sprzątanie można uruchomić ponownie, a pozycje i tak zostaną usunięte przy następnej regule.", [("Polecenie", "kosz-przywroc (wpisy zapisane z przebiegu)"), ("Wpisów w koszu", str(len(present))), ("Przebieg", entry["id"])],
    )


def execute_restore(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    entry = _restore_entry(settings, target)
    present = _present_entries(k, entry)
    if not present:
        raise refusal("cel-niedozwolony", "Wpisy tego przebiegu zniknęły z kosza: przywrócenie nie jest już możliwe.")
    restored = conflicts = failed = 0
    messages: list[str] = []
    for start in range(0, len(present), RESTORE_BATCH):
        result = files_operation(k, "kosz-przywroc", {"wpisy": present[start:start + RESTORE_BATCH], "konflikt": "zapytaj"}, 300.0)
        for row in result.get("wyniki", []):
            status = row.get("status") if isinstance(row, dict) else None
            if status == "przywrocono":
                restored += 1
            elif status == "konflikt":
                conflicts += 1
            else:
                failed += 1
                if isinstance(row, dict) and row.get("komunikat"):
                    messages.append(shorten(str(row["komunikat"]), 120))
    total = len(present)
    checks = [Kontrola("wpisy przywrócone", str(total), str(restored), restored == total)]
    effect = SKUTEK_OK if restored == total else (SKUTEK_CZESCIOWO if restored else SKUTEK_BRAK)
    if restored:
        RunStore(settings).mark_reverted(entry["id"], {"by": RESTORE, "przywrocono": restored})
    return action_result(f"Przywrócono {restored} z {total} pozycji" + (f"; konflikty: {conflicts}" if conflicts else "") + (f"; błędy: {failed}" if failed else "") + ".", effect, checks,
                         {"przebieg": entry["id"], "przywrocono": restored, "konflikty": conflicts, "bledy": failed}, messages[:5])


def verify_restore(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    entry = RunStore(k.ustawienia).get(run.cel["przebieg"])
    if entry is None:
        return verification([Kontrola("zapis przebiegu", "istnieje", "brak", False)])
    left = _present_entries(k, entry)
    return verification([Kontrola("wpisy w koszu", "przeniesione z kosza na miejsce", f"w koszu zostało {len(left)}", not left)])


# --- opróżnienie kosza --------------------------------------------------------------------------

def trash_state(k: Kontekst) -> dict[str, Any]:
    """Rozmiar kosza (ostatni pomiar usługi) i zajętość dysku kosza; kosz niezmierzony to odmowa (nie zgadujemy)."""
    state = kosz.zbierz(k)
    size = state.get("rozmiar_b")
    if size is None:
        raise refusal("cel-niedozwolony", "Rozmiar kosza nie jest jeszcze zmierzony (pomiar trwa w tle). Spróbuj za chwilę.")
    return {"rozmiar_b": size, "wpisy": state.get("wpisy"), "dysk_proc": disk_usage_percent(str(k.ustawienia.kosz)), "sciezka": str(k.ustawienia.kosz)}


def check_trash_empty(k: Kontekst, settings: Ustawienia) -> dict[str, Any]:
    state = trash_state(k)
    critical = float(settings.progi["dysk_proc"][1])
    if state["rozmiar_b"] <= TRASH_MIN_GIB << 30:
        raise refusal("cel-niedozwolony", f"Kosz ma {bajty_tekst(state['rozmiar_b'])}: opróżnienie wolno przygotować dopiero powyżej {TRASH_MIN_GIB} GiB (kosz opróżnia się sam o 21:45 UTC).")
    if state["dysk_proc"] is None or state["dysk_proc"] < critical:
        raise refusal("cel-niedozwolony", f"Dysk kosza jest zapełniony w {state['dysk_proc'] if state['dysk_proc'] is not None else '?'}% (próg krytyczny {critical:g}%): opróżnienie kosza nie jest teraz potrzebne.")
    state["prog_krytyczny"] = critical
    return state


def prepare_trash_empty(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    state = check_trash_empty(k, settings)
    return OpisAkcji(
        f"Opróżnić kosz ({bajty_tekst(state['rozmiar_b'])}) na serwerze {settings.serwer}?",
        ["Wszystkie wpisy kosza zostaną usunięte na stałe. Nic z nich nie da się już przywrócić, także pozycji ze sprzątania pamięci podręcznych.",
         f"Dysk kosza jest zapełniony w {state['dysk_proc']:g}% (próg krytyczny {state['prog_krytyczny']:g}%); po opróżnieniu ma spaść poniżej progu — sprawdzi to weryfikacja."],
        "wysokie", "usunięcie na stałe: kosz jest jedyną drogą powrotu usuniętych plików.", "nie", "Nie ma cofnięcia. Usunięte pliki trzeba odtworzyć z kopii zapasowej.",
        [("Polecenie", "kosz-oproznij"), ("Rozmiar kosza", bajty_tekst(state["rozmiar_b"])), ("Wpisów", str(state["wpisy"])), ("Zajętość dysku", f"{state['dysk_proc']:g}%")],
    )


def execute_trash_empty(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    state = check_trash_empty(k, settings)
    started_at = k.teraz_unix()
    result = files_operation(k, "kosz-oproznij", {}, 3600.0)
    rows = [r for r in result.get("wyniki", []) if isinstance(r, dict)]
    deleted = sum(1 for r in rows if r.get("status") == "usunieto")
    failed = [r for r in rows if r.get("status") != "usunieto"]
    truncated = bool(result.get("obcieto"))
    usage = disk_usage_percent(state["sciezka"])
    critical = state["prog_krytyczny"]
    checks = [
        Kontrola("wpisy usunięte", "wszystkie", f"{deleted} z {len(rows)}" + (", lista obcięta (kosz ma więcej wpisów)" if truncated else ""), not failed and not truncated and deleted > 0),
        Kontrola("zajętość dysku kosza", f"poniżej {critical:g}%", f"{usage:g}%" if usage is not None else "brak odczytu", usage is not None and usage < critical),
    ]
    kosz.oznacz_nieaktualny(k)
    run_id = RunStore(settings).record(TRASH_EMPTY, target, settings.serwer, started_at, {
        "sciezka": state["sciezka"], "przed_b": state["rozmiar_b"], "usunieto": deleted, "bledy": len(failed), "obcieto": truncated, "prog_krytyczny": critical})
    effect = effect_from_checks(checks)
    return action_result(f"Kosz opróżniony: usunięto {deleted} wpisów" + (f", {len(failed)} nie udało się usunąć" if failed else "") + (", w koszu zostały kolejne wpisy" if truncated else "") + ".",
                         effect, checks, {"przebieg": run_id, "usuniete": deleted, "bledy": len(failed)}, [shorten(str(r.get("komunikat")), 120) for r in failed[:5] if r.get("komunikat")])


def baseline_trash_empty(k: Kontekst, target: dict[str, Any]) -> dict[str, Any]:
    return {"przebieg": (RunStore(k.ustawienia).latest(TRASH_EMPTY, target) or {}).get("id")}


def verify_trash_empty(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    entry = _entry_for(k, run, TRASH_EMPTY)
    if entry is None:
        return verification([Kontrola("zapis przebiegu", "istnieje", "brak", False)])
    data = entry["dane"]
    usage = disk_usage_percent(data["sciezka"])
    critical = float(k.ustawienia.progi["dysk_proc"][1])
    return verification([
        Kontrola("wpisy usunięte", "bez błędów", f"{data['usunieto']} usuniętych, {data['bledy']} błędów", data["bledy"] == 0 and data["usunieto"] > 0),
        Kontrola("zajętość dysku kosza", f"poniżej {critical:g}%", f"{usage:g}%" if usage is not None else "brak odczytu", usage is not None and usage < critical),
    ])


PREPARE = {CLEANUP: prepare_cleanup, RESTORE: prepare_restore, TRASH_EMPTY: prepare_trash_empty}
EXECUTE = {CLEANUP: execute_cleanup, RESTORE: execute_restore, TRASH_EMPTY: execute_trash_empty}
VERIFY = {CLEANUP: verify_cleanup, RESTORE: verify_restore, TRASH_EMPTY: verify_trash_empty}
BASELINE = {CLEANUP: baseline_cleanup, TRASH_EMPTY: baseline_trash_empty}
WINDOWS = {CLEANUP: (0.0, 120.0), RESTORE: (0.0, 60.0), TRASH_EMPTY: (0.0, 900.0)}
