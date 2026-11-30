# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pomocnicze dane testów układu kont: minimalne drzewo syntetyczne `danaco-config` (konto główne, drugie konto, podprofil, wykaz zmiennych, postać
maszynowa) z zredukowaną kopią kontraktu `build_variables.py` i walidatorem próbnym. Testy na tym drzewie działają bez repozytorium danaco-config."""

import json
import re
import subprocess
from pathlib import Path

from danaco_diagnostic import config_account_files as files

PYTHON = "/usr/bin/python3"
GIT_IDENTITY = ("-c", "user.name=test", "-c", "user.email=test@example.invalid")
MAIN_ACCOUNT_DIRECTORIES = ("danaco-official",)
OTHER_ACCOUNT_DIRECTORY = "danaco-nexus-agent"
SUBPROFILE_DIRECTORY = "danaco-official/subagent-general"

# Zredukowana kopia kontraktu programu wykazu z repozytorium danaco-config: te same nazwy, kolumny i zapis legendy co w `build_variables.py`.
BUILD_VARIABLES = r'''
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent
REPOSITORY = DIRECTORY.parents[1]
INVENTORY = REPOSITORY / "danaco-users-config" / "danaco-official" / "code-cli-variables.md"
INVENTORY_COPIES = ()
OUTPUT = DIRECTORY / "code-cli-variables.json"
PROGRAM_REGISTRY = REPOSITORY / "danaco-code-cli-config" / "code-cli" / "danaco-code-cli-variables.json"
RELEASE_RULES = REPOSITORY / "danaco-code-cli-config" / "code-cli" / "release-rules.json"
VERSION_VARIABLE = "DANACO_CODE_CLI_VERSION_FREEZE"
SCHEMA_VERSION = 1
CLASSES = ("set", "unset", "forbid", "ignore")
MAIN_ACCOUNTS = ("danaco-official",)
SCOPES = ("all", *MAIN_ACCOUNTS, "subagent", "subagent-general", *(f"{a}/subagent-general" for a in MAIN_ACCOUNTS))
SECTIONS = {"## 3. Zmienne Code CLI": "code-cli", "## 4. Zmienne Danaco": "danaco"}
CODE_CLI_COLUMNS = ("name", "type", "allowed", "default", "description", "class", "value", "justification", "source")
DANACO_COLUMNS = ("name", "type", "allowed", "default", "description", "class", "value", "justification", "reader", "group", "panel")
SCOPED_VALUE = re.compile(r"([a-z0-9/-]+(?:, [a-z0-9/-]+)*): `([^`]*)`")


class InventoryError(Exception):
    pass


class VersionError(InventoryError):
    pass


def code_cli_version(rules=None) -> str:
    path = rules or RELEASE_RULES
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get(VERSION_VARIABLE)
    except (OSError, ValueError, AttributeError) as error:
        raise VersionError(f"{path}: {error}") from None
    if not isinstance(value, str) or not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise VersionError(f"{path}: {VERSION_VARIABLE} = {value!r}")
    return value


def split_row(line: str) -> list[str]:
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def parse_value(cell: str, name: str) -> dict:
    if cell == "—":
        return {}
    if cell.startswith("wylicza "):
        return {"computed_by": cell.split(" ", 1)[1]}
    whole = re.fullmatch(r"`([^`]*)`", cell)
    if whole:
        return {"values": {"all": whole.group(1)}}
    values: dict[str, str] = {}
    rebuilt = []
    for match in SCOPED_VALUE.finditer(cell):
        for scope in match.group(1).split(", "):
            if scope not in SCOPES:
                raise InventoryError(f"{name}: nieznany zakres wartości: {scope}")
            if scope in values:
                raise InventoryError(f"{name}: zakres {scope} podany dwa razy")
            values[scope] = match.group(2)
        rebuilt.append(match.group(0))
    if not values or "; ".join(rebuilt) != cell:
        raise InventoryError(f"{name}: wartość niezgodna z zapisem z legendy wykazu: {cell}")
    return {"values": values}


def parse_inventory(text: str) -> dict[str, dict]:
    variables: dict[str, dict] = {}
    section = None
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            section = SECTIONS.get(line.strip())
            continue
        if section is None or not line.startswith("| `"):
            continue
        cells = split_row(line)
        columns = CODE_CLI_COLUMNS if section == "code-cli" else DANACO_COLUMNS
        if len(cells) != len(columns):
            raise InventoryError(f"wiersz {number}: {len(cells)} kolumn zamiast {len(columns)}")
        row = dict(zip(columns, cells))
        name = row["name"].strip("`")
        if name in variables:
            raise InventoryError(f"wiersz {number}: zmienna {name} występuje w wykazie dwa razy")
        klass = row["class"].strip("`")
        if klass not in CLASSES:
            raise InventoryError(f"wiersz {number}: {name}: klasa {row['class']}")
        value = parse_value(row["value"], name)
        if (klass == "set") != bool(value):
            raise InventoryError(f"wiersz {number}: {name}: klasa set wymaga wartości")
        entry = {"section": section, "class": klass, **value, "type": row["type"], "allowed": row["allowed"], "default": row["default"],
                 "description": row["description"], "justification": row["justification"]}
        span = re.fullmatch(r"`(-?\d+)\.\.(-?\d+)`", row["allowed"])
        if span:
            entry["range"] = [int(span.group(1)), int(span.group(2))]
        variables[name] = entry
    if not variables:
        raise InventoryError("wykaz nie zawiera wierszy zmiennych")
    return variables


def build(inventory: Path = INVENTORY) -> dict:
    text = inventory.read_text(encoding="utf-8")
    for copy in INVENTORY_COPIES:
        if copy.read_text(encoding="utf-8") != text:
            raise InventoryError(f"kopia wykazu {copy} różni się od {inventory}")
    variables = parse_inventory(text)
    registry = json.loads(PROGRAM_REGISTRY.read_text(encoding="utf-8")).get("variables", {})
    missing = sorted(name for name in registry if variables.get(name, {}).get("section") != "danaco")
    if missing:
        raise InventoryError(f"pozycje rejestru programów bez wiersza w sekcji 4 wykazu: {', '.join(missing)}")
    return {"schema_version": SCHEMA_VERSION, "code_cli_version": code_cli_version(), "source": str(inventory.relative_to(REPOSITORY)), "variables": variables}


def dumps(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def scope_chain(account: str, subprofile: str | None) -> list[str]:
    if subprofile is None:
        return [account, "all"]
    return [f"{account}/{subprofile}", subprofile, f"{account}/subagent", "subagent", "all"]


def resolve(entry: dict, account: str, subprofile: str | None):
    values = entry.get("values") or {}
    for scope in scope_chain(account, subprofile):
        if scope in values:
            return values[scope]
    return None


def profile_environment(data: dict, account: str, subprofile: str | None = None) -> dict[str, str]:
    result = {}
    for name, entry in data["variables"].items():
        if entry["class"] == "set" and "values" in entry:
            value = resolve(entry, account, subprofile)
            if value is not None:
                result[name] = value
    return dict(sorted(result.items()))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        text = dumps(build())
    except (InventoryError, OSError) as error:
        print(f"Błąd wykazu: {error}", file=sys.stderr)
        return 2
    if args.check:
        return 0 if OUTPUT.is_file() and OUTPUT.read_text(encoding="utf-8") == text else 1
    OUTPUT.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''

# Walidator próbny: równość `environment.json` konta głównego z wykazem (CFG-SRC-006) i zakres zmiennych Danaco; korzeń repozytorium jak w prawdziwym walidatorze.
VALIDATOR = r'''
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / "danaco-code-cli-config" / "variables"))
import build_variables as inventory

directory = Path(sys.argv[2]).resolve()
parts = directory.relative_to((root / "danaco-users-config").resolve()).parts
account, subprofile = parts[0], (parts[1] if len(parts) > 1 else None)
data = inventory.build()
values = json.loads((directory / "environment.json").read_text(encoding="utf-8")).get("set") or {}
errors = []
for name, value in values.items():
    entry = data["variables"].get(name)
    if entry is None:
        errors.append(f"set.{name}: zmiennej nie ma w wykazie zmiennych")
    elif entry["section"] == "danaco" and "range" in entry:
        low, high = entry["range"]
        if not re.fullmatch(r"-?\d+", value) or not low <= int(value) <= high:
            errors.append(f"set.{name}: wymagana liczba całkowita z zakresu {low}–{high}")
if account in inventory.MAIN_ACCOUNTS:
    expected = inventory.profile_environment(data, account, subprofile)
    for name in sorted(set(expected) ^ set(values)):
        errors.append(f"environment.json: zestaw zmiennych różny od wykazu: {name}")
    for name in sorted(set(expected) & set(values)):
        if values[name] != expected[name]:
            errors.append(f"environment.json: set.{name}: wartość różna od wykazu, który określa {expected[name]!r}")
for error in errors:
    print("BŁĄD", error)
sys.exit(1 if errors else 0)
'''

INVENTORY = "\n".join([
    "# Wykaz zmiennych", "",
    "## 3. Zmienne Code CLI", "",
    "| Nazwa | Typ | Dozwolone | Domyślna | Opis | Klasa | Wartość | Uzasadnienie | Źródło |",
    "|---|---|---|---|---|---|---|---|---|",
    "| `CLAUDE_X` | liczba | `1..99999` | — | Opis X. | `set` | `4000` | Uzasadnienie. | kod |",
    "| `CLAUDE_Y` | tekst | — | — | Opis Y. | `set` | `a` | Uzasadnienie. | kod |",
    "| `CLAUDE_W` | tekst | — | — | Opis W. | `ignore` | — | Uzasadnienie. | kod |", "",
    "## 4. Zmienne Danaco", "",
    "| Nazwa | Typ | Dozwolone | Domyślna | Opis | Klasa | Wartość | Uzasadnienie | Czytnik | Grupa | Panel |",
    "|---|---|---|---|---|---|---|---|---|---|---|",
    "| `DCC_LIMIT` | liczba | `1..9` | 5 | Opis. | `set` | danaco-official: `5` | Uzasadnienie. | czytnik | — | — |", "",
    "## 5. Uwagi", "",
    "| `CLAUDE_X` | liczba | `1..99999` | — | Wiersz poza sekcjami 3 i 4. | `set` | `1` | Uzasadnienie. | kod |", "",
])


def run_git(root: Path, *arguments: str) -> str:
    return subprocess.run(["git", *GIT_IDENTITY, "-C", str(root), *arguments], capture_output=True, text=True, check=True).stdout


def write_account(directory: Path, profile: str, account: str, environment: dict[str, str]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "account.json").write_text(files.serialize({"name": account, "profile": profile, "account": account}), encoding="utf-8")
    (directory / "environment.json").write_text(files.serialize({"set": environment}), encoding="utf-8")


def build_synthetic_tree(root: Path) -> None:
    """Repozytorium git (gałąź `main`) z kontem głównym `danaco-official`, kontem `danaco-nexus-agent`, podprofilem `danaco-official/subagent-general`, wykazem,
    postacią maszynową, walidatorem próbnym i zredukowanym programem wykazu."""
    users = root / "danaco-users-config"
    environment = {"CLAUDE_X": "4000", "CLAUDE_Y": "a", "DCC_LIMIT": "5"}
    write_account(users / "danaco-official", "danaco-official/danaco-official", "danaco-official", environment)
    write_account(users / OTHER_ACCOUNT_DIRECTORY, "danaco-official/danaco-nexus-agent", "danaco-nexus-agent", environment)
    write_account(users / SUBPROFILE_DIRECTORY, "danaco-official/subagent-general-danaco-official", "danaco-official", {"CLAUDE_X": "4000", "CLAUDE_Y": "a"})
    for account in MAIN_ACCOUNT_DIRECTORIES:
        (users / account / files.INVENTORY_NAME).write_text(INVENTORY, encoding="utf-8")
    code_cli = root / "danaco-code-cli-config" / "code-cli"
    (code_cli / "config-validator").mkdir(parents=True)
    (code_cli / "config-validator" / "validate_config.py").write_text(VALIDATOR, encoding="utf-8")
    (code_cli / "danaco-code-cli-variables.json").write_text('{"variables": {}}\n', encoding="utf-8")
    (code_cli / "release-rules.json").write_text('{"DANACO_CODE_CLI_VERSION_FREEZE": "9.9.9"}\n', encoding="utf-8")
    variables = root / "danaco-code-cli-config" / "variables"
    variables.mkdir(parents=True)
    (variables / "build_variables.py").write_text(BUILD_VARIABLES, encoding="utf-8")
    subprocess.run([PYTHON, "-I", str(variables / "build_variables.py")], check=True, capture_output=True)
    run_git(root, "init", "-q", "-b", "main")
    run_git(root, "add", "-A")
    run_git(root, "commit", "-q", "-m", "start")


def edit_inventory_description(root: Path, skip: str) -> None:
    """Zmiana opisu pierwszego wiersza sekcji 3 innego niż `skip` w wykazie, postać maszynowa przebudowana programem wykazu i całość zatwierdzona:
    zmiana wykazu poza panelem (po podglądzie, przed zapisem)."""
    pattern = re.compile(r"(?<!\\)\|")
    for relative in files.INVENTORY_PATHS:
        path = root / relative
        lines = path.read_text(encoding="utf-8").split("\n")
        section = False
        for number, line in enumerate(lines):
            if line.startswith("## "):
                section = line.startswith("## 3.")
            elif section and line.startswith("| `") and f"`{skip}`" not in line.split("|")[1]:
                cells = pattern.split(line)
                cells[5] = cells[5].rstrip() + " Uzupełnienie testowe. "
                lines[number] = "|".join(cells)
                break
        else:
            raise AssertionError("brak wiersza do zmiany opisu")
        path.write_text("\n".join(lines), encoding="utf-8")
    subprocess.run([PYTHON, "-I", str(root / "danaco-code-cli-config" / "variables" / "build_variables.py")], check=True, capture_output=True)
    run_git(root, "add", "-A")
    run_git(root, "commit", "-q", "-m", "wykaz: uzupełnienie opisu")
