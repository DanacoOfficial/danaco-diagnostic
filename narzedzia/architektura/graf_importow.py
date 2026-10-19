#!/usr/bin/env python3
"""Graf importów pakietu `danaco_diagnostic` i sprawdzenie reguł warstw (projekt architektury: rozdz. B.1 i Z.1).

Biblioteka standardowa; nic nie importuje z pakietu — pliki `.py` są czytane drzewem składniowym (AST). Korzystają z tego
`app/testy/architektura/test_warstwy.py` i `test_cykle.py` oraz człowiek:

    python3 narzedzia/architektura/graf_importow.py          # najczęściej importowane, najwięcej importujące, stan migracji, cykle, naruszenia warstw
    python3 narzedzia/architektura/graf_importow.py --json   # stan do zamrożenia w testach (naruszenia warstw i cykle)

Węzły grafu: moduł przeniesiony do podpakietu zachowuje nazwę dawnego pliku-aliasu z korzenia pakietu (np. `kontekst` dla
`rdzen/kontekst.py`), więc listy zamrożone w testach nie zmieniają się, gdy kolejne pakiety prac przenoszą moduły. Moduł jeszcze
nieprzeniesiony ma warstwę z tabeli docelowych ścieżek (`DOCELOWE_SCIEZKI`, projekt architektury rozdz. C.2). Po usunięciu aliasów
(etap 5) węzły dostają nazwy ścieżkowe, a ta tabela traci rację bytu.
"""

import argparse
import ast
import collections
import functools
import json
import signal
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

