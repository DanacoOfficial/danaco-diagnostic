# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor treści pięciu bloków warstwy konta (`danaco-system-prompt-config/<layer>/<block directory>/`), rodzaj zmiany `blok-warstwy`.

Model (generator `system_prompt_builder.py` w `danaco-code-cli-config`): konto z kluczem `layer` w `system-prompt.json` ma instrukcję składaną z pięciu
bloków. Warstwa to `layer` z podstawionym `<account>` (nazwa katalogu konta; tak jak w `validate_config.py`), czyli `danaco-official` albo
`danaco-official/subagent`. Nazwy katalogów bloków podaje rejestr `danaco-code-cli-variables.json` (zmienne `DANACO_CODE_CLI_SYSTEM_PROMPT_DIR_1..5`: pole
`value`, przy `null` pole `default`, przy braku wpisu wartość domyślna generatora); znacznik `<server>` w nazwie (blok 3) zastępuje nazwa serwera. Zmienna
`BLOCK_<n>_LOAD` mówi, czy generator ładuje blok; ten edytor pokazuje ją tylko do odczytu (zmienia ją edytor „Zmienne Danaco”). W katalogu bloku plik aktywny
ma przed rozszerzeniem końcówkę `-0`, pomijany `-1`; generator pomija pozostałe pliki i ukryte, a dwa pliki `-0` w jednym katalogu to jego błąd.

Zakres tego edytora: (1) nadpisanie treści istniejącego aktywnego pliku (`-0`) jednego bloku (dla bloku 3 — jednego serwera); (2) wybór aktywnego wariantu
katalogu bloku (pole `aktywny`): wskazany plik `-1` dostaje końcówkę `-0`, dotychczasowy aktywny `-1`, treści zostają. Przełączenie to zapis pod nową nazwą
i usunięcie starej, dlatego tylko ten rodzaj ma wyjątek od zakazu usuwania plików w potoku (`config_resources`). Edytor nie tworzy plików z niczego i nie usuwa
plików poza przełączeniem. Zapis idzie wspólnym potokiem (`config_resources`): podgląd, kontrola walidatorem, zatwierdzenie, ponowne złożenie
wszystkich miejsc, których `layer` wskazuje tę warstwę, i cofnięcie zmiany. Identyfikator zakresu to warstwa (`danaco-official`, `danaco-official/subagent`).

