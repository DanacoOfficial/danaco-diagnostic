# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zapis konfiguracji konta w obecnym układzie `danaco-users-config/<konto>[/<podprofil>]/`.

Zakres modułu: pliki kandydata, kontrola walidatorem, wykaz zmiennych przy zmianie zmiennej konta głównego, render profilu i brama.

Przebieg zmiany konta (wywołuje go `config_write`):
1. pliki kandydata w obrazie wewnętrznym panelu przechodzą na nazwy i klucze obecnego układu (`candidate_files`);
2. zmiana zmiennej w `environment.json` konta głównego (`danaco-official`) albo jego podprofilu daje zestaw
   `{zmienna: wartość}` (`variable_changes`). Propozycja przechowuje tylko ten zestaw. Pliki towarzyszące (wykaz
   `code-cli-variables.md` i postać maszynowa `variables/code-cli-variables.json`) liczy od nowa `companion_files`: przy podglądzie
   i przy zapisie pod blokadą, na bieżącej treści wykazu. Walidator (CFG-SRC-006) wymaga równości `environment.json` z wartościami wykazu;
3. kontrola kandydata: kopia próbna drzewa `danaco-config` z plikami kandydata i walidator `validate_config.py sources` katalogu konta
   uruchomiony z kopii (`check_candidate`); nic nie trafia do repozytorium ani do profili wyrenderowanych;
4. po zatwierdzeniu: render profilu skonfigurowanym programem (`u.danaco_config.program`, kontrakt jak w dawnym układzie) i brama
   `danaco-config-check run --mode fast --format json` poza sandboxem usługi (`render_profile`, `gate_check`).
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import re
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from . import config_account_files as account_files, config_git, config_trial_repository
from .authentication import BladAkcji
from .context import BladZrodla, Kontekst
from .outside_sandbox import uruchom as run_outside_sandbox
from .settings import Ustawienia