NAZWA_PAKIETU = "danaco_diagnostic"
KORZEN_PAKIETU = Path(__file__).resolve().parents[2] / "app" / NAZWA_PAKIETU
ZNACZNIK_ALIASU = "Alias zgodności"
# Warstwa każdego podpakietu (rozdz. B.1): import wolno kierować tylko do warstwy o numerze niższym albo równym.
WARSTWY_PAKIETOW = {
    "rdzen": 0, "ustawienia": 1, "wspolne": 2, "interfejs": 2, "zbieracze": 3, "domeny": 4, "akcje": 5, "http": 6, "usluga": 7, "polecenia": 7,
}
# Dawna nazwa modułu (plik w korzeniu pakietu) → docelowa ścieżka bez rozszerzenia (rozdz. C.2). Dla modułu, który jeszcze nie został
# przeniesiony, stąd bierze się warstwa i domena; po przeniesieniu liczy się faktyczna ścieżka.
DOCELOWE_SCIEZKI: dict[str, str] = {
    # rdzen
    "__init__": "rdzen/wersja",
    "dziennik": "rdzen/dziennik",
    "kontekst": "rdzen/kontekst",
    "oczyszczanie": "rdzen/oczyszczanie",
    "opis_akcji": "rdzen/opis_akcji",
    "pamiec_procesu": "rdzen/pamiec_procesu",
    "pliki": "rdzen/pliki",
    "uprawnienia_uslugi": "rdzen/uprawnienia_uslugi",
    # akcje
    "akcje": "akcje/wykonanie",
    "akcje_zarzadzania": "akcje/rejestr",
    "historia_napraw": "akcje/historia_napraw",
    "odczyty_zarzadzania": "akcje/odczyty",
    # domeny/aktualizacje
    "wstrzymanie_pakietow": "domeny/aktualizacje/wstrzymanie_pakietow",
    # domeny/alarmy
    "powiadomienia_alarmow": "domeny/alarmy/powiadomienia",
    # domeny/asystent
    "asystent": "domeny/asystent/usluga",
    "asystent_miejsce": "domeny/asystent/miejsce",
    "asystent_mowa": "domeny/asystent/mowa",
    "asystent_polecenia": "domeny/asystent/polecenia",
    "asystent_proces": "domeny/asystent/proces",
    "asystent_rozmowy": "domeny/asystent/rozmowy",
    "asystent_ustawienia": "domeny/asystent/ustawienia",
    "asystent_zalaczniki": "domeny/asystent/zalaczniki",
    "mowa_google": "domeny/asystent/mowa_google",
    "mowa_rozpoznawanie": "domeny/asystent/mowa_rozpoznawanie",
    "mowa_zdalna": "domeny/asystent/mowa_zdalna",
    # domeny/danaco_too
    "danaco_too": "domeny/danaco_too/danaco_too",
    # domeny/dostepy
    "dostepy": "domeny/dostepy/model",
    "dostepy_akcje": "domeny/dostepy/akcje",
    "dostepy_klucze": "domeny/dostepy/klucze",
    "dostepy_skutki": "domeny/dostepy/skutki",
    # domeny/konfiguracja_code_cli
    "config_akcje": "domeny/konfiguracja_code_cli/akcje",
    "config_git": "domeny/konfiguracja_code_cli/git_zapis",
    "config_historia": "domeny/konfiguracja_code_cli/miejsca/historia",
    "config_hooki_zainstalowane": "domeny/konfiguracja_code_cli/hooki/zainstalowane",
    "config_hooks": "domeny/konfiguracja_code_cli/hooki/reguly",
    "config_hooks_akcje": "domeny/konfiguracja_code_cli/hooki/akcje",
    "config_instrukcje": "domeny/konfiguracja_code_cli/zasoby/instrukcje",
    "config_katalog": "domeny/konfiguracja_code_cli/miejsca/katalog",
    "config_kod": "domeny/konfiguracja_code_cli/uruchomienia/kod",
    "config_mcp": "domeny/konfiguracja_code_cli/zasoby/mcp",
    "config_nakladka": "domeny/konfiguracja_code_cli/miejsca/nakladka",
    "config_nowe_miejsce": "domeny/konfiguracja_code_cli/miejsca/nowe_miejsce",
    "config_podagenci": "domeny/konfiguracja_code_cli/zasoby/podagenci",
    "config_polityka": "domeny/konfiguracja_code_cli/zasoby/polityka",
    "config_proba": "domeny/konfiguracja_code_cli/zasoby/proba",
    "config_przechwytywanie": "domeny/konfiguracja_code_cli/uruchomienia/przechwytywanie",
    "config_raport": "domeny/konfiguracja_code_cli/uruchomienia/raport",
    "config_rejestr": "domeny/konfiguracja_code_cli/miejsca/rejestr",
    "config_rozpoznanie": "domeny/konfiguracja_code_cli/uruchomienia/rozpoznanie",
    "config_uruchomienia": "domeny/konfiguracja_code_cli/uruchomienia/dziennik_uruchomien",
    "config_usluga": "domeny/konfiguracja_code_cli/serwis",
    "config_wersje": "domeny/konfiguracja_code_cli/uruchomienia/wersje",
    "config_zakres": "domeny/konfiguracja_code_cli/zasoby/zakres",
    "config_zapis": "domeny/konfiguracja_code_cli/miejsca/zapis",
    "config_zasoby": "domeny/konfiguracja_code_cli/zasoby/potok",
    "config_zgodnosc": "domeny/konfiguracja_code_cli/uruchomienia/zgodnosc",
    "config_zmiany": "domeny/konfiguracja_code_cli/miejsca/zmiany",
    "config_zmienne_danaco": "domeny/konfiguracja_code_cli/zasoby/zmienne_danaco",
    "etapy_code_cli": "domeny/konfiguracja_code_cli/etapy",
    "hook_engine": "domeny/konfiguracja_code_cli/hooki/adapter",
    "synchronizacja": "domeny/konfiguracja_code_cli/synchronizacja",
    # domeny/konta_modelu
    "config_accounts": "domeny/konta_modelu/konta",
    "config_accounts_akcje": "domeny/konta_modelu/akcje",
    "config_accounts_oauth": "domeny/konta_modelu/oauth",
    # domeny/koszty
    "config_limits": "domeny/koszty/limity",
    "costs": "domeny/koszty/koszty",
    # domeny/odwiedziny
    "agenci": "domeny/odwiedziny/agenci",
    "dzienniki_caddy": "domeny/odwiedziny/dzienniki_caddy",
    "geolokalizacja": "domeny/odwiedziny/geolokalizacja",
    "kraje": "domeny/odwiedziny/kraje",
    "mmdb": "domeny/odwiedziny/mmdb",
    "odwiedziny": "domeny/odwiedziny/usluga",
    "odwiedziny_baza": "domeny/odwiedziny/baza",
    "odwiedziny_domeny": "domeny/odwiedziny/hierarchia_domen",
    "odwiedziny_klasyfikacja": "domeny/odwiedziny/klasyfikacja",
    "odwiedziny_zapytania": "domeny/odwiedziny/zapytania",
    "odwiedziny_zbieranie": "domeny/odwiedziny/zbieranie",
    "search_console": "domeny/odwiedziny/search_console",
    "sieci_centrow_danych": "domeny/odwiedziny/sieci_centrow_danych",
    "weryfikacja_robotow": "domeny/odwiedziny/weryfikacja_robotow",
    "zrodla_ruchu": "domeny/odwiedziny/zrodla_ruchu",
    # domeny/pliki
    "archiwum_zip": "domeny/pliki/archiwum_zip",
    "eksplorator": "domeny/pliki/eksplorator",
    "historia_sciezki": "domeny/pliki/historia_sciezki",
    "katalog_terminala": "domeny/pliki/katalog_terminala",
    "kopiowanie": "domeny/pliki/kopiowanie",
    "kosz_wpisy": "domeny/pliki/kosz_wpisy",
    "pliki_serwerow": "domeny/pliki/serwerow",
    "podglady_uprawnien": "domeny/pliki/podglady_uprawnien",
    "punkty_kopii": "domeny/pliki/punkty_kopii",
    "uprawnienia": "domeny/pliki/uprawnienia",
    "wlasciwosci": "domeny/pliki/wlasciwosci",
    # domeny/poczta
    "cloudflare_poczta": "domeny/poczta/cloudflare",
    "poczta_serwerow": "domeny/poczta/serwerow",
    "stalwart": "domeny/poczta/stalwart",
    "zarzadzanie_poczta": "domeny/poczta/zarzadzanie",
    # domeny/repozytorium_konfiguracji
    "repozytorium_konfiguracji": "domeny/repozytorium_konfiguracji/operacje",
    "wdrozenie_konfiguracji": "domeny/repozytorium_konfiguracji/wdrozenie",
    # domeny/serwery
    "dodawanie_serwerow": "domeny/serwery/dodawanie_serwerow",
    "dostep_tunel": "domeny/serwery/dostep_tunel",
    "polaczenia": "domeny/serwery/polaczenia",
    "sasiedzi": "domeny/serwery/sasiedzi",
    # domeny/strony
    "strony": "domeny/strony/monitor",
    "strony_cele": "domeny/strony/cele",
    "strony_historia": "domeny/strony/historia",
    "strony_na_zadanie": "domeny/strony/na_zadanie",
    "strony_sondy": "domeny/strony/sondy",
    # domeny/terminal
    "terminal": "domeny/terminal/terminal",
    # domeny/wlasciciel
    "adresy_wlasciciela": "domeny/wlasciciel/adresy_wlasciciela",
    "cbor": "domeny/wlasciciel/cbor",
    "klucze_dostepu": "domeny/wlasciciel/klucze_dostepu",
    "logowanie": "domeny/wlasciciel/logowanie",
    "powiadomienia_push": "domeny/wlasciciel/powiadomienia_push",
    "profil": "domeny/wlasciciel/profil",
    "uwierzytelnianie": "domeny/wlasciciel/uwierzytelnianie",
    # domeny/wydania
    "releases": "domeny/wydania/wydania",
    "releases_actions": "domeny/wydania/akcje",
    # domeny/zarzadzanie
    "akcje_zadan": "domeny/zarzadzanie/zadania_akcje",
    "danaco_code_cli_sessions": "domeny/zarzadzanie/sesje_code_cli",
    "dostep": "domeny/zarzadzanie/dostep",
    "dyski_szczegoly": "domeny/zarzadzanie/dyski_szczegoly",
    "dziennik_systemowy": "domeny/zarzadzanie/dziennik_systemowy",
    "fail2ban": "domeny/zarzadzanie/fail2ban",
    "klucze_ssh": "domeny/zarzadzanie/klucze_ssh",
    "konta_bezpieczenstwo": "domeny/zarzadzanie/konta_bezpieczenstwo",
    "konta_serwera": "domeny/zarzadzanie/konta_serwera",
    "kontenery_akcje": "domeny/zarzadzanie/kontenery_akcje",
    "ochrona_adresow": "domeny/zarzadzanie/ochrona_adresow",
    "porty_dockera": "domeny/zarzadzanie/porty_dockera",
    "procesy_lista": "domeny/zarzadzanie/procesy_lista",
    "tokeny_github": "domeny/zarzadzanie/tokeny_github",
    "witryny_caddy": "domeny/zarzadzanie/witryny_caddy",
    "wyniki_maszyn": "domeny/zarzadzanie/wyniki_maszyn",
    "zadania_szczegoly": "domeny/zarzadzanie/zadania_szczegoly",
    "zakonczenie_grup": "domeny/zarzadzanie/zakonczenie_grup",
    "zapora": "domeny/zarzadzanie/zapora",
    "zarzadzanie_uslugami": "domeny/zarzadzanie/uslugi_akcje",
    # domeny/zlecenia
    "orders": "domeny/zlecenia/zlecenia",
    "orders_actions": "domeny/zlecenia/akcje",
    "orders_supervision": "domeny/zlecenia/nadzor",
    # http
    "serwer": "http/serwer",
    # interfejs
    "aplikacja": "interfejs/aplikacja",
    "skladanie_interfejsu": "interfejs/skladanie",
    "strona": "interfejs/strona",
    # polecenia
    "__main__": "polecenia/__init__",
    "sprawdzenie": "polecenia/sprawdzenie",
    # usluga
    "usluga": "usluga/__init__",
    # ustawienia
    "ustawienia": "ustawienia/__init__",
    # wspolne
    "acl_posix": "wspolne/acl_posix",
    "caddy_odczyt": "wspolne/caddy_odczyt",
    "caddy_walidacja": "wspolne/caddy_walidacja",
    "dns_publiczny": "wspolne/dns_publiczny",
    "git_repozytorium": "wspolne/git_repozytorium",
    "harmonogram": "wspolne/harmonogram",
    "jednostki": "wspolne/jednostki_systemd",
    "kontrola_skladni": "wspolne/kontrola_skladni",
    "krytyczne": "wspolne/krytyczne",
    "opisy_uslug": "wspolne/opisy_uslug",
    "poczta": "wspolne/email_smtp",
    "poza_sandbox": "wspolne/poza_sandbox",
    "tokeny_kont": "wspolne/tokeny_kont",
    "wiadomosci": "wspolne/wiadomosci_email",
    "wireguard": "wspolne/wireguard",
    # zbieracze
    "aktualizacje": "zbieracze/aktualizacje",
    "alarmy": "zbieracze/alarmy",
    "historia_alarmow": "zbieracze/historia_alarmow",
    "kontenery": "zbieracze/kontenery",
    "kontrole_zewnetrzne": "zbieracze/kontrole_zewnetrzne",
    "kopie": "zbieracze/kopie",
    "kosz": "zbieracze/kosz",
    "maszyny": "zbieracze/maszyny",
    "porzadek": "zbieracze/porzadek",
    "procesy": "zbieracze/procesy",
    "sesje": "zbieracze/sesje",
    "siec": "zbieracze/siec",
    "stan": "zbieracze/stan",
    "system": "zbieracze/zasoby",
    "trend": "zbieracze/trend",
    "uslugi": "zbieracze/uslugi",
    "wyciszenia_alarmow": "zbieracze/wyciszenia_alarmow",
    "zadania": "zbieracze/zadania",
    "zdrowie_dyskow": "zbieracze/zdrowie_dyskow",
}


