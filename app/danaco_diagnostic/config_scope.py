# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Zakres zmiany konfiguracji spoza katalogu jednego miejsca: typ wspólny edytorów (instrukcje i bloki, narzędzia MCP, polityka serwera, nowe miejsce, podagenci w tle, reguły hooków),
dozwolone ścieżki zapisu i odczyt plików repozytorium.

Każdy edytor buduje `Zmiana` (nowe pełne pliki względem korzenia `danaco-config`, miejsca do złożenia, różnice dla okna potwierdzenia); wspólny potok
(`config_zasoby`) sprawdza ją kopią próbną, zatwierdza w git i składa dotknięte miejsca. Dozwolone ścieżki to jawne wzorce na rodzaj zmiany, a nie
katalogi: panel nie zapisze pliku poza tą listą.
"""

import contextlib
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import config_account_files, config_git, config_registry as config_rejestr
from .config_git import czlon_katalogu, PLIKI_NOWEGO_UKLADU, wersja_sciezki
from .settings import Ustawienia
from .authentication import BladAkcji

RODZAJE = ("instrukcja", "blok", "blok-warstwy", "mcp", "polityka-serwera", "nowe-miejsce", "podagenci", "hook-rules", "limits", "timeout-accounts", "dostepy", "zmienne-danaco")
KATALOG_PROMPT = "danaco-system-prompt-config"
KATALOG_CODE_CLI = "danaco-code-cli-config"
# Konfiguracja podagentów w tle (typy, modele, limity), którą serwer MCP danaco-agents czyta przy każdym uruchomieniu podagenta.
PLIK_PODAGENTOW = "danaco-server-config/hooks/work-mode/agenci.json"
# Limity pracy agentów (koszt, tury, doba) wg schematu limitów z danaco-config; czyta je silnik przy starcie sesji.
PLIK_LIMITOW = "danaco-server-config/hooks/work-mode/limits.json"
# Reguły hooków edytowane w panelu: plik reguł i plik potrzeb (zdarzenia, które muszą mieć zarejestrowany hook), oba zapisywane jedną zmianą.
PLIK_REGUL_HOOKOW = "danaco-server-config/hooks/work-mode/hook-rules.json"
PLIK_POTRZEB_HOOKOW = "danaco-server-config/hooks/work-mode/hook-rules.needs.json"
# Konta modelu (widok „Konta modelu”): wiek stanu limitów (config.json) i etykiety kont (labels.json); reguł nie ma, rotacja jest w bramie API.
PLIKI_KONT_MODELU = tuple(f"danaco-server-config/api-gateway/timeout-accounts/{p}" for p in ("config.json", "labels.json"))
# Rejestr zmiennych Danaco Code CLI i zasady wydań (zamrożenie wersji): edytor „Zmienne Danaco” (`config_zmienne_danaco`).
PLIK_ZMIENNYCH_DANACO = f"{KATALOG_CODE_CLI}/code-cli/danaco-code-cli-variables.json"
PLIK_ZASAD_WYDAN = f"{KATALOG_CODE_CLI}/code-cli/release-rules.json"
SERWERY = ("danaco-server", "danaco-nexus")
MAKS_TRESCI_B = 256 * 1024
MAKS_MIEJSC_W_ZAKRESIE = 12
NAZWA = r"[a-z0-9]+(?:-[a-z0-9]+)*"
WZOR_NAZWY = re.compile(rf"^{NAZWA}\Z")
# Katalog miejsca: układ projektów albo dawny układ kont (`danaco-users-config/<konto>-config`, decyzja Danaco Official 17.10.2026).
KATALOG_MIEJSCA = rf"(?:{KATALOG_CODE_CLI}/danaco-{NAZWA}-config/{NAZWA}|danaco-users-config/danaco-{NAZWA}-config(?:/{NAZWA})?)"
# Konto albo podprofil w obecnym układzie kont: `danaco-users-config/<konto>[/<podprofil>]` (pliki profilu: `config_account_files.ACTUAL_FILES`).
ACCOUNT_PATH = rf"{config_git.KATALOG_KONT}/{NAZWA}(?:/{NAZWA})?"
KATALOG_INSTRUKCJI = rf"{KATALOG_PROMPT}/{NAZWA}/{NAZWA}"
# Zasady serwera jako blok instrukcji miejsca z dawnego układu: `instrukcja.json` → `bloki` wskazuje `…/session-rules/<serwer>.md` (podstawia składanie) albo plik jednego serwera.
KATALOG_ZASAD_SERWERA = "danaco-server-config/rules/session-rules"
LAYER_BLOCK_FILE = rf"(?!subagent/){NAZWA}(?:/subagent)?/(?!subagent/){NAZWA}/[A-Za-z0-9][A-Za-z0-9._-]*-[01]\.[A-Za-z0-9]{{1,8}}"

# Źródła bloków dowiązanych: jawna lista plików poza `danaco-system-prompt-config` (zasady serwera nexus). Bloków generowanych i instrukcji właściciela w `managed/` nie ma.
ZRODLA_BLOKOW = (
    "danaco-server-config/rules/session-rules/danaco-nexus-source.md",
)
DOZWOLONE = {
    "instrukcja": (
        re.compile(rf"^{KATALOG_INSTRUKCJI}/[a-z0-9-]+\.md\Z"),
        re.compile(rf"^{KATALOG_MIEJSCA}/instrukcja\.json\Z"),
        re.compile(rf"^{ACCOUNT_PATH}/{re.escape(config_account_files.ACTUAL_FILE['instrukcja.json'])}\Z"),
    ),
    "blok": (
        re.compile(rf"^{KATALOG_PROMPT}/common/{NAZWA}\.md\Z"),
        *(re.compile("^" + re.escape(z) + r"\Z") for z in ZRODLA_BLOKOW),
    ),
    "blok-warstwy": (re.compile(rf"^{KATALOG_PROMPT}/{LAYER_BLOCK_FILE}\Z"),),
    "mcp": (
        re.compile(rf"^{KATALOG_MIEJSCA}/narzedzia\.json\Z"),
        re.compile(rf"^{ACCOUNT_PATH}/{re.escape(config_account_files.ACTUAL_FILE['narzedzia.json'])}\Z"),
    ),
    "polityka-serwera": (re.compile(rf"^{KATALOG_CODE_CLI}/managed/(?:{'|'.join(SERWERY)})/managed-settings\.json\Z"),),
    "nowe-miejsce": (
        re.compile(rf"^{KATALOG_MIEJSCA}/(?:{'|'.join(re.escape(n) for n in PLIKI_NOWEGO_UKLADU)}|README\.md|agenci/{NAZWA}\.md)\Z"),
        re.compile(rf"^{KATALOG_PROMPT}/{NAZWA}/(?:{NAZWA}/)?(?:system-prompt|README)\.md\Z"),
        re.compile(rf"^{KATALOG_CODE_CLI}/danaco-{NAZWA}-config/README\.md\Z"),
        # Nowy profil w obecnym układzie kont: dziewięć plików profilu, README i agenci szablonu w `<konto>/<profil>/`, README katalogu konta.
        re.compile(rf"^{config_git.KATALOG_KONT}/{NAZWA}/{NAZWA}/(?:{'|'.join(re.escape(n) for n in config_account_files.ACTUAL_FILES)}|README\.md|agents/{NAZWA}\.md)\Z"),
        re.compile(rf"^{config_git.KATALOG_KONT}/{NAZWA}/README\.md\Z"),
        re.compile(rf"^{config_git.KATALOG_KONT}/{NAZWA}/(?:{'|'.join(re.escape(n) for n in config_account_files.ACTUAL_FILES)}|README\.md|agents/{NAZWA}\.md)\Z"),
    ),
    "podagenci": (re.compile("^" + re.escape(PLIK_PODAGENTOW) + r"\Z"),),
    "limits": (re.compile("^" + re.escape(PLIK_LIMITOW) + r"\Z"),),
    "hook-rules": tuple(re.compile("^" + re.escape(p) + r"\Z") for p in (PLIK_REGUL_HOOKOW, PLIK_POTRZEB_HOOKOW)),
    "timeout-accounts": tuple(re.compile("^" + re.escape(p) + r"\Z") for p in PLIKI_KONT_MODELU),
    "zmienne-danaco": tuple(re.compile("^" + re.escape(p) + r"\Z") for p in (PLIK_ZMIENNYCH_DANACO, PLIK_ZASAD_WYDAN)),
    # Ekran Dostępy (`dostepy_skutki`): model, ustawienia i ssh_config panelu, konta, rejestr i pliki kluczy, sudoers i dostęp SSH serwerów, manifest
    # wdrożenia, straże kont, programy i jednostki automatów oraz profil miejsca asystenta. Katalogu secrets/ żaden wzorzec nie obejmuje.
    "dostepy": tuple(re.compile(w) for w in (
        r"^danaco-server-config/diagnostic/access\.json\Z",
        r"^danaco-server-config/diagnostic/[a-z0-9-]+/(?:settings\.json|ssh_config(?:-[a-z0-9-]+)?)\Z",
        r"^danaco-server-config/accounts/accounts\.tsv\Z",
        # Rejestry kont i kluczy w układzie kont (danaco-users-config, 17.10.2026).
        r"^danaco-users-config/accounts\.tsv\Z",
        r"^danaco-users-config/ssh/(?:pc-access|networks|hosts|keys|authorized-keys)\.tsv\Z",
        r"^danaco-users-config/ssh/keys/[a-z0-9-]+\.pub\Z",
        r"^danaco-server-config/accounts/remote-commands\.tsv\Z",
        r"^danaco-server-config/accounts/ssh/pc-access\.tsv\Z",
        r"^danaco-server-config/accounts/ssh/(?:networks|hosts)\.tsv\Z",
        r"^danaco-server-config/accounts/ssh/(?:keys|authorized-keys)\.tsv\Z",
        r"^danaco-server-config/accounts/ssh/keys/[a-z0-9-]+\.pub\Z",
        r"^danaco-server-config/accounts/[a-z0-9-]+/sudoers\.d/[a-z0-9-]+\Z",
        r"^danaco-server-config/accounts/[a-z0-9-]+/ssh/sshd_config\.d/[0-9a-z-]+\.conf\Z",
        r"^danaco-server-config/deploy/manifest\.tsv\Z",
        r"^danaco-server-config/guards/accounts\.conf\Z",
        r"^danaco-server-config/bin/[a-z0-9-]+\Z",
        r"^danaco-server-config/systemd/[a-z0-9-]+/[a-z0-9-]+/[a-z0-9.-]+\.service\Z",
        rf"^{KATALOG_MIEJSCA}/profile\.json\Z",
    )),
}


@dataclass
class Zmiana:
    """Wynik budowy zmiany przez edytor: pliki względem korzenia `danaco-config` (wartość `None` = usunięcie, tylko przy cofnięciu), miejsca do złożenia,
    różnice dla okna (`etykieta`, `bylo`, `jest`), ocena ryzyka i temat zatwierdzenia."""

    rodzaj: str
    identyfikator: str
    pliki: dict[str, str | None]
    miejsca: list[str] = field(default_factory=list)
    roznice: list[dict[str, Any]] = field(default_factory=list)
    ryzyko: dict[str, str] = field(default_factory=lambda: {"poziom": "niskie", "powod": "zmiana nie dotyka uprawnień ani terytorium miejsca."})
    temat: str = ""
    kandydat: dict[str, str | None] = field(default_factory=dict)
    serwery: list[str] = field(default_factory=list)
    uwagi: list[str] = field(default_factory=list)
    polityka_serwera: str | None = None


def sprawdz_nazwe(wartosc: Any, co: str) -> str:
    if not isinstance(wartosc, str) or not WZOR_NAZWY.match(wartosc):
        raise BladAkcji("zle-zadanie", f"{co} to małe litery, cyfry i myślniki.")
    return wartosc


def sprawdz_sciezke(rodzaj: str, sciezka: str) -> None:
    """Odmowa, gdy plik nie należy do listy dozwolonych dla rodzaju zmiany (bez `..`, bez ścieżek bezwzględnych)."""
    czesci = sciezka.split("/")
    if sciezka.startswith("/") or ".." in czesci or "" in czesci or not any(w.match(sciezka) for w in DOZWOLONE.get(rodzaj, ())):
        raise BladAkcji("cel-niedozwolony", f"Panel nie zmienia pliku {sciezka} w tej zmianie.")


def sciezka_miejsca(projekt: str, miejsce: str, plik: str) -> str:
    """Ścieżka pliku miejsca (`plik` w nazwie wewnętrznej panelu, np. `instrukcja.json`) względem korzenia `danaco-config`: konto leży w obecnym
    układzie kont pod nazwą tłumaczoną przez `config_account_files`, miejsce projektu w dawnym układzie pod nazwą wewnętrzną."""
    konto = config_git.katalog_konta(projekt, miejsce)
    if konto:
        return f"{config_git.KATALOG_KONT}/{konto}/{config_account_files.actual_name(plik)}"
    return f"{KATALOG_CODE_CLI}/danaco-{czlon_katalogu(projekt)}-config/{miejsce}/{plik}"


def read_place_file(u: Ustawienia, project: str, place: str, name: str) -> dict[str, Any]:
    """Plik JSON miejsca w obrazie wewnętrznym panelu (brak pliku = `{}`); plik konta jest tłumaczony z obecnego układu."""
    data = czytaj_obiekt_json(u, sciezka_miejsca(project, place, name))
    return config_account_files.to_internal(name, data) if config_git.katalog_konta(project, place) else data


def serialize_place_file(project: str, place: str, name: str, data: dict[str, Any]) -> str:
    """Treść pliku miejsca do zapisu pod `sciezka_miejsca`: konto dostaje klucze obecnego układu."""
    return serializuj(config_account_files.to_actual(name, data) if config_git.katalog_konta(project, place) else data)


def czytaj_tekst(u: Ustawienia, sciezka: str) -> str | None:
    """Zawartość pliku tekstowego repozytorium (także dowiązanego do pliku w repozytorium) albo `None`, gdy go nie ma."""
    plik = u.danaco_config.korzen / sciezka
    try:
        if plik.stat().st_size > MAKS_TRESCI_B * 2:
            raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} jest za duży do edycji w panelu.")
        return plik.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as blad:
        raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} jest nieczytelny: {blad}") from blad


def czytaj_obiekt_json(u: Ustawienia, sciezka: str) -> dict[str, Any]:
    """Plik JSON będący obiektem (brak pliku = `{}`); nieczytelny albo inny niż obiekt to odmowa."""
    tekst = czytaj_tekst(u, sciezka)
    if tekst is None:
        return {}
    try:
        dane = json.loads(tekst)
    except ValueError as blad:
        raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} nie jest poprawnym JSON: {blad}") from blad
    if not isinstance(dane, dict):
        raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} nie jest obiektem JSON.")
    return dane


def serializuj(dane: Any) -> str:
    return json.dumps(dane, ensure_ascii=False, indent=2) + "\n"


def sprawdz_tresc(tresc: Any, co: str) -> str:
    """Treść z okna: tekst bez znaków sterujących (poza nową linią i tabulacją), w limicie rozmiaru; kończy się jedną nową linią."""
    if not isinstance(tresc, str):
        raise BladAkcji("zle-zadanie", f"{co} musi być tekstem.")
    if len(tresc.encode("utf-8")) > MAKS_TRESCI_B:
        raise BladAkcji("zle-zadanie", f"{co} jest za długie (limit {MAKS_TRESCI_B // 1024} KB).")
    if any(ord(z) < 32 and z not in "\n\t\r" for z in tresc) or "\0" in tresc:
        raise BladAkcji("zle-zadanie", f"{co} zawiera znaki sterujące, których nie da się zapisać.")
    return tresc.replace("\r\n", "\n").rstrip("\n") + "\n" if tresc.strip() else ""


def miejsca_nowego_ukladu(u: Ustawienia) -> dict[str, dict[str, dict[str, Any]]]:
    """Miejsca nowego układu: `{projekt/miejsce: pliki}` (dziewięć plików JSON, brak pliku = `{}`); miejsca z nieczytelnymi plikami są pomijane."""
    wynik: dict[str, dict[str, dict[str, Any]]] = {}
    for plik in sorted(u.danaco_config.repozytorium.glob("danaco-*-config/*/profile.json")):
        projekt = plik.parent.parent.name.removeprefix("danaco-").removesuffix("-config")
        if plik.is_symlink() or not WZOR_NAZWY.match(projekt) or not WZOR_NAZWY.match(plik.parent.name):
            continue
        pliki, bledy = config_rejestr.wczytaj_pliki_miejsca(plik.parent, "nowy")
        if not bledy:
            wynik[f"{projekt}/{plik.parent.name}"] = pliki
    # Układ kont (`danaco-users-config/<konto>[/<podprofil>]`): identyfikator z pola `profile`; konto ma pierwszeństwo przed dawnym katalogiem projektu.
    for identyfikator, katalog in config_git.odswiez_konta(u.danaco_config.korzen).items():
        sciezka = u.danaco_config.korzen / config_git.KATALOG_KONT / katalog
        if (sciezka / config_account_files.ACCOUNT_FILE).is_symlink():
            continue
        pliki, bledy = config_rejestr.wczytaj_pliki_miejsca(sciezka, "nowy")
        if not bledy:
            wynik[identyfikator] = pliki
    return wynik


def miejsca_z_wejsciem(u: Ustawienia, sciezki: set[str]) -> list[str]:
    """Miejsca nowego układu, których składanie czyta którykolwiek z plików `sciezki` (według `config_rejestr.wejscia_skladania`)."""
    wynik = []
    for identyfikator, pliki in miejsca_nowego_ukladu(u).items():
        if sciezki & set(config_rejestr.wejscia_skladania(u, pliki)):
            wynik.append(identyfikator)
    return wynik


def _account_candidate(candidate: dict[str, str | None] | None, identifier: str) -> tuple[str, str] | None:
    """(katalog względem `danaco-users-config`, treść) pliku `account.json` kandydata z polem `profile` równym identyfikatorowi: miejsce
    zakładane tą zmianą w układzie kont."""
    pattern = re.compile(rf"^{config_git.KATALOG_KONT}/({NAZWA}(?:/{NAZWA})?)/{re.escape(config_account_files.ACCOUNT_FILE)}\Z")
    for path, text in (candidate or {}).items():
        match = pattern.match(path)
        if text and match:
            with contextlib.suppress(ValueError, AttributeError):
                if json.loads(text).get("profile") == identifier:
                    return match.group(1), text
    return None


def candidate_directory(candidate: dict[str, str | None] | None, identifier: str) -> str | None:
    """Katalog konta miejsca zakładanego przez kandydata (patrz `_account_candidate`) albo `None`."""
    found = _account_candidate(candidate, identifier)
    return found[0] if found else None


def _serwery_miejsca(miejsca: dict[str, dict[str, dict[str, Any]]], identyfikator: str, kandydat: dict[str, str | None] | None) -> list[str]:
    """Pole `serwery` miejsca: z pliku kandydata (miejsce zakładane albo zmieniane tą zmianą), inaczej z repozytorium; brak pola = oba serwery."""
    projekt, _, miejsce = identyfikator.partition("/")
    found = _account_candidate(kandydat, identyfikator)
    tekst = (kandydat or {}).get(sciezka_miejsca(projekt, miejsce, "profile.json")) or (found[1] if found else None)
    if tekst:
        try:
            dane = json.loads(tekst)
            serwery = dane.get("servers", dane.get("serwery"))
        except (ValueError, AttributeError):
            serwery = None
    else:
        serwery = (miejsca.get(identyfikator, {}).get("profile.json") or {}).get("serwery")
    return [s for s in serwery if isinstance(s, str)] if isinstance(serwery, list) and serwery else list(SERWERY)


def lokalne(u: Ustawienia, identyfikatory: list[str], kandydat: dict[str, str | None] | None = None) -> list[str]:
    """Miejsca z listy, które są przeznaczone dla tego serwera (pole `serwery`; brak pola = każdy serwer)."""
    miejsca = miejsca_nowego_ukladu(u)
    return [i for i in identyfikatory if u.serwer in _serwery_miejsca(miejsca, i, kandydat)]


def serwery_miejsc(u: Ustawienia, identyfikatory: list[str], kandydat: dict[str, str | None] | None = None) -> list[str]:
    miejsca = miejsca_nowego_ukladu(u)
    wynik: list[str] = []
    for i in identyfikatory:
        for s in _serwery_miejsca(miejsca, i, kandydat):
            if s not in wynik:
                wynik.append(s)
    return wynik


def ogranicz_miejsca(identyfikatory: list[str]) -> list[str]:
    if len(identyfikatory) > MAKS_MIEJSC_W_ZAKRESIE:
        raise BladAkcji("cel-niedozwolony", f"Ta zmiana dotknęłaby {len(identyfikatory)} miejsc (limit {MAKS_MIEJSC_W_ZAKRESIE}), więc panel jej nie sprawdzi w jednym kroku.")
    return identyfikatory


def katalog_repozytorium(u: Ustawienia) -> Path:
    return u.danaco_config.korzen


def wersja_plikow(u: Ustawienia, sciezki: list[str]) -> str:
    """Znacznik wersji zbioru plików do kontroli równoczesnej zmiany: skrót ostatniego zatwierdzenia i skrót treści każdego pliku (brak pliku też się liczy),
    więc zmiana któregokolwiek pliku, także niezatwierdzona, zmienia znacznik."""
    suma = hashlib.sha256()
    for sciezka in sorted(set(sciezki)):
        try:
            tresc = (u.danaco_config.korzen / sciezka).read_bytes()
        except OSError:
            tresc = b"brak"
        suma.update(sciezka.encode("utf-8") + b"\0" + (wersja_sciezki(u, sciezka) or "brak").encode("ascii") + b"\0" + hashlib.sha256(tresc).digest())
    return suma.hexdigest()[:24]
