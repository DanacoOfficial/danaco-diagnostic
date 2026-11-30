# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pliki kont w obecnym układzie `danaco-config/danaco-users-config/<konto>[/<podprofil>]/` i ich obraz wewnętrzny panelu.

Render Code CLI czyta dziewięć plików profilu (`render_inputs.SOURCE_FILES` w danaco-code-cli-config): `account.json`, `environment.json`,
`settings.json`, `flags.json`, `tools.json`, `hooks.json`, `skills.json`, `system-prompt.json`, `managed-settings.json`. Panel opisuje miejsce
dawnymi nazwami plików i kluczy (`profile.json`, `zmienne.json` z polem `ustaw` itd.). Ten moduł tłumaczy oba zapisy w obie strony według
`danaco-server-config/rules/rename-map.tsv`: odczyt pliku konta daje obraz wewnętrzny, zapis — plik w obecnym układzie. Klucze bez odpowiednika
przechodzą bez zmiany, więc tłumaczenie jest odwracalne i nie gubi pól. Katalog opcji (`opcje/code-cli.json`) w formacie z polem
`code_cli_version` wskazuje pliki i ścieżki obecnego układu; `catalog_item_to_internal` przekłada je na nazwy wewnętrzne.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ACCOUNTS_DIRECTORY = "danaco-users-config"
ACCOUNT_FILE = "account.json"
MAIN_ACCOUNTS = ("danaco-official",)
INVENTORY_NAME = "code-cli-variables.md"
# Pliki towarzyszące zmianie zmiennej konta głównego (ścieżki względem `danaco-config`): wykaz zmiennych w obu kopiach i jego postać maszynowa.
INVENTORY_PATHS = tuple(f"{ACCOUNTS_DIRECTORY}/{account}/{INVENTORY_NAME}" for account in MAIN_ACCOUNTS)
MACHINE_INVENTORY_PATH = "danaco-code-cli-config/variables/code-cli-variables.json"
COMPANION_PATHS = (*INVENTORY_PATHS, MACHINE_INVENTORY_PATH)
# Nazwa wewnętrzna → plik obecnego układu (kolejność plików miejsca panelu).
ACTUAL_FILE = {
    "profile.json": "account.json",
    "zmienne.json": "environment.json",
    "ustawienia.json": "settings.json",
    "flagi.json": "flags.json",
    "narzedzia.json": "tools.json",
    "hooki.json": "hooks.json",
    "skille.json": "skills.json",
    "instrukcja.json": "system-prompt.json",
    "polityka.json": "managed-settings.json",
}
INTERNAL_FILE = {actual: internal for internal, actual in ACTUAL_FILE.items()}
ACTUAL_FILES = tuple(ACTUAL_FILE.values())

# Klucze wewnętrzne → klucze obecnego układu; wartość krotka (klucz, słownik kluczy podrzędnych) dla obiektów zagnieżdżonych.
KEYS: dict[str, dict[str, Any]] = {
    "profile.json": {
        "nazwa": "name", "opis": "description", "szablon": "template", "serwery": "servers", "wersja": "stage", "wysilek": "effort",
        "model": "model", "konto": "account", "miejsce": "profile", "zrodla_ustawien": "setting_sources", "wyjatek": "exception",
        "tozsamosc": "identity", "katalog_startowy": "start_directory", "zawsze_odblokowane": "always_unlocked",
        "limity": ("limits", {"czas_s": "time_s", "tury": "turns", "podagenci_rownolegle": "parallel_subagents"}),
        "pamiec": ("memory", {"dni": "days", "automatyczna": "automatic"}),
        "jednostka": ("unit", {"nazwy": "names", "zainstaluj": "install"}),
        "terytorium": ("scope", {"zakres": "level", "zapis": "write", "odczyt": "read", "ukryte": "hidden", "siec": "network",
                                 "komputer": "computer", "maszyny": "vms"}),
        "izolacja": ("isolation", {"bwrap": "sandbox", "ukryj_polityke_anthropic": "hide_managed_settings"}),
    },
    "zmienne.json": {"ustaw": "set", "usun": "unset"},
    "flagi.json": {"ustaw": "set", "usun_z_aplikacji": "remove_from_application"},
    "narzedzia.json": {
        "wbudowane": "builtin", "mcp": "mcp", "mcp_aplikacji": "application_mcp", "mcp_tylko_z_miejsca": "mcp_only_from_profile",
        "laczniki_claudeai": "connectors", "programy": ("programs", {"wszystkie": "all", "dziedziny": "categories", "programy": "programs"}),
    },
    "hooki.json": {"dodatkowe": "additional", "pomijane": "skipped", "z_polityki_serwera": "from_managed_settings"},
    "skille.json": {
        "skille": "skills", "polecenia": "commands", "bez_skilli": "forbidden_skills", "skille_wbudowane": "builtin_skills",
        "wtyczki_aplikacji": "application_plugins", "agenci": "agents", "agenci_wbudowani": "builtin_agents",
    },
    "instrukcja.json": {"zrodlo": "source", "warstwa": "layer"},
    "ustawienia.json": {},
    "polityka.json": {},
}
# Pliki, w których pierwsza kropka ścieżki oddziela klucz od nazwy (zmienna, flaga, zdarzenie hooka z kropką w nazwie).
NAMED_KEY_FILES = ("zmienne.json", "flagi.json", "hooki.json")
PROFILE_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*\Z")


def _split(mapping: dict[str, Any]) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    names: dict[str, str] = {}
    children: dict[str, dict[str, str]] = {}
    for internal, target in mapping.items():
        if isinstance(target, tuple):
            names[internal], children[internal] = target
        else:
            names[internal] = target
    return names, children