@functools.lru_cache(maxsize=None)
def _drzewo(sciezka: Path, czas_zmiany_ns: int) -> ast.Module:
    return ast.parse(sciezka.read_text(encoding="utf-8"))


def drzewo_pliku(sciezka: Path) -> ast.Module:
    """Drzewo składniowe pliku, czytane raz na zmianę pliku (graf, aliasy i zliczanie korzystają z tych samych plików)."""
    return _drzewo(sciezka, sciezka.stat().st_mtime_ns)


@dataclass
class Modul:
    nazwa: str  # nazwa kropkowa względem pakietu (`rdzen.kontekst`; pakiet to jego `__init__`)
    sciezka: Path
    pakiet: str  # pakiet, względem którego liczą się importy względne
    alias_dla: str | None = None


@dataclass(frozen=True)
class Polozenie:
    warstwa: int | None
    pakiet: str | None  # pierwszy człon docelowej ścieżki (`wspolne`, `domeny`…)
    domena: str | None  # dla `domeny/<domena>/…`


def wczytaj_moduly(korzen: Path = KORZEN_PAKIETU) -> dict[str, Modul]:
    """Wszystkie moduły pakietu (bez `__init__.py` samego korzenia) po nazwach kropkowych; aliasy mają `alias_dla`."""
    moduly: dict[str, Modul] = {}
    for sciezka in sorted(korzen.rglob("*.py")):
        if "__pycache__" in sciezka.parts:
            continue
        czesci = list(sciezka.relative_to(korzen).with_suffix("").parts)
        jest_pakietem = czesci[-1] == "__init__"
        if jest_pakietem:
            czesci.pop()
        if not czesci:
            continue
        nazwa = ".".join(czesci)
        moduly[nazwa] = Modul(nazwa, sciezka, nazwa if jest_pakietem else ".".join(czesci[:-1]))
    for modul in moduly.values():
        modul.alias_dla = _cel_aliasu(modul, moduly)
    return moduly