MAIN_ACCOUNTS = account_files.MAIN_ACCOUNTS
INVENTORY_NAME = account_files.INVENTORY_NAME
INVENTORY_PATHS = account_files.INVENTORY_PATHS
MACHINE_INVENTORY_PATH = account_files.MACHINE_INVENTORY_PATH
COMPANION_PATHS = account_files.COMPANION_PATHS
CODE_CLI_DIRECTORY = "danaco-code-cli-config"
VALIDATOR = f"{CODE_CLI_DIRECTORY}/code-cli/config-validator/validate_config.py"
BUILD_VARIABLES = f"{CODE_CLI_DIRECTORY}/variables/build_variables.py"
GATE_PROGRAM = "/usr/local/sbin/danaco-config-check"
PYTHON = "/usr/bin/python3"
CHECK_LIMIT_S = 120.0
RENDER_LIMIT_S = 240.0
GATE_ROWS_LIMIT = 40
# Kolumny wiersza wykazu po podziale na `|` (indeks 0 to tekst przed pierwszym `|`): Nazwa, Typ, Dozwolone, Domyślna, Opis, Klasa, Wartość.
NAME_COLUMN = 1
CLASS_COLUMN = 6
VALUE_COLUMN = 7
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
    """Program wykazu z repozytorium wczytany jako moduł; nie jest rejestrowany w `sys.modules`, więc każde wywołanie czyta bieżącą wersję."""
    path = u.danaco_config.korzen / BUILD_VARIABLES
    spec = importlib.util.spec_from_file_location("panel_build_variables", path)
    if spec is None or spec.loader is None:
        raise BladAkcji("blad-wykonania", f"Nie można wczytać programu wykazu zmiennych {path}.")
    module = importlib.util.module_from_spec(spec)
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
    """Wykaz z nową wartością zmiennych `changes` w zakresie konta `account`; zmienna musi mieć w wykazie klasę `set` z wartością (nie wyliczaną).
    Edytowane są tylko wiersze sekcji 3 i 4 (`module.SECTIONS`), tak jak czyta je `parse_inventory`.
    Wpis zakresu konta równy wartości odziedziczonej jest usuwany."""
    lines = text.split("\n")
    pending = dict(changes)
    section = None
    for number, line in enumerate(lines):
        if line.startswith("## "):
            section = module.SECTIONS.get(line.strip())
            continue
        if section is None or not line.startswith("| `"):
            continue
        cells = ROW_SPLIT.split(line)
        name = cells[NAME_COLUMN].strip().strip("`") if len(cells) > NAME_COLUMN else ""
        if name not in pending:
            continue
        value = pending.pop(name)
        if any(mark in value for mark in ("`", "|", "\n", "\r")):
            raise BladAkcji("zle-zadanie", f"Wartość zmiennej {name} nie może zawierać znaków ` ani | ani nowego wiersza: wykaz zapisuje wartości w komórkach tabeli Markdown.")
        klass = cells[CLASS_COLUMN].strip().strip("`")
        entry = module.parse_value(cells[VALUE_COLUMN].strip(), name)
        if klass != "set" or "values" not in entry:
            raise BladAkcji("cel-niedozwolony", f"Zmienna {name} ma w wykazie klasę {klass}{' (wartość wyliczana)' if 'computed_by' in entry else ''}; "
                                                "w environment.json konta głównego stoją tylko zmienne klasy set z wartością z wykazu. Klasę zmienia się w wykazie.")
        values = dict(entry["values"])
        if module.resolve({"values": values}, account, subprofile) == value:
            continue
        scope = f"{account}/{subprofile}" if subprofile else account
        inherited = {key: val for key, val in values.items() if key != scope}
        if scope in values and module.resolve({"values": inherited}, account, subprofile) == value:
            values = inherited
        else:
            values[scope] = value
        cells[VALUE_COLUMN] = f" {render_value_cell(values)} "
        lines[number] = "|".join(cells)
    if pending:
        raise BladAkcji("cel-niedozwolony", f"Zmiennych {', '.join(sorted(pending))} nie ma w wykazie zmiennych; zmienną konta głównego dodaje się najpierw do wykazu (klasa set).")
    return "\n".join(lines)


def variable_changes(u: Ustawienia, directory: str, files: dict[str, str | None]) -> dict[str, str]:
    """Zmienione zmienne `{zmienna: wartość}` w `environment.json` kandydata konta głównego albo jego podprofilu.
    Pusty słownik, gdy zmiana ich nie dotyczy. Usunięcie zmiennej to odmowa: zmienne klasy set konta głównego wynikają z wykazu."""
    account = directory.partition("/")[0]
    if account not in MAIN_ACCOUNTS or "environment.json" not in files:
        return {}
    before = _environment_set(current_files(u, directory, ["environment.json"]).get("environment.json"))
    after = _environment_set(files["environment.json"])
    removed = sorted(set(before) - set(after))
    if removed:
        raise BladAkcji("cel-niedozwolony", f"Panel nie usuwa zmiennych {', '.join(removed)} z environment.json konta głównego: zmienne klasy set "
                                            "konta głównego wynikają z wykazu zmiennych (zmiana klasy w wykazie).")
    return {name: value for name, value in after.items() if before.get(name) != value}


def _read_companion(u: Ustawienia, path: str) -> str:
    file = u.danaco_config.korzen / path
    if file.is_symlink() or not file.is_file():
        raise BladAkcji("cel-niedozwolony", f"Plik {path} nie jest zwykłym plikiem repozytorium.")
    try:
        return file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise BladAkcji("cel-niedozwolony", f"Plik {path} jest nieczytelny: {error}") from error


