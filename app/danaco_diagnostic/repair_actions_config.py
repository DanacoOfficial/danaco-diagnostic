# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wdrożenie obszaru konfiguracji serwera (`config-deploy-area`) z kopią zmienianych plików i cofnięciem z tej kopii (`config-deploy-restore`).

Alarmy `kontrola:danaco-config:wdrozenie-<serwer>-danaco-server-config` mówią, że `danaco-config-deploy --check` znalazło różnice między repozytorium
danaco-server-config a plikami serwera. Naprawa: plan z `--check --area <obszar>` (różnice w oknie przygotowania), kopia zmienianych plików przed zmianą (katalog
`repair-actions/<przebieg>` w danych usługi, prawa 0700, `cp -a` zachowuje właściciela, prawa i dowiązania), `--deploy --area <obszar>` i ponowne `--check` (kod 0).
Cofnięcie przywraca pliki z kopii: plik zmieniony po wdrożeniu (odcisk inny niż zaraz po nim) zostaje pominięty i opisany; plik utworzony przez wdrożenie jest
przenoszony do katalogu kopii (nic nie jest kasowane); po zmianach w `/etc/systemd/system` następuje `daemon-reload`. Wyjątek: `danaco-accounts check` (konta) nie jest
wdrażane tym poleceniem, więc ta naprawa go nie obejmuje. Ryzyko wysokie, wymaga hasła: wdrożenie zmienia pliki systemowe, jednostki systemd, sudoers i fstab.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
from pathlib import Path
from typing import Any

from .context import Kontekst
from .action_description import OpisAkcji
from .outside_sandbox import ostatni_wiersz
from .repair_actions_common import (
    SKUTEK_BRAK, SKUTEK_CZESCIOWO, SKUTEK_OK, Kontrola, Przebieg, RunStore, WynikWeryfikacji, action_result, effect_from_checks, exact_target, execution_error,
    refusal, run_as_root, run_for_undo, shorten, validate_run_id, verification,
)
from .settings import Ustawienia
from .authentication import BladAkcji

DEPLOY = "config-deploy-area"
RESTORE = "config-deploy-restore"
ACTIONS = (DEPLOY, RESTORE)
PROGRAM = "/usr/local/sbin/danaco-config-deploy"
AREA = re.compile(r"^[a-z0-9][a-z0-9._-]*(?:/[a-z0-9][a-z0-9._-]*){0,3}$")
LINE = re.compile(r"^(?P<status>[A-Z][A-Z-]+)\s+(?P<mode>\S+)\s+(?P<path>/\S+)\s+(?P<arrow><-|->)\s+(?P<source>.+)$")
SUMMARY = re.compile(r"^Serwer \S+: zgodne (?P<same>\d+), różnice (?P<diff>\d+), zmienione (?P<changed>\d+), błędy (?P<errors>\d+)")
# Różnice, które `--deploy` zgłasza, ale niczego w nich nie zmienia (pliki poza wykazem: decyzja administratora).
NOT_DEPLOYED = ("OSIEROCONY", "BEZ-ZRODLA", "ROZNA-TRESC-ZRODLA")
NOT_DEPLOYED_PATHS = ("/etc/passwd", "/etc/group")
MAX_FILES = 200
CHECK_LIMIT_S = 60.0
DEPLOY_LIMIT_S = 140.0
COMMAND_LIMIT_S = 60.0
BACKUP_DIR = "repair-actions"
MAX_HASHED_BYTES = 64 << 20


def validate_target(action: str, target: Any) -> dict[str, Any]:
    if action == RESTORE:
        return {"przebieg": validate_run_id(exact_target(target, {"przebieg"}, "Cofnięcie trzeba wskazać przebiegiem (przebieg).")["przebieg"])}
    area = exact_target(target, {"obszar"}, "Obszar trzeba wskazać katalogiem repozytorium (obszar).")["obszar"]
    if not isinstance(area, str) or not AREA.fullmatch(area) or ".." in area.split("/"):
        raise BladAkcji("zle-zadanie", "Obszar wdrożenia jest niepoprawny (katalog repozytorium, np. systemd albo services/caddy).")
    return {"obszar": area}