def _cel_aliasu(modul: Modul, moduly: dict[str, Modul]) -> str | None:
    """Moduł-alias (pierwszy wiersz opisu zaczyna się od „Alias zgodności”) wskazuje cel instrukcją `from … import cel as _modul`."""
    drzewo = drzewo_pliku(modul.sciezka)
    opis = ast.get_docstring(drzewo) or ""
    if not opis.startswith(ZNACZNIK_ALIASU):
        return None
    for wezel in ast.walk(drzewo):
        if isinstance(wezel, ast.ImportFrom) and any(a.asname == "_modul" for a in wezel.names):
            nazwa_celu = next(a.name for a in wezel.names if a.asname == "_modul")
            for cel in rozwiaz_import(modul.pakiet, wezel.level, wezel.module, [nazwa_celu], moduly):
                return cel
    return None


def _podstawa(pakiet: str, poziom: int) -> str | None:
    """Pakiet, względem którego liczy się import względny o danym poziomie (1 = bieżący pakiet, 2 = nadrzędny…)."""
    czesci = pakiet.split(".") if pakiet else []
    if poziom - 1 > len(czesci):
        return None
    return ".".join(czesci[: len(czesci) - (poziom - 1)])


def _najdluzszy_istniejacy(nazwa: str, moduly: dict[str, Modul]) -> str | None:
    czesci = nazwa.split(".") if nazwa else []
    while czesci:
        kandydat = ".".join(czesci)
        if kandydat in moduly:
            return kandydat
        czesci.pop()
    return None