def companion_files(u: Ustawienia, directory: str, changes: dict[str, str]) -> dict[str, str]:
    """Pliki towarzyszące zmianie `changes` (`{zmienna: wartość}`) w koncie `directory`, liczone od nowa na bieżącej treści wykazu: wykaz
    z nową wartością w zakresie konta i postać maszynowa odtworzona tak jak `build_variables.py` (ścieżki względem `danaco-config`).
    Pusty słownik, gdy `changes` jest puste. Odmowa (`BladAkcji`), gdy wykaz po zmianie jest niepoprawny."""
    if not changes:
        return {}
    account, _, subprofile = directory.partition("/")
    module = _load_build_variables(u)
    try:
        texts = [_read_companion(u, path) for path in INVENTORY_PATHS]
        inventory = updated_inventory(module, texts[0], account, changes, subprofile or None)
        variables = module.parse_inventory(inventory)
        registry = json.loads(module.PROGRAM_REGISTRY.read_text(encoding="utf-8")).get("variables", {})
        missing = sorted(n for n in registry if variables.get(n, {}).get("section") != "danaco")
        if missing:
            raise module.InventoryError(f"pozycje rejestru programów bez wiersza w sekcji 4 wykazu: {', '.join(missing)}")
        machine = module.dumps({"schema_version": module.SCHEMA_VERSION, "code_cli_version": module.code_cli_version(),
                                "source": str(module.INVENTORY.relative_to(module.REPOSITORY)), "variables": variables})
    except (module.InventoryError, OSError, ValueError) as error:
        raise BladAkcji("cel-niedozwolony", f"Wykaz zmiennych po tej zmianie jest niepoprawny: {error}") from error
    return {**{path: inventory for path in INVENTORY_PATHS}, MACHINE_INVENTORY_PATH: machine}


def _inventory_rows(text: str, names: set[str]) -> str:
    rows = []
    for line in text.split("\n"):
        if line.startswith("| `") and line.split("|", 2)[NAME_COLUMN].strip().strip("`") in names:
            rows.append(line)
    return "\n".join(rows)


