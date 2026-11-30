# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Drzewo syntetyczne dla testów edytorów zakresu (instrukcja, bloki, narzędzia MCP, polityka serwera, nowy profil) w obecnym układzie kont: konta główne,
podprofil, pliki instrukcji, rejestr serwerów MCP, polityka serwera, szablon profilu i walidator próbny z kontrolami plików instrukcji i narzędzi."""

import json
from pathlib import Path

from .config_account_helpers import MAIN_ACCOUNT_DIRECTORIES, OTHER_ACCOUNT_DIRECTORY, SUBPROFILE_DIRECTORY, VALIDATOR, build_synthetic_tree, run_git

# Kontrole walidatora źródeł, które dotyczą plików zakresu; ten sam kontrakt co w prawdziwym walidatorze (wymagane pliki, dokładnie jeden z kluczy
# `source` i `layer`, ścieżki względne, nazwy narzędzi MCP).
SCOPE_CHECKS = r'''
for required in ("account.json", "environment.json", "system-prompt.json", "tools.json"):
    if not (directory / required).is_file():
        errors.append(f"{required}: brak wymaganego pliku.")
prompt_path = directory / "system-prompt.json"
if prompt_path.is_file():
    prompt = json.loads(prompt_path.read_text(encoding="utf-8"))
    if ("source" in prompt) == ("layer" in prompt):
        errors.append("system-prompt.json: wymagany dokładnie jeden z kluczy: source albo layer.")
    for source in prompt.get("source") or []:
        if source.startswith("/") or ".." in source.split("/"):
            errors.append(f"system-prompt.json: source {source!r}: wymagana ścieżka względna.")
tools_path = directory / "tools.json"
if tools_path.is_file():
    for name in json.loads(tools_path.read_text(encoding="utf-8")).get("mcp") or []:
        if not re.fullmatch(r"mcp__[A-Za-z0-9][A-Za-z0-9_-]*(__.+)?", name):
            errors.append(f"tools.json: mcp {name!r}: niepoprawna nazwa narzędzia.")
'''
SCOPE_VALIDATOR = VALIDATOR.replace("for error in errors:", SCOPE_CHECKS + "for error in errors:", 1)
# Prawdziwy walidator przyjmuje wiele katalogów (`sources <katalog>...`): próbny uruchamia kontrolę jednego katalogu dla każdego z nich.
VALIDATOR_ENTRY = r'''
import subprocess
import sys
from pathlib import Path

code = 0
for directory in sys.argv[2:]:
    result = subprocess.run([sys.executable, str(Path(__file__).with_name("validate_directory.py")), "sources", directory], capture_output=True, text=True)
    sys.stdout.write(result.stdout)
    code = code or result.returncode
sys.exit(code)
'''
DEPLOY_STUB = "#!/bin/bash\necho 'wdrożenie próbne: zgodne'\n"
MAIN_DIRECTORY = "danaco-official"
LAYER_DIRECTORY = OTHER_ACCOUNT_DIRECTORY
OWN_PROMPT = "danaco-official/danaco-official/system-prompt.md"
TEMPLATE = {
    "account.json": {"name": "Agent kodu", "description": "Szablon testowy.", "template": "code-agent"},
    "environment.json": {"set": {"CLAUDE_X": "4000", "CLAUDE_Y": "a"}},
    "flags.json": {}, "hooks.json": {}, "managed-settings.json": {"disableRemoteControl": True}, "settings.json": {},
    "skills.json": {}, "tools.json": {"mcp": []}, "system-prompt.json": {"source": ["common/danaco-system-prompt.md"]},
}


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_json(path: Path, data: dict) -> None:
    write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def build_scope_tree(root: Path) -> None:
    """Repozytorium git z kontami `danaco-official` (instrukcja `source` z blokiem, hooki z polityki serwera), `danaco-nexus-agent` (instrukcja `layer`)
    i podprofilem `danaco-official/subagent-general` (instrukcja `source` pusta), katalogiem instrukcji, rejestrem MCP, polityką serwera i szablonem."""
    build_synthetic_tree(root)
    users, prompts = root / "danaco-users-config", root / "danaco-system-prompt-config"
    write(root / "danaco-code-cli-config/code-cli/config-validator/validate_directory.py", SCOPE_VALIDATOR)
    write(root / "danaco-code-cli-config/code-cli/config-validator/validate_config.py", VALIDATOR_ENTRY)
    write(prompts / OWN_PROMPT, "Podstawa konta.\n")
    write(prompts / "common/block-a.md", "Blok A.\n")
    write(prompts / "common/block-b.md", "Blok B.\n")
    write(prompts / "common/danaco-system-prompt.md", "Wspólna podstawa.\n")
    write(prompts / LAYER_DIRECTORY / "README.md", "# warstwa\n")
    write_json(users / MAIN_DIRECTORY / "system-prompt.json", {"source": [OWN_PROMPT, "common/block-a.md"]})
    write_json(users / MAIN_DIRECTORY / "tools.json", {"mcp": ["mcp__alpha"], "connectors": False})
    write_json(users / MAIN_DIRECTORY / "hooks.json", {"from_managed_settings": True})
    write_json(users / LAYER_DIRECTORY / "system-prompt.json", {"layer": "<account>"})
    write_json(users / LAYER_DIRECTORY / "tools.json", {"mcp": []})
    write_json(users / SUBPROFILE_DIRECTORY / "system-prompt.json", {"source": []})
    write_json(users / SUBPROFILE_DIRECTORY / "tools.json", {"mcp": []})
    write_json(users / SUBPROFILE_DIRECTORY / "hooks.json", {"from_managed_settings": True})
    for account in (*MAIN_ACCOUNT_DIRECTORIES, LAYER_DIRECTORY):
        write(users / account / "README.md", "# konto\n\n## Wykaz\n| Plik/katalog | Rola | Kto tworzy | Trwały |\n|---|---|---|---|\n| `README.md` | opis | test | tak |\n")
    write(root / "danaco-mcp-programs-config/servers.tsv", "# nazwa\tplik\nalpha\talpha.py\nbeta\tbeta.py\n")
    for server in ("danaco-server", "danaco-nexus"):
        write_json(root / f"danaco-code-cli-config/managed/{server}/managed-settings.json", {"language": "polski", "disableRemoteControl": True})
    write(root / "danaco-code-cli-config/deploy/danaco-managed-deploy", DEPLOY_STUB)
    (root / "danaco-code-cli-config/deploy/danaco-managed-deploy").chmod(0o755)
    for name, data in TEMPLATE.items():
        write_json(root / "danaco-code-cli-config/templates/code-agent" / name, data)
    write(root / "danaco-code-cli-config/templates/code-agent/agents/helper.md", "Agent pomocniczy.\n")
    run_git(root, "add", "-A")
    run_git(root, "commit", "-q", "-m", "zakres: pliki instrukcji, narzędzi i szablon")