def rozwiaz_import(pakiet: str, poziom: int, modul: str | None, nazwy: list[str], moduly: dict[str, Modul]) -> list[str]:
    """Istniejące moduły pakietu, do których prowadzi instrukcja `from <poziom kropek><modul> import <nazwy>`; obcy import daje pustą listę."""
    if poziom == 0:
        if modul is None or not (modul == NAZWA_PAKIETU or modul.startswith(NAZWA_PAKIETU + ".")):
            return []
        podstawa = modul[len(NAZWA_PAKIETU) + 1:]
    else:
        baza = _podstawa(pakiet, poziom)
        if baza is None:
            return []
        podstawa = ".".join(c for c in (baza, modul) if c)
    wynik: list[str] = []
    for nazwa in nazwy:
        kandydat = f"{podstawa}.{nazwa}" if podstawa else nazwa
        if kandydat in moduly:
            wynik.append(kandydat)
            continue
        cel = _najdluzszy_istniejacy(podstawa, moduly)
        if cel is not None:
            wynik.append(cel)
    return list(dict.fromkeys(wynik))


def _importy(drzewo: ast.AST) -> Iterator[ast.Import | ast.ImportFrom]:
    """Instrukcje importu w całym module, także w funkcjach; bloki `if TYPE_CHECKING:` (same typy, bez zależności w czasie działania) pomijane."""
    for dziecko in ast.iter_child_nodes(drzewo):
        if isinstance(dziecko, (ast.Import, ast.ImportFrom)):
            yield dziecko
        elif isinstance(dziecko, ast.If) and _warunek_typow(dziecko.test):
            for wezel in dziecko.orelse:
                yield from _importy_wezla(wezel)
        else:
            yield from _importy(dziecko)


