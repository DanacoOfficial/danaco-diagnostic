# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kontrole zgodności konfiguracji jako pozycje panelu: nazwy, izolacja modelu, wykaz zmiennych i odciski plików `launch.json` (plan 11.8).
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Kontrole zgodności konfiguracji jako pozycje panelu: nazwy, izolacja modelu, wykaz zmiennych i odciski plików `launch.json` profili w `/etc/danaco/<konto>/<grupa>/<profil>/`.

Kontrole wykonują istniejące programy repozytorium Danaco Config (walidatory nazw, `danaco-model-isolation-check`, `build_variables.py --check`); panel niczego nie zmienia,
tylko zapisuje wynik w pliku `data/checks/danaco-config-rules.json` (format wersji 2 z `kontrole_zewnetrzne`), więc stan `error` daje alarm krytyczny, a `warning` ostrzeżenie.
Porównanie profili idzie według sekcji `fingerprint` pliku `launch.json` (`schema_version`, `code_cli_version`): profil z inną wersją schematu albo Code CLI niż wykaz zmiennych
to niezgodność. Panel tylko czyta pliki `launch.json`; próbę na sucho renderu i launchera robi kontrola zgodności `danaco-config-drift-check` (poza kodem panelu).
Kontrola zgodności `danaco-config-drift-check` nie obejmuje danaco-server (poza zakresem), więc panel nie pyta drugiego serwera o te pozycje.
Programy z uprawnieniami roota (izolacja, odczyt `launch.json`) idą przez `poza_sandbox` (osobna jednostka `systemd-run`).
"""

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import external_checks as kontrole_zewnetrzne, outside_sandbox as poza_sandbox
from .context import Kontekst, iso
from .files import zapisz_atomowo
from .settings import Ustawienia

SOURCE = "danaco-config-rules"
NAME = "Reguły konfiguracji Danaco Config"
FILE = f"{SOURCE}.json"
VALID_S = 5400
INTERVAL_S = 1800.0
PYTHON = "/usr/bin/python3"
LIMIT_S = 240.0
ISOLATION_PROGRAM = "/usr/local/sbin/danaco-model-isolation-check"
PROFILES_DIR = Path("/etc/danaco")
MAX_PROFILES = 40
MAX_TEXT = 400
READ_FINGERPRINTS = (
    "import glob,json,sys\n"
    "out=[]\n"
    "for p in sorted(glob.glob(sys.argv[1]+'/*/*/*/launch.json')):\n"
    "    name='/'.join(p.split('/')[-4:-1])\n"
    "    try:\n"
    "        d=json.load(open(p,encoding='utf-8'))\n"
    "        f=d.get('fingerprint') or {}\n"
    "        out.append({'profile':name,'schema_version':d.get('schema_version'),'fingerprint':{'schema_version':f.get('schema_version'),'code_cli_version':f.get('code_cli_version')}})\n"
    "    except (OSError,ValueError) as e:\n"
    "        out.append({'profile':name,'error':str(e)[:120]})\n"
    "print(json.dumps(out))\n"
)


def _clip(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_TEXT else text[: MAX_TEXT - 1].rstrip() + "…"


def _check(key: str, name: str, state: str, text: str | None, advice: str | None, since: str) -> dict[str, Any]:
    return {"klucz": key, "nazwa": name, "stan": state, "tekst": _clip(text) if text else None, "rada": advice, "od": since}


def _last_lines(output: str, count: int = 2) -> str:
    lines = [w.strip() for w in output.splitlines() if w.strip()]
    return " | ".join(lines[-count:]) if lines else "brak opisu"


def _run_validator(k: Kontekst, root: Path, key: str, name: str, program: Path, since: str, advice: str) -> dict[str, Any]:
    """Walidator repozytorium: kod 0 zgodne, 1 naruszenia, inny kod to błąd wywołania (też stan `blad`, z opisem)."""
    if not program.is_file():
        return _check(key, name, "uwaga", f"Brak programu kontroli {program.name} w repozytorium.", advice, since)
    code, output = poza_sandbox.uruchom(k, [PYTHON, "-I", str(program), str(root)], LIMIT_S)
    if code == 0:
        return _check(key, name, "ok", "Zgodne z regułami.", None, since)
    if code == 1:
        return _check(key, name, "blad", _last_lines(output), advice, since)
    return _check(key, name, "blad", f"Kontrola nie dała wyniku (kod {code}): {_last_lines(output)}", advice, since)


def names_checks(k: Kontekst, root: Path, since: str) -> list[dict[str, Any]]:
    tests = root / "danaco-server-config" / "tests"
    advice = "Zmień nazwę zgodnie z planem zmiany nazw; wykazy zaległych tylko maleją."
    return [
        _run_validator(k, root, "names-files", "Nazwy plików i katalogów", tests / "file-names-check.py", since, advice),
        _run_validator(k, root, "names-identifiers", "Identyfikatory w kodzie", tests / "identifiers-check.py", since, advice),
    ]


def isolation_check(k: Kontekst, since: str) -> dict[str, Any]:
    name = "Izolacja modelu od poświadczeń i konfiguracji"
    advice = "Uruchom `sudo danaco-model-isolation-check all -v` i usuń niezgodność."
    code, output = poza_sandbox.uruchom(k, [ISOLATION_PROGRAM, "all"], LIMIT_S)
    if code == 0:
        return _check("isolation", name, "ok", "Wszystkie kontrole izolacji zgodne.", None, since)
    mismatched = [w.strip() for w in output.splitlines() if w.startswith("NIEZGODNE")]
    if code == 1 and mismatched:
        return _check("isolation", name, "blad", f"{len(mismatched)} niezgodnych kontroli: " + " | ".join(mismatched[:3]), advice, since)
    return _check("isolation", name, "blad", f"Kontrola izolacji nie dała wyniku (kod {code}): {_last_lines(output)}", advice, since)


def variables_check(k: Kontekst, root: Path, since: str) -> dict[str, Any]:
    name = "Wykaz zmiennych Code CLI"
    program = root / "danaco-code-cli-config" / "variables" / "build_variables.py"
    advice = "Po zmianie wykazu (`code-cli-variables.md`) uruchom `build_variables.py`, potem `build_variables.py --check`; klasa `forbid` nie może wejść do środowiska."
    if not program.is_file():
        return _check("variables", name, "uwaga", "Brak generatora wykazu zmiennych w repozytorium.", advice, since)
    code, output = poza_sandbox.uruchom(k, [PYTHON, "-I", str(program), "--check"], LIMIT_S)
    if code == 0:
        return _check("variables", name, "ok", "Postać maszynowa zgodna z wykazem zmiennych.", None, since)
    return _check("variables", name, "blad", _last_lines(output), advice, since)


def expected_version(root: Path) -> str | None:
    try:
        return json.loads((root / "danaco-code-cli-config" / "variables" / "code-cli-variables.json").read_text(encoding="utf-8")).get("code_cli_version")
    except (OSError, ValueError, AttributeError):
        return None


def fingerprint_check(k: Kontekst, root: Path, profiles_dir: Path, since: str) -> dict[str, Any]:
    """Porównanie sekcji `fingerprint` plików `launch.json` wszystkich profili z wersją Code CLI wykazu zmiennych."""
    name = "Odcisk profili (fingerprint)"
    advice = "Wyrenderuj profile ponownie (`danaco-code-cli render`); stary render kończy start komunikatem „wymagany render”."
    code, output = poza_sandbox.uruchom(k, [PYTHON, "-I", "-c", READ_FINGERPRINTS, str(profiles_dir)], LIMIT_S)
    try:
        profiles = json.loads(output.strip().splitlines()[-1]) if code == 0 else None
    except (ValueError, IndexError):
        profiles = None
    if not isinstance(profiles, list):
        return _check("launch-fingerprint", name, "blad", f"Nie udało się odczytać plików launch.json: {_last_lines(output)}", advice, since)
    if not profiles:
        return _check("launch-fingerprint", name, "blad", f"Brak plików launch.json w {profiles_dir}.", advice, since)
    expected = expected_version(root)
    wrong = [str(p.get("profile")) for p in profiles[:MAX_PROFILES]
             if p.get("error") or (p.get("fingerprint") or {}).get("code_cli_version") != expected or (p.get("fingerprint") or {}).get("schema_version") != p.get("schema_version")]
    schemas = {p.get("schema_version") for p in profiles[:MAX_PROFILES]}
    if wrong:
        return _check("launch-fingerprint", name, "blad", f"Wersja Code CLI według wykazu: {expected}; inny odcisk lub wersja schematu: {', '.join(wrong[:6])}.", advice, since)
    if len(schemas) > 1:
        return _check("launch-fingerprint", name, "blad", "Profile mają różne wersje schematu launch.json.", advice, since)
    return _check("launch-fingerprint", name, "ok", f"{len(profiles)} profili z jednym schematem i wersją Code CLI {expected}.", None, since)


def collect(k: Kontekst, u: Ustawienia, now: float) -> list[dict[str, Any]]:
    root = u.danaco_config.korzen
    since = iso(now) or ""
    checks = names_checks(k, root, since)
    checks.append(isolation_check(k, since))
    checks.append(variables_check(k, root, since))
    checks.append(fingerprint_check(k, root, PROFILES_DIR, since))
    return checks[: kontrole_zewnetrzne.MAKS_KONTROLI]


class Monitor:
    """Jeden przebieg co `INTERVAL_S`: kontrole i zapis pliku w katalogu kontroli; brak repozytorium konfiguracji to brak pliku (nie ma czego kontrolować)."""

    def __init__(self, ustawienia: Ustawienia, kontekst: Callable[[], Kontekst], clock: Callable[[], float] = time.time) -> None:
        self.ustawienia = ustawienia
        self.kontekst = kontekst
        self.clock = clock
        self.last_run = 0.0

    def step(self) -> bool:
        """Prawda, gdy zapisał plik kontroli."""
        now = self.clock()
        if now - self.last_run < INTERVAL_S:
            return False
        if not self.ustawienia.danaco_config.korzen.is_dir():
            return False
        self.last_run = now
        document = kontrole_zewnetrzne.jako_plik(SOURCE, NAME, iso(now), VALID_S, collect(self.kontekst(), self.ustawienia, now))
        target = kontrole_zewnetrzne.katalog(self.ustawienia) / FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        zapisz_atomowo(target, json.dumps(document, ensure_ascii=False), 0o644)
        return True