def fingerprint(path: Path) -> str:
    """Odcisk obiektu na dysku: `brak`, `dowiazanie:<cel>`, `katalog`, `plik:<sha256>:<tryb>` (pliki ponad limit — rozmiar zamiast treści)."""
    try:
        info = os.lstat(path)
    except OSError:
        return "brak"
    if stat.S_ISLNK(info.st_mode):
        return "dowiazanie:" + os.readlink(path)
    if stat.S_ISDIR(info.st_mode):
        return "katalog"
    if info.st_size > MAX_HASHED_BYTES:
        return f"plik:rozmiar:{info.st_size}:{stat.S_IMODE(info.st_mode):o}"
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError:
        return "nieczytelny"
    return f"plik:{digest.hexdigest()}:{stat.S_IMODE(info.st_mode):o}"


# --- plan z `--check` ---------------------------------------------------------------------------

def parse_check(text: str) -> dict[str, Any]:
    changes: list[dict[str, str]] = []
    outside: list[dict[str, str]] = []
    summary: dict[str, int] = {}
    for line in text.splitlines():
        match = LINE.match(line)
        if match:
            row = {"status": match["status"], "tryb": match["mode"], "sciezka": match["path"], "zrodlo": match["source"], "kierunek": match["arrow"]}
            (outside if match["status"] in NOT_DEPLOYED or match["path"] in NOT_DEPLOYED_PATHS else changes).append(row)
            continue
        short = re.match(r"^(?P<status>OSIEROCONY|BEZ-ZRODLA)\s+poza-wykazem\s+(?P<path>/\S+)", line)
        if short:
            outside.append({"status": short["status"], "tryb": "poza-wykazem", "sciezka": short["path"], "zrodlo": "", "kierunek": ""})
            continue
        counts = SUMMARY.match(line)
        if counts:
            summary = {key: int(value) for key, value in counts.groupdict().items()}
    return {"zmiany": changes, "poza_wykazem": outside, "podsumowanie": summary}


def check_area(k: Kontekst, area: str) -> tuple[int, dict[str, Any], str]:
    if not (k.korzen / PROGRAM.lstrip("/")).exists():
        raise refusal("cel-niedozwolony", "Na tym serwerze nie ma programu danaco-config-deploy.")
    code, text = run_as_root(k, [PROGRAM, "--check", "--area", area], CHECK_LIMIT_S)
    return code, parse_check(text), text


def deploy_areas(k: Kontekst, parameters: dict[str, Any] | None = None) -> dict[str, Any]:
    """Obszary repozytorium z różnicami wobec serwera (grupowanie wyniku `--check` po dwóch pierwszych członach ścieżki źródła), do wyboru obszaru wdrożenia. Tylko odczyt."""
    if not (k.korzen / PROGRAM.lstrip("/")).exists():
        raise refusal("cel-niedozwolony", "Na tym serwerze nie ma programu danaco-config-deploy.")
    code, text = run_as_root(k, [PROGRAM, "--check"], CHECK_LIMIT_S)
    plan = parse_check(text)
    if code not in (0, 1):
        raise refusal("cel-niedozwolony", f"Sprawdzenie zgodności nie powiodło się (kod {code}): {ostatni_wiersz(text)}")
    groups: dict[str, list[str]] = {}
    for row in plan["zmiany"]:
        parts = [part for part in row["zrodlo"].split("/") if part][:-1] if row["kierunek"] == "<-" else ["systemd"]
        area = "/".join(parts[:2]) if parts else ""
        if area and AREA.fullmatch(area):
            groups.setdefault(area, []).append(row["sciezka"])
    return {"kod": code, "obszary": [{"obszar": area, "plikow": len(paths), "przyklady": paths[:3]} for area, paths in sorted(groups.items())],
            "poza_wykazem": len(plan["poza_wykazem"]), "podsumowanie": plan["podsumowanie"]}