def _importy_wezla(wezel: ast.AST) -> Iterator[ast.Import | ast.ImportFrom]:
    if isinstance(wezel, (ast.Import, ast.ImportFrom)):
        yield wezel
    else:
        yield from _importy(wezel)


def _warunek_typow(test: ast.expr) -> bool:
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING")


def kanoniczna(nazwa: str, moduly: dict[str, Modul]) -> str:
    """Nazwa modułu docelowego po przejściu przez alias."""
    modul = moduly.get(nazwa)
    return modul.alias_dla if modul is not None and modul.alias_dla else nazwa


def napisane_cele_importow(modul: Modul, moduly: dict[str, Modul]) -> set[str]:
    """Nazwy modułów pakietu, które moduł importuje, tak jak je napisano (alias zostaje aliasem; bez siebie)."""
    drzewo = drzewo_pliku(modul.sciezka)
    cele: set[str] = set()
    for wezel in _importy(drzewo):
        if isinstance(wezel, ast.ImportFrom):
            nazwy = [a.name for a in wezel.names]
            cele.update(rozwiaz_import(modul.pakiet, wezel.level, wezel.module, nazwy, moduly))
        else:
            for a in wezel.names:
                cele.update(rozwiaz_import("", 0, a.name, [], moduly))
    cele.discard(modul.nazwa)
    return cele


def cele_importow(modul: Modul, moduly: dict[str, Modul]) -> set[str]:
    """Kanoniczne nazwy modułów pakietu, które moduł importuje (bez siebie)."""
    kanoniczne = {kanoniczna(c, moduly) for c in napisane_cele_importow(modul, moduly)}
    kanoniczne.discard(modul.nazwa)
    return kanoniczne


def identyfikatory(moduly: dict[str, Modul]) -> dict[str, str]:
    """Nazwa kanoniczna → identyfikator węzła: nazwa dawnego pliku-aliasu, a gdy modułu nie przeniesiono — jego własna nazwa."""
    wynik = {nazwa: nazwa for nazwa, m in moduly.items() if not m.alias_dla}
    for nazwa in sorted(moduly):
        cel = moduly[nazwa].alias_dla
        if cel and (cel not in wynik or wynik[cel] == cel):
            wynik[cel] = nazwa
    return wynik


def zbuduj_graf(korzen: Path = KORZEN_PAKIETU) -> tuple[dict[str, set[str]], dict[str, str], dict[str, Modul]]:
    """(graf identyfikator → identyfikatory importowanych, nazwa kanoniczna → identyfikator, moduły)."""
    moduly = wczytaj_moduly(korzen)
    ident = identyfikatory(moduly)
    graf: dict[str, set[str]] = {}
    for nazwa, modul in moduly.items():
        if modul.alias_dla:
            continue
        graf[ident[nazwa]] = {ident[c] for c in cele_importow(modul, moduly) if c in ident}
    return graf, ident, moduly