def _rename(data: dict[str, Any], names: dict[str, str]) -> dict[str, Any]:
    """Zmiana nazw kluczy z zachowaniem kolejności; klucz bez odpowiednika zostaje. Kolizja (oba zapisy w jednym obiekcie) zostawia oba klucze."""
    result: dict[str, Any] = {}
    for key, value in data.items():
        target = names.get(key, key)
        if target in result or (target != key and target in data):
            target = key
        result[target] = value
    return result


def _convert(name: str, data: Any, to_actual: bool) -> Any:
    if not isinstance(data, dict):
        return data
    names, children = _split(KEYS.get(name, {}))
    if not to_actual:
        children = {k: {v: c for c, v in sub.items()} for k, sub in children.items()}
        names = {v: k for k, v in names.items()}
    else:
        children = {names[k]: sub for k, sub in children.items()}
    renamed = _rename(data, names)
    for key, sub in children.items():
        if isinstance(renamed.get(key), dict):
            renamed[key] = _rename(renamed[key], sub)
    return renamed


def to_internal(internal_name: str, data: Any) -> Any:
    """Obraz wewnętrzny pliku konta (`data` w zapisie obecnego układu)."""
    return _convert(internal_name, data, False)


def to_actual(internal_name: str, data: Any) -> Any:
    """Plik obecnego układu z obrazu wewnętrznego."""
    return _convert(internal_name, data, True)


def is_account_directory(directory: Path) -> bool:
    """Katalog konta albo podprofilu w obecnym układzie: zwykły plik `account.json`."""
    file = directory / ACCOUNT_FILE
    return file.is_file() and not file.is_symlink()


def actual_name(relative: str) -> str:
    """Ścieżka pliku względem katalogu konta w obecnym układzie (nazwa wewnętrzna JSON → nazwa obecna; inne ścieżki bez zmiany)."""
    return ACTUAL_FILE.get(relative, relative)


def internal_name(relative: str) -> str:
    return INTERNAL_FILE.get(relative, relative)


def serialize(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def file_text_to_actual(relative: str, text: str | None) -> tuple[str, str | None]:
    """(ścieżka, treść) pliku kandydata w obecnym układzie: plik JSON o nazwie wewnętrznej dostaje nazwę i klucze obecne; inne pliki bez zmian."""
    if relative not in ACTUAL_FILE:
        return relative, text
    if text is None:
        return ACTUAL_FILE[relative], None
    return ACTUAL_FILE[relative], serialize(to_actual(relative, json.loads(text)))


def path_to_internal(actual_file: str, path: str | None) -> tuple[str, str | None]:
    """Plik i ścieżka pozycji katalogu opcji w zapisie wewnętrznym panelu (pliki spoza obecnego układu i `-` bez zmian)."""
    internal = INTERNAL_FILE.get(actual_file)
    if internal is None or not isinstance(path, str):
        return actual_file, path
    names, children = _split(KEYS.get(internal, {}))
    reverse = {v: k for k, v in names.items()}
    if internal in NAMED_KEY_FILES:
        head, dot, rest = path.partition(".")
        return internal, reverse.get(head, head) + dot + rest
    parts = path.split(".")
    first = reverse.get(parts[0], parts[0])
    if len(parts) > 1 and first in children:
        sub = {v: k for k, v in children[first].items()}
        parts[1] = sub.get(parts[1], parts[1])
    return internal, ".".join([first, *parts[1:]])


# Klucze dawnych plików bez odpowiednika w plikach renderu (rename-map: „removed” albo brak wiersza) i klucze o innej nazwie niż w KEYS.
REMOVED_PATHS = {("profile.json", "konta_modelu"), ("profile.json", "start"), ("instrukcja.json", "sposob"), ("instrukcja.json", "dopisek_wlasciciela"),
                 ("instrukcja.json", "dla_podagentow"), ("instrukcja.json", "przez"), ("instrukcja.json", "zastap")}
SPECIAL_PATHS = {("instrukcja.json", "podstawa"): "source", ("instrukcja.json", "bloki"): "layer", ("profile.json", "(identyfikator miejsca)"): "profile"}


def path_to_actual(internal: str, path: str | None) -> tuple[str, str | None]:
    """Plik i ścieżka obecnego układu dla pozycji opisanej nazwami wewnętrznymi (generator katalogu opcji); klucz bez odpowiednika daje
    (`-`, None). Pliki spoza układu miejsca i `-` bez zmian."""
    if internal == "-":
        return "-", None
    actual = ACTUAL_FILE.get(internal)
    if actual is None or not isinstance(path, str):
        return internal, path
    head = path.split(".")[0]
    if (internal, head) in REMOVED_PATHS:
        return "-", None
    if (internal, head) in SPECIAL_PATHS:
        return actual, SPECIAL_PATHS[(internal, head)]
    names, children = _split(KEYS.get(internal, {}))
    if internal in NAMED_KEY_FILES:
        first, dot, rest = path.partition(".")
        return actual, names.get(first, first) + dot + rest
    parts = path.split(".")
    if len(parts) > 1 and parts[0] in children:
        parts[1] = children[parts[0]].get(parts[1], parts[1])
    parts[0] = names.get(parts[0], parts[0])
    return actual, ".".join(parts)


def catalog_item_to_internal(item: dict[str, Any]) -> dict[str, Any]:
    """Pozycja katalogu opcji z polami `plik`, `sciezka`, `plik_polityki` w zapisie wewnętrznym panelu."""
    file = item.get("plik")
    if isinstance(file, str) and file in INTERNAL_FILE:
        item = dict(item)
        item["plik"], item["sciezka"] = path_to_internal(file, item.get("sciezka"))
    if item.get("plik_polityki") == "managed-settings.json":
        item = dict(item)
        item["plik_polityki"] = "polityka.json"
    return item