def repository_dirty(k: Kontekst, settings: Ustawienia) -> str | None:
    """Wiersze `git status --porcelain` klonu serwera albo None, gdy czysto; nieudane sprawdzenie to odmowa (nie wdrażamy niesprawdzonego repozytorium)."""
    clone = f"/{settings.serwer}/danaco-config/danaco-server-config"
    code, text = run_as_root(k, ["git", "-c", "safe.directory=*", "-C", clone, "status", "--porcelain"], 20.0)
    if code != 0:
        raise refusal("cel-niedozwolony", f"Nie udało się sprawdzić repozytorium {clone}: {ostatni_wiersz(text)}")
    return text.strip() or None


def planned(k: Kontekst, settings: Ustawienia, area: str) -> dict[str, Any]:
    code, plan, text = check_area(k, area)
    if code == 0:
        raise refusal("cel-niedozwolony", f"Obszar {area} jest już zgodny z repozytorium (--check: kod 0) albo nie zawiera plików tego serwera. Nie ma czego wdrażać.")
    if code != 1:
        raise refusal("cel-niedozwolony", f"Sprawdzenie obszaru {area} nie powiodło się (kod {code}): {ostatni_wiersz(text)}")
    if not plan["zmiany"]:
        raise refusal("cel-niedozwolony", f"Różnice w obszarze {area} dotyczą plików poza wykazem albo kont (passwd, group): wdrożenie ich nie zmienia, to decyzja administratora.")
    if len(plan["zmiany"]) > MAX_FILES:
        raise refusal("cel-niedozwolony", f"Obszar {area} zmieniłby {len(plan['zmiany'])} plików (limit {MAX_FILES}): wybierz węższy obszar.")
    dirty = repository_dirty(k, settings)
    if dirty:
        raise refusal("cel-niedozwolony", "W repozytorium danaco-server-config są niezatwierdzone zmiany lokalne, więc wdrożenie wdrożyłoby nieopublikowane pliki. Najpierw zatwierdź je albo cofnij: " + shorten(dirty, 120))
    plan["kod"] = code
    return plan


# --- wdrożenie ----------------------------------------------------------------------------------