def polozenie(nazwa_kanoniczna: str, identyfikator: str) -> Polozenie:
    """Warstwa, pakiet i domena modułu: z faktycznej ścieżki, a dla modułu z korzenia pakietu z tabeli docelowych ścieżek."""
    czesci = nazwa_kanoniczna.split(".")
    if czesci[0] not in WARSTWY_PAKIETOW:
        docelowa = DOCELOWE_SCIEZKI.get(identyfikator) or DOCELOWE_SCIEZKI.get(czesci[0])
        if docelowa is None:
            return Polozenie(None, None, None)
        czesci = docelowa.split("/")
    domena = czesci[1] if czesci[0] == "domeny" and len(czesci) > 1 else None
    return Polozenie(WARSTWY_PAKIETOW[czesci[0]], czesci[0], domena)


def naruszenie_warstw(zrodlo: Polozenie, cel: Polozenie, cel_jest_init_domeny: bool) -> bool:
    """Czy import ze `zrodlo` do `cel` łamie macierz warstw (rozdz. B.1)."""
    if zrodlo.warstwa is None or cel.warstwa is None:
        return False
    if cel.warstwa > zrodlo.warstwa:
        return True
    if zrodlo.warstwa == 2 and cel.warstwa == 2:
        return zrodlo.pakiet != cel.pakiet  # `wspolne` i `interfejs` nie importują się nawzajem
    if zrodlo.warstwa == 4 and cel.warstwa == 4:
        return zrodlo.domena != cel.domena and not cel_jest_init_domeny  # inne domeny tylko przez ich `__init__`
    return False


def naruszenia(graf: dict[str, set[str]], ident: dict[str, str], moduly: dict[str, Modul]) -> list[tuple[str, str]]:
    """Naruszenia macierzy warstw jako pary (źródło, cel) identyfikatorów węzłów, posortowane."""
    po_id = {i: n for n, i in ident.items()}
    wynik: list[tuple[str, str]] = []
    for zrodlo, cele in graf.items():
        pz = polozenie(po_id[zrodlo], zrodlo)
        for cel in cele:
            nazwa_celu = po_id[cel]
            czesci = nazwa_celu.split(".")
            init_domeny = len(czesci) == 2 and czesci[0] == "domeny"
            if naruszenie_warstw(pz, polozenie(nazwa_celu, cel), init_domeny):
                wynik.append((zrodlo, cel))
    return sorted(wynik)


def cykle(graf: dict[str, set[str]]) -> list[tuple[str, ...]]:
    """Silnie spójne składowe o więcej niż jednym węźle (algorytm Tarjana), każda jako posortowana krotka identyfikatorów."""
    indeks: dict[str, int] = {}
    niski: dict[str, int] = {}
    stos: list[str] = []
    na_stosie: set[str] = set()
    wynik: list[tuple[str, ...]] = []
    licznik = 0

    def przejdz(wezel: str) -> None:
        nonlocal licznik
        indeks[wezel] = niski[wezel] = licznik
        licznik += 1
        stos.append(wezel)
        na_stosie.add(wezel)
        for sasiad in sorted(graf.get(wezel, ())):
            if sasiad not in indeks:
                przejdz(sasiad)
                niski[wezel] = min(niski[wezel], niski[sasiad])
            elif sasiad in na_stosie:
                niski[wezel] = min(niski[wezel], indeks[sasiad])
        if niski[wezel] == indeks[wezel]:
            skladowa = []
            while True:
                w = stos.pop()
                na_stosie.discard(w)
                skladowa.append(w)
                if w == wezel:
                    break
            if len(skladowa) > 1:
                wynik.append(tuple(sorted(skladowa)))

    sys.setrecursionlimit(max(sys.getrecursionlimit(), 10_000))
    for wezel in sorted(graf):
        if wezel not in indeks:
            przejdz(wezel)
    return sorted(wynik)


def najczesciej_importowane(graf: dict[str, set[str]], ile: int = 10) -> list[tuple[str, int]]:
    licznik = collections.Counter(cel for cele in graf.values() for cel in cele)
    return licznik.most_common(ile)