Odpowiedź odczytu (`odczytaj_bloki_warstwy`): pola miejsca (`id`, `account`, `layer`, `layer_template`, `layer_directory`, `layer_exists`, `servers`, `places`)
i lista `blocks`, w której każdy wpis to jeden katalog bloku: `numer`, `serwer` (tylko blok z `<server>` w nazwie katalogu, inaczej `None`), `katalog`,
`zaladowany` (`BLOCK_<n>_LOAD`), `aktywny_plik` (ścieżka pliku `-0` albo `None`), `tresc` aktywnego pliku, `warianty` (pliki katalogu: `name`, `path`, `state`
`-0`/`-1`/`None`, `symlink`) i `baza` (znacznik wersji aktywnego pliku), a ponadto `path`, `exists`, `editable`, `error`, `per_server` i nazwy zmiennych rejestru.
Blok 3 ma po jednym wpisie na serwer miejsca, więc konto na obu serwerach ma sześć wpisów dla pięciu numerów.
"""

from typing import Any

from . import config_git, config_scope as z
from .config_scope import KATALOG_PROMPT, SERWERY, Zmiana
from .settings import Ustawienia
from .authentication import BladAkcji

KIND = "blok-warstwy"
BLOCK_COUNT = 5
PREFIX = "DANACO_CODE_CLI_SYSTEM_PROMPT_"
ROOT_VARIABLE = PREFIX + "ROOT"
ACTIVE_SUFFIX = "-0"
INACTIVE_SUFFIX = "-1"
# Wartości domyślne generatora (`system_prompt_builder.DEFAULTS`), użyte przy braku wpisu zmiennej w rejestrze.
DEFAULTS: dict[str, Any] = {
    ROOT_VARIABLE: KATALOG_PROMPT,
    **{f"{PREFIX}DIR_{n}": name for n, name in enumerate(("01-directive", "02-policy", "03-regulations-<server>", "04-agent-report", "05-reserved"), 1)},
    **{f"{PREFIX}BLOCK_{n}_LOAD": True for n in range(1, BLOCK_COUNT + 1)},
}
TRUE_VALUES = (True, 1, "1", "true")
FALSE_VALUES = (False, 0, "0", "false")


def _parse_place(identifier: Any) -> tuple[str, str]:
    if not isinstance(identifier, str) or identifier.count("/") != 1:
        raise BladAkcji("zle-zadanie", "Miejsce trzeba wskazać w postaci projekt/miejsce.")
    project, place = identifier.split("/")
    return z.sprawdz_nazwe(project, "Nazwa projektu"), z.sprawdz_nazwe(place, "Nazwa miejsca")


def _registry_value(registry: dict[str, Any], name: str) -> Any:
    """Jak `system_prompt_builder.registry_value`: pole `value`, przy `null` pole `default`, przy braku wpisu (albo pustej wartości) wartość domyślna generatora."""
    variables = registry.get("variables")
    entry = variables.get(name) if isinstance(variables, dict) else None
    if isinstance(entry, dict):
        value = entry.get("value")
        if value is None:
            value = entry.get("default")
        if value is not None and value != "":
            return value
    return DEFAULTS[name]


def _is_loaded(registry: dict[str, Any], number: int) -> bool | None:
    """Stan `BLOCK_<n>_LOAD`: prawda albo fałsz; `None`, gdy wartość nie jest przełącznikiem (generator zgłosi wtedy błąd)."""
    value = _registry_value(registry, f"{PREFIX}BLOCK_{number}_LOAD")
    if type(value) in (bool, int, str) and value in TRUE_VALUES:
        return True
    if type(value) in (bool, int, str) and value in FALSE_VALUES:
        return False
    return None


def _directory_template(registry: dict[str, Any], number: int) -> str:
    value = _registry_value(registry, f"{PREFIX}DIR_{number}")
    return value if isinstance(value, str) else ""


def file_state(name: str) -> str | None:
    """`-0` dla pliku aktywnego, `-1` dla pomijanego, `None` dla pozostałych (jak `system_prompt_builder.block_state`)."""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    if stem.endswith(ACTIVE_SUFFIX):
        return ACTIVE_SUFFIX
    if stem.endswith(INACTIVE_SUFFIX):
        return INACTIVE_SUFFIX
    return None


def _layer_template(files: dict[str, dict[str, Any]]) -> str | None:
    template = files["instrukcja.json"].get("warstwa")
    return template if isinstance(template, str) and template else None


def _account_of(project: str, place: str) -> str | None:
    directory = config_git.katalog_konta(project, place)
    return directory.partition("/")[0] if directory else None


def layer_places(u: Ustawienia, layer: str) -> list[str]:
    """Wszystkie miejsca (konto i jego podprofile), których `layer` po podstawieniu `<account>` wskazuje tę warstwę."""
    result = []
    for identifier, files in z.miejsca_nowego_ukladu(u).items():
        account, template = _account_of(*identifier.split("/", 1)), _layer_template(files)
        if account and template and template.replace("<account>", account) == layer:
            result.append(identifier)
    return sorted(result)


def _servers(files: dict[str, dict[str, Any]]) -> list[str]:
    servers = files["profile.json"].get("serwery")
    known = [s for s in servers if isinstance(s, str) and s in SERWERY] if isinstance(servers, list) else []
    return known or list(SERWERY)


def list_layers(u: Ustawienia) -> dict[str, Any]:
    """Miejsca z kluczem `layer` (jedyne, dla których działa ten edytor), z warstwą i serwerami miejsca."""
    result = []
    for identifier, files in z.miejsca_nowego_ukladu(u).items():
        account, template = _account_of(*identifier.split("/", 1)), _layer_template(files)
        if account and template:
            result.append({"id": identifier, "account": account, "layer": template.replace("<account>", account), "servers": _servers(files)})
    return {"places": result}


def _is_allowed(path: str) -> bool:
    try:
        z.sprawdz_sciezke(KIND, path)
    except BladAkcji:
        return False
    return True


def _block_directory(u: Ustawienia, layer: str, number: int, template: str, server: str, loaded: bool | None, registry_names: dict[str, str]) -> dict[str, Any]:
    """Stan jednego katalogu bloku dla serwera: aktywny plik (`-0`), jego treść, lista plików z oznaczeniem, znacznik wersji i ewentualny błąd generatora."""
    name = template.replace("<server>", server)
    per_server = "<server>" in template
    entry: dict[str, Any] = {
        "numer": number, "serwer": server if per_server else None, "katalog": name, "zaladowany": loaded, "aktywny_plik": None, "tresc": None, "warianty": [], "baza": None,
        "path": f"{KATALOG_PROMPT}/{layer}/{name}", "exists": False, "editable": False, "error": None, "per_server": per_server, **registry_names,
    }
    if not z.WZOR_NAZWY.match(name):
        entry["error"] = f"Nazwa katalogu bloku {name!r} (zmienna rejestru) nie jest pojedynczą nazwą z małych liter, cyfr i myślników."
        return entry
    directory = u.danaco_config.korzen / entry["path"]
    if not directory.is_dir():
        entry["error"] = f"Brak katalogu bloku {entry['path']}."
        return entry
    entry["exists"] = True
    active = []
    for file in sorted(directory.iterdir(), key=lambda p: p.name):
        if file.name.startswith(".") or not file.is_file():
            continue
        variant = {"name": file.name, "path": f"{entry['path']}/{file.name}", "state": file_state(file.name), "symlink": file.is_symlink()}
        entry["warianty"].append(variant)
        if variant["state"] == ACTIVE_SUFFIX:
            active.append(variant)
    if len(active) > 1:
        entry["error"] = f"Katalog bloku ma więcej niż jeden plik z końcówką -0: {', '.join(a['name'] for a in active)} (generator zgłasza to jako błąd)."
    elif active:
        entry["aktywny_plik"] = active[0]["path"]
        entry["tresc"] = z.czytaj_tekst(u, active[0]["path"]) or ""
        entry["baza"] = z.wersja_plikow(u, [active[0]["path"]])
        entry["editable"] = not active[0]["symlink"] and _is_allowed(active[0]["path"])
    return entry


def _registry(u: Ustawienia) -> dict[str, Any]:
    registry = z.czytaj_obiekt_json(u, z.PLIK_ZMIENNYCH_DANACO)
    root = _registry_value(registry, ROOT_VARIABLE)
    if root != KATALOG_PROMPT:
        raise BladAkcji("cel-niedozwolony", f"Zmienna {ROOT_VARIABLE} wskazuje katalog inny niż {KATALOG_PROMPT}; panel edytuje bloki tylko w tym katalogu.")
    return registry


def _blocks(u: Ustawienia, layer: str, servers: list[str], registry: dict[str, Any]) -> list[dict[str, Any]]:
    blocks = []
    for number in range(1, BLOCK_COUNT + 1):
        template = _directory_template(registry, number)
        names = {"directory_variable": f"{PREFIX}DIR_{number}", "directory_template": template, "load_variable": f"{PREFIX}BLOCK_{number}_LOAD"}
        for server in (servers if "<server>" in template else servers[:1]):
            blocks.append(_block_directory(u, layer, number, template, server, _is_loaded(registry, number), names))
    return blocks


def odczytaj_bloki_warstwy(u: Ustawienia, identyfikator_miejsca: Any) -> dict[str, Any]:
    """Bloki warstwy konta miejsca (pięć numerów; blok 3 po jednym wpisie na serwer miejsca) ze stanem `BLOCK_<n>_LOAD` (tylko do odczytu), aktywnym plikiem,
    jego treścią, wariantami (`-0`, `-1`, inne) i znacznikiem wersji. Odmowa, gdy miejsce nie ma klucza `layer`."""
    project, place = _parse_place(identyfikator_miejsca)
    files = z.miejsca_nowego_ukladu(u).get(f"{project}/{place}")
    if files is None:
        raise BladAkcji("cel-zmienil-sie", f"Miejsca {project}/{place} nie ma w układzie konfiguracji. Odśwież stronę.")
    account, template = _account_of(project, place), _layer_template(files)
    if not account:
        raise BladAkcji("cel-niedozwolony", "To nie jest konto warstwy: miejsce nie leży w układzie kont.")
    if not template:
        raise BladAkcji("cel-niedozwolony", "To nie jest konto warstwy: instrukcja tego konta nie ma klucza layer (system-prompt.json).")
    layer = template.replace("<account>", account)
    servers = _servers(files)
    return {
        "id": f"{project}/{place}", "account": account, "layer_template": template, "layer": layer, "layer_directory": f"{KATALOG_PROMPT}/{layer}",
        "layer_exists": (u.danaco_config.korzen / KATALOG_PROMPT / layer).is_dir(), "servers": servers, "places": layer_places(u, layer),
        "blocks": _blocks(u, layer, servers, _registry(u)),
    }


def _characters(text: str | None) -> str:
    return f"{len((text or '').strip())} znaków"


def _block_number(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= BLOCK_COUNT:
        raise BladAkcji("zle-zadanie", f"Numer bloku to liczba od 1 do {BLOCK_COUNT}.")
    return value


def _select_directory(blocks: list[dict[str, Any]], number: int, server: Any) -> dict[str, Any]:
    entries = [b for b in blocks if b["numer"] == number]
    if not entries[0]["per_server"]:
        return entries[0]
    servers = [b["serwer"] for b in entries]
    if not isinstance(server, str) or server not in servers:
        raise BladAkcji("zle-zadanie", f"Blok {number} ma osobny katalog dla każdego serwera: wskaż serwer miejsca ({', '.join(servers)}).")
    return next(b for b in entries if b["serwer"] == server)


def _active_after(entry: dict[str, Any], new_files: dict[str, str | None]) -> tuple[str | None, str]:
    """Aktywny plik katalogu bloku i jego treść po nałożeniu zmiany `new_files` (ścieżka → nowa treść albo `None` dla usuwanego pliku): usunięcie aktywnego
    pliku go odbiera, a nowy albo przepisany plik z końcówką `-0` w tym samym katalogu staje się aktywnym."""
    prefix = entry["path"] + "/"
    active = entry["aktywny_plik"]
    if active is not None and new_files.get(active, "") is None:
        active = None
    for path, text in new_files.items():
        if text is not None and path.startswith(prefix) and "/" not in path[len(prefix):] and file_state(path[len(prefix):]) == ACTIVE_SUFFIX:
            active = path
    if active is None:
        return None, ""
    return active, (new_files[active] if new_files.get(active) is not None else entry["tresc"]) or ""


def _servers_without_content(u: Ustawienia, layer: str, registry: dict[str, Any], places: list[str], new_files: dict[str, str | None]) -> list[str]:
    """Serwery miejsc warstwy, na których po zmianie (`new_files`: nowe treści i usunięcia) żaden załadowany blok nie miałby treści (generator zgłasza wtedy
    błąd złożenia)."""
    empty = []
    for server in z.serwery_miejsc(u, places):
        has_content = False
        for number in range(1, BLOCK_COUNT + 1):
            if _is_loaded(registry, number) is False:
                continue
            entry = _block_directory(u, layer, number, _directory_template(registry, number), server, True, {})
            active, text = _active_after(entry, new_files)
            if active and text.strip():
                has_content = True
                break
        if not has_content:
            empty.append(server)
    return empty


def _with_suffix(name: str, old: str, new: str) -> str:
    """Nazwa pliku z końcówką przed rozszerzeniem zamienioną z `old` na `new` (`a.EN-0.hpp` → `a.EN-1.hpp`), tak jak odczytuje ją `file_state`."""
    stem, dot, extension = name.rpartition(".") if "." in name else (name, "", "")
    return stem[:-len(old)] + new + dot + extension


def _switch_active_variant(u: Ustawienia, data: dict[str, Any], entry: dict[str, Any], number: int, target: Any) -> Zmiana:
    """Zmiana aktywnego wariantu katalogu bloku: wariant `target` (nazwa pliku z końcówką `-1`) staje się aktywnym (`-0`), dotychczasowy aktywny — pomijanym (`-1`).
    Treści plików się nie zmieniają; zmienia się tylko nazwa, czyli zapis nowej nazwy z bieżącą treścią i usunięcie starej (`None`). Gdy nowa nazwa jednego pliku
    jest starą nazwą drugiego (np. `policy-0.md` i `policy-1.md`), pliki zamieniają się treścią i nic nie jest usuwane ani tworzone."""
    if not isinstance(target, str) or not target or "/" in target:
        raise BladAkcji("zle-zadanie", "Aktywny wariant to nazwa pliku z katalogu bloku (z listy wariantów odczytu).")
    variant = next((v for v in entry["warianty"] if v["name"] == target), None)
    if variant is None:
        raise BladAkcji("cel-niedozwolony", f"Plik {target} nie istnieje w katalogu {entry['path']}, więc nie może stać się aktywnym wariantem.")
    if variant["state"] == ACTIVE_SUFFIX:
        raise BladAkcji("zle-zadanie", f"Plik {target} jest już aktywnym wariantem bloku {number}.")
    if variant["state"] != INACTIVE_SUFFIX:
        raise BladAkcji("cel-niedozwolony", f"Plik {target} nie ma końcówki {INACTIVE_SUFFIX}, więc generator go pomija i panel go nie aktywuje.")
    current = next((v for v in entry["warianty"] if v["path"] == entry["aktywny_plik"]), None)
    for item in (variant, current):
        if item is not None and (item["symlink"] or not _is_allowed(item["path"])):
            raise BladAkcji("cel-niedozwolony", f"Plik {item['name']} jest dowiązaniem albo leży poza dozwolonymi plikami bloków warstwy, więc panel go nie zmieni.")
    directory = entry["path"]
    # Nazwy po zmianie: dotychczasowy aktywny dostaje `-1`, wskazany wariant `-0`.
    renames = {}
    if current is not None:
        renames[current["name"]] = _with_suffix(current["name"], ACTIVE_SUFFIX, INACTIVE_SUFFIX)
    renames[variant["name"]] = _with_suffix(variant["name"], INACTIVE_SUFFIX, ACTIVE_SUFFIX)
    root = u.danaco_config.korzen
    for new_name in renames.values():
        if new_name not in renames and ((root / directory / new_name).is_symlink() or (root / directory / new_name).exists()):
            raise BladAkcji("cel-niedozwolony", f"W katalogu {directory} istnieje już plik {new_name}, więc przełączenie by go nadpisało.")
    after = ({v["name"] for v in entry["warianty"]} - set(renames)) | set(renames.values())
    if sum(1 for name in after if file_state(name) == ACTIVE_SUFFIX) != 1:
        raise BladAkcji("cel-niedozwolony", f"Po przełączeniu katalog {directory} nie miałby dokładnie jednego pliku z końcówką {ACTIVE_SUFFIX}.")
    texts = {}
    for old_name in renames:
        text = z.czytaj_tekst(u, f"{directory}/{old_name}")
        if text is None:
            raise BladAkcji("cel-zmienil-sie", f"Plik {old_name} zniknął od chwili odczytu. Odśwież widok i powtórz zmianę.")
        texts[old_name] = text
    files: dict[str, str | None] = {}
    for old_name, new_name in renames.items():  # kolejność zapisu: nowa nazwa dotychczasowego aktywnego, jego stara nazwa, nowa nazwa wariantu, jego stara nazwa
        files[f"{directory}/{new_name}"] = texts[old_name]
        if old_name not in renames.values():
            files[f"{directory}/{old_name}"] = None
    for path in files:
        z.sprawdz_sciezke(KIND, path)
    places = z.ogranicz_miejsca(data["places"])
    empty = _servers_without_content(u, data["layer"], _registry(u), places, files)
    if empty:
        raise BladAkcji("cel-niedozwolony", f"Po tej zmianie warstwa {data['layer']} nie miałaby treści na serwerze {', '.join(empty)}: generator zgłasza błąd, "
                                            "gdy żaden załadowany blok nie ma treści. Zostaw treść w tym albo innym bloku.")
    activated = renames[variant["name"]]
    differences = [{"etykieta": f"Aktywny wariant bloku {number} ({entry['katalog']})", "bylo": current["name"] if current else "brak aktywnego pliku (blok pomijany)", "jest": activated}]
    risk = {"poziom": "wysokie", "powod": f"zmiana aktywnego wariantu bloku {number} instrukcji systemowej konta {data['account']} (warstwa {data['layer']}) zmieni instrukcję "
                                          f"{len(places)} miejsc od następnego uruchomienia sesji."}
    notes = [f"Warstwę {data['layer']} czyta {len(places)} miejsc: {', '.join(places) or 'żadne'}.",
             "Przełączenie zmienia tylko nazwy plików (końcówki -0 i -1); treść żadnego pliku się nie zmienia. " + "; ".join(f"{old} → {new}" for old, new in renames.items()) + "."]
    if entry["zaladowany"] is False:
        notes.append(f"Blok {number} jest wyłączony ({entry['load_variable']}=false), więc zmiana nie wpłynie na instrukcję, dopóki go nie włączysz w edytorze „Zmienne Danaco”.")
    if entry["per_server"]:
        notes.append(f"Zmieniany katalog należy do serwera {entry['serwer']}; instrukcja na drugim serwerze się nie zmienia.")
    return Zmiana(KIND, data["layer"], files, places, differences, risk, uwagi=notes)


def zbuduj_blok_warstwy(k: Any, u: Ustawienia, zadanie: dict[str, Any]) -> Zmiana:
    """Zmiana bloku `numer` (dla bloku 3 także `serwer`) warstwy konta `miejsce`; `baza` — znacznik wersji z odczytu. Albo treść aktywnego pliku (`tresc` to nowa
    pełna treść; pliki: tylko ten jeden, który istnieje jako `-0`), albo wybór aktywnego wariantu (`aktywny` to nazwa pliku `-1` z listy `warianty`; zmienia nazwy
    plików, patrz `_switch_active_variant`), rozłącznie. Miejsca do złożenia: wszystkie, których `layer` wskazuje tę warstwę."""
    number = _block_number(zadanie.get("numer"))
    data = odczytaj_bloki_warstwy(u, zadanie.get("miejsce"))
    entry = _select_directory(data["blocks"], number, zadanie.get("serwer"))
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != entry["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Ten blok zmienił się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    if entry["error"]:
        raise BladAkcji("cel-niedozwolony", f"Blok {number} nie nadaje się do edycji: {entry['error']}")
    if zadanie.get("aktywny") is not None:
        if zadanie.get("tresc") is not None:
            raise BladAkcji("zle-zadanie", "Jedna zmiana to albo treść aktywnego pliku, albo wybór aktywnego wariantu, nie obie naraz.")
        return _switch_active_variant(u, data, entry, number, zadanie["aktywny"])
    if entry["aktywny_plik"] is None:
        raise BladAkcji("cel-niedozwolony", f"Katalog {entry['path']} nie ma aktywnego pliku (-0). Panel nie tworzy plików bloku; wskaż wariant do aktywacji (pole aktywny).")
    if not entry["editable"]:
        raise BladAkcji("cel-niedozwolony", f"Plik {entry['aktywny_plik']} jest dowiązaniem albo leży poza dozwolonymi plikami bloków warstwy, więc panel go nie zmieni.")
    text = z.sprawdz_tresc(zadanie.get("tresc"), "Treść bloku")
    files: dict[str, str | None] = {}
    differences: list[dict[str, Any]] = []
    if text.strip() != (entry["tresc"] or "").strip():
        files[entry["aktywny_plik"]] = text
        differences.append({"etykieta": f"Treść bloku {number} ({entry['katalog']}/{entry['aktywny_plik'].rsplit('/', 1)[-1]})",
                            "bylo": _characters(entry["tresc"]), "jest": _characters(text)})
    for path in files:
        z.sprawdz_sciezke(KIND, path)
    places = z.ogranicz_miejsca(data["places"])
    if files:
        empty = _servers_without_content(u, data["layer"], _registry(u), places, files)
        if empty:
            raise BladAkcji("cel-niedozwolony", f"Po tej zmianie warstwa {data['layer']} nie miałaby treści na serwerze {', '.join(empty)}: generator zgłasza błąd, "
                                                "gdy żaden załadowany blok nie ma treści. Zostaw treść w tym albo innym bloku.")
    risk = {"poziom": "wysokie", "powod": f"zmiana treści instrukcji systemowej konta {data['account']} (warstwa {data['layer']}) zmieni instrukcję {len(places)} miejsc od następnego uruchomienia sesji."}
    notes = [f"Warstwę {data['layer']} czyta {len(places)} miejsc: {', '.join(places) or 'żadne'}."]
    if entry["zaladowany"] is False:
        notes.append(f"Blok {number} jest wyłączony ({entry['load_variable']}=false), więc zmiana nie wpłynie na instrukcję, dopóki go nie włączysz w edytorze „Zmienne Danaco”.")
    if entry["per_server"]:
        notes.append(f"Zmieniany katalog należy do serwera {entry['serwer']}; instrukcja na drugim serwerze się nie zmienia.")
    return Zmiana(KIND, data["layer"], files, places, differences, risk, uwagi=notes)
