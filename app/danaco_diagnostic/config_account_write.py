"""Zapis konfiguracji konta w obecnym układzie `danaco-users-config/<konto>[/<podprofil>]/`: pliki kandydata, kontrola walidatorem,
wykaz zmiennych przy zmianie zmiennej konta głównego, render profilu i brama konfiguracji.

Przebieg zmiany konta (wywołuje go `config_write`):
1. pliki kandydata w obrazie wewnętrznym panelu przechodzą na nazwy i klucze obecnego układu (`candidate_files`);
2. zmiana zmiennej w `environment.json` konta głównego (`danaco-official`, `danaco-agent`) albo jego podprofilu dopisuje do tej samej zmiany wiersz wykazu w obu
   kopiach `code-cli-variables.md` (kolumna Wartość, zakres konta albo `<konto>/<podprofil>`) i postać maszynową `variables/code-cli-variables.json`
   (`companion_files`), bo walidator (CFG-SRC-006) wymaga równości `environment.json` z wartościami `set` wykazu;
3. kontrola kandydata: kopia próbna drzewa `danaco-config` z plikami kandydata i walidator `validate_config.py sources` katalogu konta
   uruchomiony z kopii (`check_candidate`); nic nie trafia do repozytorium ani do profili wyrenderowanych;
4. po zatwierdzeniu: `danaco-code-cli-admin render <profil>` i `danaco-config-check run --mode fast` poza sandboxem usługi
   (`render_profile`, `gate_check`).
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from . import config_account_files as account_files, config_git
from .authentication import BladAkcji
from .context import BladZrodla, Kontekst
from .outside_sandbox import uruchom as run_outside_sandbox
from .settings import Ustawienia

MAIN_ACCOUNTS = ("danaco-official", "danaco-agent")
INVENTORY_NAME = "code-cli-variables.md"
INVENTORY_PATHS = tuple(f"{account_files.ACCOUNTS_DIRECTORY}/{a}/{INVENTORY_NAME}" for a in MAIN_ACCOUNTS)
MACHINE_INVENTORY_PATH = "danaco-code-cli-config/variables/code-cli-variables.json"
COMPANION_PATHS = (*INVENTORY_PATHS, MACHINE_INVENTORY_PATH)
CODE_CLI_DIRECTORY = "danaco-code-cli-config"
ADMIN_PROGRAM = f"{CODE_CLI_DIRECTORY}/code-cli/danaco-code-cli-admin"
VALIDATOR = f"{CODE_CLI_DIRECTORY}/code-cli/config-validator/validate_config.py"
BUILD_VARIABLES = f"{CODE_CLI_DIRECTORY}/variables/build_variables.py"
GATE_PROGRAM = "/usr/local/sbin/danaco-config-check"
PYTHON = "/usr/bin/python3"
CHECK_LIMIT_S = 120.0
RENDER_LIMIT_S = 240.0
VALUE_COLUMN = 6
ROW_SPLIT = re.compile(r"(?<!\\)\|")


def is_companion(path: str) -> bool:
    """Ścieżka (względem `danaco-config`) pliku towarzyszącego zmianie zmiennej konta głównego: wykaz w obu kopiach i postać maszynowa."""
    return path in COMPANION_PATHS


def account_directory(u: Ustawienia, project: str, profile: str) -> str | None:
    """Katalog konta albo podprofilu względem `danaco-users-config` (`<konto>` albo `<konto>/<podprofil>`) albo None poza układem kont."""
    directory = config_git.katalog_konta(project, profile)
    if directory and account_files.is_account_directory(u.danaco_config.korzen / account_files.ACCOUNTS_DIRECTORY / directory):
        return directory
    return None


def candidate_files(files: dict[str, str | None]) -> dict[str, str | None]:
    """Pliki kandydata (ścieżki względem katalogu konta) w zapisie obecnego układu: nazwy wewnętrzne JSON → nazwy i klucze obecne."""
    result: dict[str, str | None] = {}
    for path, text in files.items():
        actual, converted = account_files.file_text_to_actual(path, text)
        result[actual] = converted
    return result


def current_files(u: Ustawienia, directory: str, paths: list[str]) -> dict[str, str]:
    """Bieżąca treść plików konta (`paths` względem katalogu konta) i plików towarzyszących (ścieżki względem `danaco-config`)."""
    root = u.danaco_config.korzen
    result = {}
    for path in paths:
        full = root / path if is_companion(path) else root / account_files.ACCOUNTS_DIRECTORY / directory / path
        with contextlib.suppress(OSError, UnicodeDecodeError):
            result[path] = full.read_text(encoding="utf-8")
    return result


# --- wykaz zmiennych przy zmianie zmiennej konta głównego ------------------------------------------------------------------------


def _load_build_variables(u: Ustawienia):
    path = u.danaco_config.korzen / BUILD_VARIABLES
    spec = importlib.util.spec_from_file_location("panel_build_variables", path)
    if spec is None or spec.loader is None:
        raise BladAkcji("blad-wykonania", f"Nie można wczytać programu wykazu zmiennych {path}.")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(spec.name, module)
    spec.loader.exec_module(module)
    return module


def render_value_cell(values: dict[str, str]) -> str:
    """Komórka Wartość wykazu w zapisie legendy: „`v`” dla samego zakresu `all`, inaczej „zakres, zakres: `v`; …” (zakresy z tą samą
    wartością razem, w kolejności pierwszego wystąpienia)."""
    if set(values) == {"all"}:
        return f"`{values['all']}`"
    groups: dict[str, list[str]] = {}
    for scope, value in values.items():
        groups.setdefault(value, []).append(scope)
    return "; ".join(f"{', '.join(scopes)}: `{value}`" for value, scopes in groups.items())


def _environment_set(text: str | None) -> dict[str, str]:
    if not text:
        return {}
    data = json.loads(text)
    values = data.get("set") if isinstance(data, dict) else None
    return {k: v for k, v in values.items() if isinstance(v, str)} if isinstance(values, dict) else {}


def updated_inventory(module: Any, text: str, account: str, changes: dict[str, str], subprofile: str | None = None) -> str:
    """Wykaz z nową wartością zmiennych `changes` w zakresie konta `account`; zmienna musi mieć w wykazie klasę `set` z wartością (nie wyliczaną)."""
    lines = text.split("\n")
    pending = dict(changes)
    for number, line in enumerate(lines):
        if not line.startswith("| `"):
            continue
        cells = ROW_SPLIT.split(line)
        name = cells[1].strip().strip("`") if len(cells) > 1 else ""
        if name not in pending:
            continue
        value = pending.pop(name)
        if "`" in value:
            raise BladAkcji("zle-zadanie", f"Wartość zmiennej {name} nie może zawierać znaku `.")
        klass = cells[VALUE_COLUMN].strip().strip("`")
        entry = module.parse_value(cells[VALUE_COLUMN + 1].strip(), name)
        if klass != "set" or "values" not in entry:
            raise BladAkcji("cel-niedozwolony", f"Zmienna {name} ma w wykazie klasę {klass}{' (wartość wyliczana)' if 'computed_by' in entry else ''}; "
                                                "w environment.json konta głównego stoją tylko zmienne klasy set z wartością z wykazu. Klasę zmienia się w wykazie.")
        values = dict(entry["values"])
        if module.resolve({"values": values}, account, subprofile) == value:
            continue
        values[f"{account}/{subprofile}" if subprofile else account] = value
        cells[VALUE_COLUMN + 1] = f" {render_value_cell(values)} "
        lines[number] = "|".join(cells)
    if pending:
        raise BladAkcji("cel-niedozwolony", f"Zmiennych {', '.join(sorted(pending))} nie ma w wykazie zmiennych; zmienną konta głównego dodaje się najpierw do wykazu (klasa set).")
    return "\n".join(lines)


def companion_files(u: Ustawienia, directory: str, files: dict[str, str | None]) -> dict[str, str]:
    """Pliki towarzyszące zmianie `environment.json` konta głównego (ścieżki względem `danaco-config`): obie kopie wykazu z nową wartością
    w zakresie konta i postać maszynowa odtworzona tak jak `build_variables.py`. Pusty słownik, gdy zmiana nie dotyczy zmiennych konta głównego."""
    account, _, subprofile = directory.partition("/")
    if account not in MAIN_ACCOUNTS or "environment.json" not in files:
        return {}
    before = _environment_set(current_files(u, directory, ["environment.json"]).get("environment.json"))
    after = _environment_set(files["environment.json"])
    removed = sorted(set(before) - set(after))
    if removed:
        raise BladAkcji("cel-niedozwolony", f"Panel nie usuwa zmiennych {', '.join(removed)} z environment.json konta głównego: zmienne klasy set "
                                            "konta głównego wynikają z wykazu zmiennych (zmiana klasy w wykazie).")
    changes = {name: value for name, value in after.items() if before.get(name) != value}
    if not changes:
        return {}
    module = _load_build_variables(u)
    root = u.danaco_config.korzen
    texts = [(root / p).read_text(encoding="utf-8") for p in INVENTORY_PATHS]
    if texts[0] != texts[1]:
        raise BladAkcji("cel-niedozwolony", "Kopie wykazu zmiennych w danaco-official i danaco-agent różnią się; uzgodnij je przed zmianą zmiennej.")
    inventory = updated_inventory(module, texts[0], account, changes, subprofile or None)
    try:
        variables = module.parse_inventory(inventory)
        registry = json.loads(module.PROGRAM_REGISTRY.read_text(encoding="utf-8")).get("variables", {})
        missing = sorted(n for n in registry if variables.get(n, {}).get("section") != "danaco")
        if missing:
            raise module.InventoryError(f"pozycje rejestru programów bez wiersza w sekcji 4 wykazu: {', '.join(missing)}")
        machine = module.dumps({"schema_version": module.SCHEMA_VERSION, "code_cli_version": module.code_cli_version(),
                                "source": str(module.INVENTORY.relative_to(module.REPOSITORY)), "variables": variables})
    except (module.InventoryError, OSError, ValueError) as error:
        raise BladAkcji("cel-niedozwolony", f"Wykaz zmiennych po tej zmianie jest niepoprawny: {error}") from error
    return {**{p: inventory for p in INVENTORY_PATHS}, MACHINE_INVENTORY_PATH: machine}


# --- kontrola kandydata -------------------------------------------------------------------------------------------------------------


def _materialize(link: Path, source: Path) -> None:
    """Zamiana dowiązania w kopii próbnej na prawdziwą kopię katalogu (zapis nie może przejść przez dowiązanie do repozytorium)."""
    if link.is_symlink():
        link.unlink()
        shutil.copytree(source, link, symlinks=True)


def _write(target: Path, text: str | None) -> None:
    if target.is_symlink():
        target.unlink()
    if text is None:
        with contextlib.suppress(FileNotFoundError):
            target.unlink()
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


@contextlib.contextmanager
def trial_tree(u: Ustawienia, directory: str, files: dict[str, str | None], companions: dict[str, str]) -> Iterator[Path]:
    """Kopia próbna drzewa `danaco-config`: dowiązania do repozytorium, prawdziwe kopie katalogu konta, kont z plikami towarzyszącymi,
    walidatora i `variables/` (walidator ustala korzeń repozytorium z położenia swojego pliku), pliki kandydata zapisane w kopii."""
    root = u.danaco_config.korzen
    temporary = u.katalog_danych_config / "tmp"
    temporary.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(prefix="account-trial.", dir=temporary) as name:
        trial = Path(name) / "danaco-config"
        trial.mkdir()
        for entry in root.iterdir():
            if not entry.name.startswith("."):
                (trial / entry.name).symlink_to(entry)
        for parent in (account_files.ACCOUNTS_DIRECTORY, CODE_CLI_DIRECTORY, f"{CODE_CLI_DIRECTORY}/code-cli"):
            link = trial / parent
            link.unlink()
            link.mkdir()
            for entry in (root / parent).iterdir():
                (link / entry.name).symlink_to(entry)
        for real in (f"{CODE_CLI_DIRECTORY}/code-cli/config-validator", f"{CODE_CLI_DIRECTORY}/variables"):
            _materialize(trial / real, root / real)
        accounts = {directory.split("/")[0], *(p.split("/")[1] for p in companions if p.startswith(account_files.ACCOUNTS_DIRECTORY + "/"))}
        for account in accounts:
            _materialize(trial / account_files.ACCOUNTS_DIRECTORY / account, root / account_files.ACCOUNTS_DIRECTORY / account)
        for path, text in files.items():
            _write(trial / account_files.ACCOUNTS_DIRECTORY / directory / path, text)
        for path, text in companions.items():
            _write(trial / path, text)
        yield trial


def check_candidate(k: Kontekst, u: Ustawienia, directory: str, files: dict[str, str | None], companions: dict[str, str]) -> dict[str, str]:
    """Walidator źródeł (`validate_config.py sources`) na katalogu konta w kopii próbnej z plikami kandydata. Wynik: pliki kandydata i pliki
    towarzyszące (podgląd zmiany); odmowa z komunikatem walidatora, gdy kontrola nie przejdzie."""
    with trial_tree(u, directory, files, companions) as trial:
        argv = [PYTHON, "-I", str(trial / VALIDATOR), "sources", str(trial / account_files.ACCOUNTS_DIRECTORY / directory)]
        try:
            code, output = config_git.uruchom_polaczone(k, argv, CHECK_LIMIT_S)
        except BladZrodla as error:
            raise BladAkcji("blad-wykonania", f"Nie udało się sprawdzić konfiguracji konta: {error}") from error
    if code != 0:
        reason = " ".join(w.strip() for w in output.splitlines() if w.strip() and " OK" not in w)[:600]
        raise BladAkcji("cel-niedozwolony", f"Konfiguracja tego konta nie przeszła kontroli walidatora, więc niczego nie zapisano. Szczegóły: {reason or 'walidator zakończył się błędem'}")
    return {**{p: t for p, t in files.items() if t is not None}, **companions}


# --- render i brama po zatwierdzeniu -----------------------------------------------------------------------------------------------


def render_profile(k: Kontekst, u: Ustawienia, profile_id: str) -> tuple[int, str]:
    """`danaco-code-cli-admin render <profil>` poza sandboxem usługi (render zapisuje pliki uruchomienia jako root)."""
    program = str(u.danaco_config.korzen / ADMIN_PROGRAM)
    try:
        return run_outside_sandbox(k, [program, "--server", u.serwer, "render", profile_id], RENDER_LIMIT_S)
    except BladZrodla as error:
        return 1, str(error)


def gate_check(k: Kontekst) -> dict[str, Any]:
    """`danaco-config-check run --mode fast` poza sandboxem; wynik: kod wyjścia, wiersz podsumowania i wiersze błędów i ostrzeżeń."""
    if not os.path.isfile(GATE_PROGRAM):
        return {"kod": None, "podsumowanie": f"brak programu {GATE_PROGRAM}", "wiersze": []}
    try:
        code, output = run_outside_sandbox(k, [GATE_PROGRAM, "run", "--mode", "fast"], CHECK_LIMIT_S)
    except BladZrodla as error:
        return {"kod": None, "podsumowanie": str(error), "wiersze": []}
    lines = [w for w in output.splitlines() if w.strip()]
    summary = next((w for w in reversed(lines) if w.startswith("danaco-config-check:")), lines[-1] if lines else "")
    return {"kod": code, "podsumowanie": summary, "wiersze": [w for w in lines if w.startswith(("BŁĄD", "UWAGA"))][:40]}


def reverse_patch(k: Kontekst, u: Ustawienia, commit: str, paths: list[str]) -> dict[str, str | None]:
    """Treść plików (ścieżki względem `danaco-config`) po odwróceniu zmiany `commit` na bieżących plikach, policzona w katalogu tymczasowym
    (bez dowiązań do repozytorium); plik, którego po odwróceniu nie ma, ma wartość None. Konflikt z późniejszą zmianą to odmowa."""
    patch = config_git.git_lub_blad(u, "diff", "--no-ext-diff", "--no-textconv", "--binary", f"{commit}^", commit, "--", *paths)
    temporary = u.katalog_danych_config / "tmp"
    temporary.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(prefix="account-revert.", dir=temporary) as name:
        work = Path(name)
        for path in paths:
            source = u.danaco_config.korzen / path
            if source.is_file() and not source.is_symlink():
                (work / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, work / path)
        (work / "revert.patch").write_text(patch, encoding="utf-8")
        code, output = config_git.uruchom_polaczone(k, ["git", "-C", str(work), "apply", "-R", "--whitespace=nowarn", str(work / "revert.patch")], 30.0)
        if code != 0:
            raise BladAkcji("cel-niedozwolony", f"Zmiany nie da się cofnąć, bo późniejsze zmiany zmieniły te same wiersze: {config_git.ostatnie_wiersze(output)}")
        result: dict[str, str | None] = {}
        for path in paths:
            target = work / path
            result[path] = target.read_text(encoding="utf-8") if target.is_file() else None
        return result