def najwiecej_importujace(graf: dict[str, set[str]], ile: int = 8) -> list[tuple[str, int]]:
    return sorted(((w, len(c)) for w, c in graf.items()), key=lambda p: (-p[1], p[0]))[:ile]


def stan_migracji(moduly: dict[str, Modul]) -> dict[str, object]:
    """Ile zostało do przepisania importów na nowe adresy: liczba aliasów oraz importy (para moduł–cel) napisane dawnym adresem, czyli przez alias,
    i wszystkie importy modułów leżących w korzeniu pakietu (aliasy i moduły jeszcze nieprzeniesione), według pakietu, z którego importuje moduł
    (`korzeń` to moduł leżący w korzeniu pakietu)."""
    przez_alias: collections.Counter[str] = collections.Counter()
    do_korzenia: collections.Counter[str] = collections.Counter()
    for nazwa, modul in moduly.items():
        if modul.alias_dla:
            continue
        zrodlo = nazwa.split(".")[0] if "." in nazwa or modul.sciezka.name == "__init__.py" else "korzeń"
        for cel in napisane_cele_importow(modul, moduly):
            przez_alias[zrodlo] += bool(moduly[cel].alias_dla)
            do_korzenia[zrodlo] += "." not in cel and moduly[cel].sciezka.name != "__init__.py"
    return {"aliasy": sum(1 for m in moduly.values() if m.alias_dla),
            "przez_alias": {z: n for z, n in sorted(przez_alias.items()) if n}, "do_korzenia": {z: n for z, n in sorted(do_korzenia.items()) if n}}


def stan(korzen: Path = KORZEN_PAKIETU) -> dict[str, object]:
    graf, ident, moduly = zbuduj_graf(korzen)
    return {
        "moduly": len(graf), "krawedzie": sum(len(c) for c in graf.values()),
        "naruszenia_warstw": [f"{z} -> {c}" for z, c in naruszenia(graf, ident, moduly)],
        "cykle": [list(c) for c in cykle(graf)],
    }


def main(argumenty: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Graf importów pakietu danaco_diagnostic, naruszenia warstw i cykle.")
    parser.add_argument("--json", action="store_true", help="wypisz stan do zamrożenia w testach (JSON) zamiast raportu")
    parser.add_argument("--katalog", type=Path, default=KORZEN_PAKIETU, help="katalog pakietu (domyślnie app/danaco_diagnostic)")
    opcje = parser.parse_args(argumenty)
    if opcje.json:
        print(json.dumps(stan(opcje.katalog), ensure_ascii=False, indent=1))
        return 0
    graf, ident, moduly = zbuduj_graf(opcje.katalog)
    zlamania = naruszenia(graf, ident, moduly)
    print(f"Moduły: {len(graf)}, importy między nimi: {sum(len(c) for c in graf.values())}")
    print("Najczęściej importowane:", ", ".join(f"{n} {k}" for n, k in najczesciej_importowane(graf)))
    print("Najwięcej importujące:", ", ".join(f"{n} {k}" for n, k in najwiecej_importujace(graf)))
    migracja = stan_migracji(moduly)
    for opis, klucz in (("Importy dawnym adresem (przez alias)", "przez_alias"), ("Importy modułów z korzenia pakietu", "do_korzenia")):
        rozbicie = migracja[klucz]
        print(f"{opis}: {sum(rozbicie.values())} ({', '.join(f'{z} {n}' for z, n in sorted(rozbicie.items(), key=lambda p: (-p[1], p[0])))})")
    print(f"Aliasy zgodności: {migracja['aliasy']}")
    skladowe = cykle(graf)
    print(f"Cykle ({len(skladowe)}):")
    for skladowa in skladowe:
        print("  " + " <-> ".join(skladowa))
    print(f"Naruszenia warstw ({len(zlamania)}):")
    for zrodlo, cel in zlamania:
        print(f"  {zrodlo} -> {cel}")
    return 0


if __name__ == "__main__":
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # `| head` nie kończy się śladem wyjątku
    sys.exit(main())