def _machine_entries(text: str, names: set[str]) -> str:
    try:
        variables = json.loads(text).get("variables", {})
    except (ValueError, AttributeError):
        return ""
    return json.dumps({name: variables[name] for name in sorted(names) if name in variables}, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def companion_summary(u: Ustawienia, companions: dict[str, str], names: set[str]) -> tuple[dict[str, str], dict[str, str]]:
    """(obecne, nowe): dla plików towarzyszących tylko zmienione wiersze wykazu i wpisy postaci maszynowej zmienionych zmiennych `names`.
    To dane podglądu (zamiast pełnych treści, około 2 MB): różnicę liczy się na tych skrótach."""
    current: dict[str, str] = {}
    new: dict[str, str] = {}
    for path, text in companions.items():
        before = _read_companion(u, path)
        if path == MACHINE_INVENTORY_PATH:
            current[path], new[path] = _machine_entries(before, names), _machine_entries(text, names)
        else:
            current[path], new[path] = _inventory_rows(before, names), _inventory_rows(text, names)
    return current, new


# --- kontrola kandydata -------------------------------------------------------------------------------------------------------------


def _materialize(link: Path, source: Path) -> None:
    """Zamiana dowiązania w kopii próbnej na prawdziwą kopię katalogu (zapis nie może przejść przez dowiązanie do repozytorium)."""
    if link.is_symlink():
        link.unlink()
        shutil.copytree(source, link, symlinks=True)


def _write(trial: Path, target: Path, text: str | None) -> None:
    """Zapis (albo usunięcie) pliku kandydata w kopii próbnej; katalog nadrzędny po `resolve()` musi leżeć w kopii (dowiązanie poza nią to odmowa)."""
    if not target.parent.resolve().is_relative_to(trial.resolve()):
        raise BladAkcji("cel-niedozwolony", f"Ścieżka {target.relative_to(trial)} prowadzi przez dowiązanie poza kopię próbną, więc niczego nie zapisano.")
    if target.is_symlink():
        target.unlink()
    if text is None:
        with contextlib.suppress(FileNotFoundError):
            target.unlink()
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.parent.resolve().is_relative_to(trial.resolve()):
        raise BladAkcji("cel-niedozwolony", f"Ścieżka {target.relative_to(trial)} prowadzi przez dowiązanie poza kopię próbną, więc niczego nie zapisano.")
    target.write_text(text, encoding="utf-8")


@contextlib.contextmanager
def _trial_base(u: Ustawienia, accounts: set[str]) -> Iterator[Path]:
    """Kopia próbna drzewa `danaco-config`: dowiązania do repozytorium, prawdziwe kopie kont `accounts`, walidatora i `variables/`."""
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
        for account in accounts:
            _materialize(trial / account_files.ACCOUNTS_DIRECTORY / account, root / account_files.ACCOUNTS_DIRECTORY / account)
        yield trial


@contextlib.contextmanager
def trial_tree(u: Ustawienia, directory: str, files: dict[str, str | None], companions: dict[str, str]) -> Iterator[Path]:
    """Kopia próbna drzewa `danaco-config` z plikami kandydata konta `directory` i plikami towarzyszącymi zapisanymi w kopii."""
    accounts = {directory.split("/")[0], *(p.split("/")[1] for p in companions if p.startswith(account_files.ACCOUNTS_DIRECTORY + "/"))}
    with _trial_base(u, accounts) as trial:
        for path, text in files.items():
            _write(trial, trial / account_files.ACCOUNTS_DIRECTORY / directory / path, text)
        for path, text in companions.items():
            _write(trial, trial / path, text)
        yield trial


@contextlib.contextmanager
def scope_trial_tree(u: Ustawienia, directories: list[str], files: dict[str, str | None]) -> Iterator[Path]:
    """Kopia próbna z plikami kandydata zmiany zakresu (ścieżki względem `danaco-config`); zapis nie opuszcza kopii (`zapisz_w_kopii`)."""
    with _trial_base(u, {d.split("/")[0] for d in directories}) as trial:
        for path, text in files.items():
            config_trial_repository.zapisz_w_kopii(trial, u.danaco_config.korzen, path, text)
        yield trial


def _run_validator(k: Kontekst, trial: Path, directories: list[str]) -> None:
    """`validate_config.py sources` na katalogach kont kopii próbnej; odmowa z komunikatem walidatora, gdy kontrola nie przejdzie."""
    argv = [PYTHON, "-I", str(trial / VALIDATOR), "sources", *(str(trial / account_files.ACCOUNTS_DIRECTORY / d) for d in directories)]
    try:
        code, output = config_git.uruchom_polaczone(k, argv, CHECK_LIMIT_S)
    except BladZrodla as error:
        raise BladAkcji("blad-wykonania", f"Nie udało się sprawdzić konfiguracji konta: {error}") from error
    if code != 0:
        reason = " ".join(w.strip() for w in output.splitlines() if w.strip() and " OK" not in w)[:600]
        raise BladAkcji("cel-niedozwolony", f"Konfiguracja tego konta nie przeszła kontroli walidatora, więc niczego nie zapisano. Szczegóły: {reason or 'walidator zakończył się błędem'}")


def check_candidate(k: Kontekst, u: Ustawienia, directory: str, files: dict[str, str | None], companions: dict[str, str]) -> dict[str, str]:
    """Walidator źródeł (`validate_config.py sources`) na katalogu konta w kopii próbnej z plikami kandydata i towarzyszącymi. Wynik: pliki
    kandydata (bez usuwanych); pliki towarzyszące opisuje `companion_summary`. Odmowa z komunikatem walidatora, gdy kontrola nie przejdzie."""
    with trial_tree(u, directory, files, companions) as trial:
        _run_validator(k, trial, [directory])
    return {path: text for path, text in files.items() if text is not None}


def check_scope(k: Kontekst, u: Ustawienia, directories: list[str], files: dict[str, str | None]) -> None:
    """Ta sama kontrola dla zmiany zakresu: jedna kopia próbna z plikami kandydata, walidator na każdym katalogu z `directories`."""
    if directories:
        with scope_trial_tree(u, directories, files) as trial:
            _run_validator(k, trial, directories)


# --- render i brama po zatwierdzeniu -----------------------------------------------------------------------------------------------


def render_profile(k: Kontekst, u: Ustawienia, profile_id: str) -> tuple[int, str]:
    """Render profilu skonfigurowanym programem (`u.danaco_config.program --server <serwer> render <profil>`) poza sandboxem usługi."""
    try:
        return run_outside_sandbox(k, [str(u.danaco_config.program), "--server", u.serwer, "render", profile_id], RENDER_LIMIT_S)
    except BladZrodla as error:
        return 1, str(error)


def _gate_document(output: str) -> dict[str, Any] | None:
    """Dokument JSON raportu bramy z wyjścia programu (ewentualne wiersze przed nim są pomijane); None, gdy wyjście nie zawiera obiektu JSON."""
    start = output.find("{")
    if start < 0:
        return None
    try:
        document, _ = json.JSONDecoder().raw_decode(output[start:])
    except ValueError:
        return None
    return document if isinstance(document, dict) else None


def gate_check(k: Kontekst, u: Ustawienia) -> dict[str, Any]:
    """`danaco-config-check run --mode fast --format json` poza sandboxem; wynik z pól `summary` i `results[]` raportu (bez parsowania tekstu):
    kod wyjścia, podsumowanie, wiersze błędów i ostrzeżeń niewyciszonych plikiem bazowym (`severity` error i warning)."""
    if not os.path.isfile(GATE_PROGRAM):
        return {"kod": None, "podsumowanie": f"brak programu {GATE_PROGRAM}", "wiersze": []}
    try:
        code, output = run_outside_sandbox(k, [GATE_PROGRAM, "run", "--mode", "fast", "--format", "json", "--server", u.serwer], CHECK_LIMIT_S)
    except BladZrodla as error:
        return {"kod": None, "podsumowanie": str(error), "wiersze": []}
    document = _gate_document(output)
    if document is None or not isinstance(document.get("summary"), dict) or not isinstance(document.get("results"), list):
        return {"kod": code, "podsumowanie": "wynik bramy nie jest raportem JSON: " + config_git.ostatnie_wiersze(output, 2), "wiersze": []}
    summary = document["summary"]
    findings = [r for r in document["results"] if isinstance(r, dict) and r.get("severity") in ("error", "warning") and not r.get("baseline")]
    rows = [f"{r['severity']} {r.get('code')} {r.get('subject')}: {r.get('message')}" for r in findings[:GATE_ROWS_LIMIT]]
    text = (f"kontrole {summary.get('checks')}, błędy {summary.get('error')}, ostrzeżenia {summary.get('warning')}, "
            f"informacje {summary.get('notice')}, wyciszone {summary.get('baselined')}")
    shown = [{key: r.get(key) for key in ("code", "severity", "subject", "message")} for r in findings[:GATE_ROWS_LIMIT]]
    return {"kod": code, "podsumowanie": text, "summary": summary, "findings": shown, "wiersze": rows}


def reverse_patch(k: Kontekst, u: Ustawienia, commit: str, paths: list[str]) -> dict[str, str | None]:
    """Treść plików (ścieżki względem `danaco-config`) po odwróceniu zmiany `commit` na bieżących plikach, policzona w katalogu tymczasowym
    (bez dowiązań do repozytorium); plik, którego po odwróceniu nie ma, ma wartość None. Konflikt z późniejszą zmianą to odmowa, podobnie
    niezatwierdzona zmiana pliku towarzyszącego (wykaz, postać maszynowa) w drzewie roboczym."""
    companions = [path for path in paths if is_companion(path)]
    if companions:
        dirty = [w for w in config_git.git_lub_blad(u, "status", "--porcelain", "--", *companions).splitlines() if w.strip()]
        if dirty:
            raise BladAkcji("cel-niedozwolony", f"Pliki towarzyszące zmiany zostały zmienione poza panelem i nie są zatwierdzone: {config_git.opis_zmian_roboczych(dirty)}. "
                                                "Cofnięcie jest wstrzymane.")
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