def prepare_deploy(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    plan = planned(k, settings, target["obszar"])
    changes = plan["zmiany"]
    details = [("Polecenie", f"danaco-config-deploy --deploy --area {target['obszar']}"), ("Obszar", target["obszar"]), ("Plików do zmiany", str(len(changes))),
               ("Pominięte (poza wykazem)", str(len(plan["poza_wykazem"])))]
    details += [(f"{row['status'].lower()}", f"{row['tryb']} {row['sciezka']}") for row in changes[:30]]
    if len(changes) > 30:
        details.append(("…", f"i {len(changes) - 30} kolejnych plików"))
    critical = [r["sciezka"] for r in changes if r["sciezka"].startswith(("/etc/sudoers", "/etc/ssh", "/etc/fstab", "/etc/caddy"))]
    warnings = [
        "Wdrożenie skopiuje pliki z repozytorium danaco-server-config na serwer, założy dowiązania, włączy jednostki i na końcu sprawdzi składnię (visudo, sshd, fstab, systemd, Caddy).",
        "Przed zmianą zostanie zapisana kopia każdego zmienianego pliku; cofnięcie przywróci je z tej kopii (pliki zmienione po wdrożeniu zostaną pominięte).",
        "Po wdrożeniu zmienione usługi trzeba uruchomić ponownie osobno — wdrożenie tego nie robi.",
    ]
    if critical:
        warnings.append("Wśród plików są ustawienia krytyczne (sudoers, ssh, fstab albo Caddy): błąd w nich może odciąć dostęp do serwera albo zatrzymać strony. Pierwsze: " + ", ".join(critical[:3]) + ".")
    return OpisAkcji(
        f"Wdrożyć {len(changes)} plików obszaru {target['obszar']} z repozytorium konfiguracji na serwerze {settings.serwer}?", warnings, "wysokie",
        "zmienia pliki systemowe, jednostki systemd, sudoers albo ustawienia ssh i fstab; błąd w nich może odciąć dostęp albo zatrzymać usługi.", "tak",
        "Cofnięcie przywraca pliki z kopii zapisanej przed wdrożeniem i przenosi pliki utworzone przez wdrożenie do katalogu kopii. Po cofnięciu zmian w jednostkach systemd następuje daemon-reload.",
        details, wymaga_hasla=True,
    )


def _lsattr_immutable(k: Kontekst, paths: list[str]) -> set[str]:
    """Ścieżki z atrybutem niezmienności (`lsattr -d`); brak programu albo błąd odczytu to pusty zbiór."""
    if not paths:
        return set()
    code, text = run_as_root(k, ["lsattr", "-d", "--", *paths], COMMAND_LIMIT_S)
    immutable = set()
    for line in text.splitlines():
        flags, _, path = line.partition(" ")
        if "i" in flags and path:
            immutable.add(path.strip())
    return immutable if code == 0 else immutable


def _backup(k: Kontekst, settings: Ustawienia, run_id: str, rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    directory = settings.katalog_danych / BACKUP_DIR / run_id
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    existing = [r["sciezka"] for r in rows if os.path.lexists(k.korzen / r["sciezka"].lstrip("/"))]
    immutable = _lsattr_immutable(k, existing)
    entries: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        live = row["sciezka"]
        state = fingerprint(k.korzen / live.lstrip("/"))
        entry: dict[str, Any] = {"sciezka": live, "status": row["status"], "tryb": row["tryb"], "przed": state, "kopia": None, "niezmienny": live in immutable}
        if state != "brak":
            copy = directory / f"plik-{index:04d}"
            code, text = run_as_root(k, ["cp", "-a", "--", live, str(copy)], COMMAND_LIMIT_S)
            if code != 0:
                raise execution_error(f"Nie udało się zapisać kopii pliku {live} przed wdrożeniem (nic nie zmieniono): {ostatni_wiersz(text)}")
            entry["kopia"] = str(copy)
        entries.append(entry)
    return entries


def execute_deploy(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    area = target["obszar"]
    plan = planned(k, settings, area)
    store = RunStore(settings)
    started_at = k.teraz_unix()
    run_id = store.new_id()
    files = _backup(k, settings, run_id, plan["zmiany"])
    store.save({"id": run_id, "action": DEPLOY, "cel": target, "serwer": settings.serwer, "start": started_at, "koniec": started_at, "dane": {"pliki": files, "kod_wdrozenia": None, "po": {}}})
    code, text = run_as_root(k, [PROGRAM, "--deploy", "--area", area], DEPLOY_LIMIT_S)
    after = {entry["sciezka"]: fingerprint(k.korzen / entry["sciezka"].lstrip("/")) for entry in files}
    check_code, _, _ = check_area(k, area)
    store.save({"id": run_id, "action": DEPLOY, "cel": target, "serwer": settings.serwer, "start": started_at,
                "dane": {"pliki": files, "kod_wdrozenia": code, "po": after, "kod_kontroli": check_code, "katalog_kopii": str(settings.katalog_danych / BACKUP_DIR / run_id)}})
    checks = [Kontrola("kod wdrożenia (--deploy)", "0", str(code), code == 0), Kontrola("zgodność obszaru (--check)", "kod 0", f"kod {check_code}", check_code == 0)]
    changed = sum(1 for e in files if after[e["sciezka"]] != e["przed"])
    lines = [shorten(line, 200) for line in text.splitlines() if line.strip()][-8:]
    effect = effect_from_checks(checks)
    message = (f"Wdrożono obszar {area}: zmieniono {changed} z {len(files)} plików, kontrola zgodności kod {check_code}."
               if effect == SKUTEK_OK else f"Wdrożenie obszaru {area} zakończyło się kodem {code}, a kontrola zgodności kodem {check_code}; kopie plików są zapisane (cofnięcie: przebieg {run_id}).")
    return action_result(message, effect, checks, {"przebieg": run_id, "pliki": len(files), "zmienione": changed, "kod_wdrozenia": code}, lines)


def baseline_deploy(k: Kontekst, target: dict[str, Any]) -> dict[str, Any]:
    return {"przebieg": (RunStore(k.ustawienia).latest(DEPLOY, target) or {}).get("id")}


def verify_deploy(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    code, _, text = check_area(k, run.cel["obszar"])
    store = RunStore(k.ustawienia)
    run_id = run.baza.get("przebieg")
    entry = (store.get(run_id) if run_id else None) or store.latest(DEPLOY, run.cel)
    checks = [Kontrola("zgodność obszaru (--check)", "kod 0", f"kod {code}" + ("" if code == 0 else f": {shorten(ostatni_wiersz(text), 100)}"), code == 0)]
    if entry is not None:
        copies = [e for e in entry["dane"]["pliki"] if e.get("kopia")]
        missing = [e["sciezka"] for e in copies if not os.path.lexists(e["kopia"])]
        checks.append(Kontrola("kopie plików przed wdrożeniem", "wszystkie istnieją", "brak: " + ", ".join(missing[:3]) if missing else "wszystkie istnieją", not missing))
    return verification(checks)


# --- cofnięcie ----------------------------------------------------------------------------------

def _undo_entry(settings: Ustawienia, target: dict[str, Any]) -> dict[str, Any]:
    entry = run_for_undo(RunStore(settings), target["przebieg"], (DEPLOY,))
    if entry["dane"].get("kod_wdrozenia") is None and not entry["dane"].get("po"):
        raise refusal("cel-niedozwolony", "Wdrożenie tego przebiegu nie zostało zakończone (brak zapisu stanu po wdrożeniu): nie wiadomo, co przywracać.")
    return entry


def _restorable(k: Kontekst, entry: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(pliki do przywrócenia, pliki pominięte): pominięty jest plik zmieniony po wdrożeniu (odcisk inny niż zaraz po nim) albo bez kopii, której potrzebuje."""
    todo, skipped = [], []
    for item in entry["dane"]["pliki"]:
        current = fingerprint(k.korzen / item["sciezka"].lstrip("/"))
        if current == item["przed"]:
            continue
        if current != entry["dane"]["po"].get(item["sciezka"]):
            skipped.append({**item, "powod": "plik zmieniony po wdrożeniu"})
        elif item["przed"] != "brak" and (not item.get("kopia") or not os.path.lexists(item["kopia"])):
            skipped.append({**item, "powod": "brak kopii pliku"})
        else:
            todo.append(item)
    return todo, skipped


def prepare_restore(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> OpisAkcji:
    entry = _undo_entry(settings, target)
    todo, skipped = _restorable(k, entry)
    if not todo and not skipped:
        raise refusal("cel-niedozwolony", "Wszystkie pliki tego przebiegu mają już zawartość sprzed wdrożenia: nie ma czego cofać.")
    if not todo:
        raise refusal("cel-niedozwolony", "Wszystkie pliki tego przebiegu zmieniono po wdrożeniu albo brakuje ich kopii: cofnięcie niczego nie przywróci.")
    details = [("Polecenie", "cp -a --remove-destination (kopia → plik); pliki utworzone przez wdrożenie przenoszone do katalogu kopii"), ("Plików do przywrócenia", str(len(todo))),
               ("Pominiętych", str(len(skipped))), ("Przebieg", entry["id"])]
    details += [("przywróć" if r["przed"] != "brak" else "przenieś", r["sciezka"]) for r in todo[:30]]
    details += [("pomiń: " + r["powod"], r["sciezka"]) for r in skipped[:10]]
    return OpisAkcji(
        f"Cofnąć wdrożenie obszaru {entry['cel']['obszar']} ({len(todo)} plików) na serwerze {settings.serwer}?",
        ["Pliki wrócą do zawartości sprzed wdrożenia (z kopii zapisanej przy wdrożeniu). Pliki zmienione po wdrożeniu zostaną pominięte i opisane.",
         "Po zmianach w /etc/systemd/system nastąpi daemon-reload; usług nie uruchamia się ponownie."],
        "wysokie", "zmienia pliki systemowe z powrotem; błąd w nich może odciąć dostęp albo zatrzymać usługi.", "tak",
        "Ponowne wdrożenie obszaru naprawą „Wdróż obszar konfiguracji” przywróci wersję z repozytorium.", details, wymaga_hasla=True,
    )


def _restore_file(k: Kontekst, item: dict[str, Any], backup_dir: Path) -> None:
    live = item["sciezka"]
    if item["przed"] == "brak":
        moved = backup_dir / ("usuniete-" + hashlib.sha1(live.encode()).hexdigest()[:10])
        code, text = run_as_root(k, ["mv", "-T", "--", live, str(moved)], COMMAND_LIMIT_S)
        if code != 0:
            raise execution_error(f"Nie udało się przenieść pliku {live} do katalogu kopii: {ostatni_wiersz(text)}")
        return
    if item.get("niezmienny"):
        run_as_root(k, ["chattr", "-i", "--", live], COMMAND_LIMIT_S)
    code, text = run_as_root(k, ["cp", "-a", "--remove-destination", "--", item["kopia"], live], COMMAND_LIMIT_S)
    if item.get("niezmienny"):
        run_as_root(k, ["chattr", "+i", "--", live], COMMAND_LIMIT_S)
    if code != 0:
        raise execution_error(f"Nie udało się przywrócić pliku {live} z kopii: {ostatni_wiersz(text)}")


def execute_restore(k: Kontekst, settings: Ustawienia, action: str, target: dict[str, Any]) -> dict[str, Any]:
    entry = _undo_entry(settings, target)
    todo, skipped = _restorable(k, entry)
    if not todo:
        raise refusal("cel-niedozwolony", "Nie ma plików, które można bezpiecznie przywrócić (wszystkie zmieniono po wdrożeniu albo brakuje kopii).")
    backup_dir = Path(entry["dane"].get("katalog_kopii") or settings.katalog_danych / BACKUP_DIR / entry["id"])
    failures: list[str] = []
    for item in todo:
        try:
            _restore_file(k, item, backup_dir)
        except BladAkcji as error:
            failures.append(shorten(error.komunikat, 160))
    if any(i["sciezka"].startswith("/etc/systemd/system") for i in todo):
        run_as_root(k, ["systemctl", "daemon-reload"], COMMAND_LIMIT_S)
    matching = [i for i in todo if fingerprint(k.korzen / i["sciezka"].lstrip("/")) == i["przed"]]
    wrong = [i["sciezka"] for i in todo if i not in matching]
    checks = [Kontrola("pliki przywrócone", f"{len(todo)} z kopii", f"{len(matching)} zgodnych z kopią" + (f", rozbieżne: {', '.join(wrong[:3])}" if wrong else ""), not wrong)]
    effect = SKUTEK_OK if not wrong and not skipped else (SKUTEK_CZESCIOWO if matching else SKUTEK_BRAK)
    if not wrong:
        RunStore(settings).mark_reverted(entry["id"], {"by": RESTORE, "przywrocono": len(matching), "pominieto": len(skipped)})
    lines = failures + [f"Pominięto {r['sciezka']}: {r['powod']}" for r in skipped[:10]]
    return action_result(f"Przywrócono {len(matching)} z {len(todo)} plików" + (f", pominięto {len(skipped)}" if skipped else "") + ".", effect, checks,
                         {"przebieg": entry["id"], "przywrocono": len(matching), "pominieto": len(skipped)}, lines)


def verify_restore(k: Kontekst, run: Przebieg) -> WynikWeryfikacji:
    entry = RunStore(k.ustawienia).get(run.cel["przebieg"])
    if entry is None:
        return verification([Kontrola("zapis przebiegu", "istnieje", "brak", False)])
    different = [i["sciezka"] for i in entry["dane"]["pliki"] if fingerprint(k.korzen / i["sciezka"].lstrip("/")) != i["przed"]]
    return verification([Kontrola("pliki sprzed wdrożenia", "zawartość jak przed wdrożeniem", "zgodne" if not different else "inne: " + ", ".join(different[:3]), not different)])


PREPARE = {DEPLOY: prepare_deploy, RESTORE: prepare_restore}
EXECUTE = {DEPLOY: execute_deploy, RESTORE: execute_restore}
VERIFY = {DEPLOY: verify_deploy, RESTORE: verify_restore}
BASELINE = {DEPLOY: baseline_deploy}
WINDOWS = {DEPLOY: (0.0, 60.0), RESTORE: (0.0, 60.0)}
