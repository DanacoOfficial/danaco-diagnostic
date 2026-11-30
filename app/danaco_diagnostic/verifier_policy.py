# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zasady sesji z tokenem weryfikatora: dozwolone metody, adresy źródłowe i trasy odczytu.

Sesja z tokenem tylko odczytuje: metody GET i HEAD, połączenie bezpośrednie z 127.0.0.1 albo ::1 (adres z gniazda TCP, nie z nagłówka) i trasy z listy
poniżej; jedyny wyjątek od „tylko GET i HEAD” to jawna lista tras POST będących czystymi odczytami (`POST_READ_ROUTES`, każda z uzasadnieniem). Lista jest zamknięta: nowa trasa jest dla weryfikatora niedostępna, dopóki jej tu nie dopisać. Zamknięte są odczyty treści plików, wiadomości,
obiektów magazynów, skanów i rozmów asystenta oraz ramka podglądu przeglądarki, bo ich zawartość nie przechodzi przez filtr pól (`verifier_redaction`).
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from .app import ADRES_EDYTORA, ADRES_LICENCJI_EDYTORA, ADRES_LICENCJI_TERMINALA, ADRES_TERMINALA
from .app import PLIKI as PLIKI_APLIKACJI
from .backup_points import NAZWA_KATALOGU
from .verifier_token import LOCAL_SOURCES

ERROR_READ_ONLY = "verifier-read-only"
ERROR_LOCAL_ONLY = "verifier-local-only"
ERROR_ROUTE_DENIED = "verifier-route-denied"
ERROR_REDACTION = "verifier-redaction-failed"

READ_METHODS = frozenset({"GET", "HEAD"})
# Największa treść żądania POST z listy odczytów (parametry: serwer, ścieżka, filtr).
MAKS_TRESC_POST_B = 64 * 1024

# Pliki strony i pakiety widoków (bez danych), pojedyncze odczyty stanu i widoki, które mają własne maskowanie pól sekretów.
EXACT_ROUTES = frozenset({
    "/", ADRES_EDYTORA, ADRES_LICENCJI_EDYTORA, ADRES_TERMINALA, ADRES_LICENCJI_TERMINALA, *PLIKI_APLIKACJI,
    "/api/zdrowie", "/api/stan", "/api/akcje/dziennik", "/api/strony/szczegoly", "/api/pakiet", "/api/profil", "/api/profil/powiadomienia",
    "/api/activity-log", "/api/serwery/dodawanie", "/api/asystent/stan", "/api/model-accounts", "/api/dostepy", "/api/danaco-too/stan",
    "/api/preview-browser/targets", "/api/projects", "/api/repositories",
})
PREFIX_ROUTES = (
    "/api/sales/", "/api/odwiedziny/", "/api/orders/", "/api/costs/", "/api/danaco-config/", "/api/releases/", "/api/projects/", "/api/repositories/",
    "/api/platforms/", "/api/cloud/", "/api/printer/",
)
# Wyjątki od przedrostków: treść obiektu magazynu i pliki skanów drukarki.
DENIED_ROUTES = frozenset({"/api/cloud/obiekt/plik"})
DENIED_PREFIXES = ("/api/printer/scans/",)


@dataclass(frozen=True)
class PostRead:
    """Trasa POST będąca czystym odczytem: uzasadnienie (co robi kod obsługi i dlaczego nie zmienia stanu), operacje programu, które wywołuje
    (test jednostkowy sprawdza, że nie wywołuje innych), i pola żądania z ścieżkami do sprawdzenia przed wejściem w katalog punktu kopii."""

    reason: str
    operations: frozenset[str] = frozenset()
    path_fields: tuple[str, ...] = ()


# Trasy POST przyjęte dla tokenu weryfikatora. Kryterium: kod obsługi (i operacja programu, którą zleca) nie zapisuje na dysk, nie uruchamia poleceń
# zmieniających stan, nie przechodzi przez `akcje`, nie wydaje tokenów ani biletów i nie zwraca treści plików, wiadomości, rozmów ani obiektów magazynów.
# POST jest tu tylko dlatego, że żądanie niesie parametry (serwer, ścieżka, filtr); `POST /api/sesja/aktywnosc` zostaje odmową, bo zapisuje czas aktywności sesji.
POST_READ_ROUTES: dict[str, PostRead] = {
    "/api/zadania/szczegoly": PostRead(
        "Historia przebiegów i dziennik zadania zaplanowanego: `journalctl --no-pager` i `systemctl show` (lokalnie albo przez SSH `zadania-szczegoly`); tylko odczyt."),
    "/api/zarzadzanie/odczyt": PostRead(
        "Odczyty obszarów zarządzania serwerem (`odczyty_zarzadzania.ODCZYTY`) z listy `MANAGEMENT_READS`: stan z `ufw status`, `findmnt`, `systemctl list-units`, `ip`, `ping`, plików stanu; "
        "bez `pomiar-start` (uruchamia zadanie pomiaru), dzienników (treść), przebiegu sesji, tokenów GitHub i sprawdzeń zlecających żądania sieciowe."),
    "/api/kosz/lista": PostRead("Lista wpisów kosza: `os.scandir`, `stat`, `readlink` w katalogu kosza; nie przywraca, nie usuwa i nie odświeża pomiaru.", frozenset({"kosz-lista"}), ("szukaj",)),
    "/api/kosz/rozmiar": PostRead("Rozmiary wskazanych wpisów kosza (`stat`); bez zmiany kosza.", frozenset({"kosz-rozmiar"})),
    "/api/pliki/lista": PostRead("Lista katalogu (nazwy, rodzaje, rozmiary, czasy; bez treści plików): `os.scandir` i `stat`.", frozenset({"lista"}), ("sciezka",)),
    "/api/pliki/wlasciwosci": PostRead("Właściwości wpisu (typ, właściciel, prawa, czasy, początek pliku do rozpoznania typu): odczyt `stat` i `O_RDONLY`.",
                                       frozenset({"wlasciwosci-odczyt"}), ("sciezka",)),
    "/api/pliki/wlasciwosci/rozmiar": PostRead("Rozmiar katalogu: przejście po drzewie z `stat`, z limitem czasu.", frozenset({"wlasciwosci-rozmiar"}), ("sciezka",)),
    "/api/pliki/uprawnienia/odczyt": PostRead("Uprawnienia i ACL wskazanych wpisów: otwarcie `O_RDONLY | O_NOFOLLOW` i odczyt; nie wydaje tokenu podglądu (to robi `permissions/podglad`).",
                                              frozenset({"uprawnienia-odczyt"}), ("sciezki",)),
    "/api/pliki/historia": PostRead("Wpisy dziennika akcji dotyczące ścieżki: odczyt pliku dziennika usługi, bez wywołania serwera docelowego.", frozenset(), ("sciezka",)),
    "/api/poczta/przeglad": PostRead("Konta, domeny i aliasy serwera pocztowego: odczyt API zarządzania (GET); bez haseł, bez skrzynek.", frozenset({"przeglad"})),
    "/api/poczta/domena-dns": PostRead("Zalecane rekordy DNS domeny pocztowej: odczyt API zarządzania i obliczenie rekordów; bez zapisu w DNS.", frozenset({"domena-dns"})),
    "/api/poczta/cloudflare": PostRead("Przegląd przekazywania poczty w Cloudflare: zapytania GET do API dostawcy (strefy, reguły, adresy); bez zmian reguł."),
    "/api/backup-restore/zrodla": PostRead("Źródła kopii i liczba punktów: katalogi kopii plików i `veeamconfig` (lista); bez montowania punktu.", frozenset({"kopie-zrodla"})),
    "/api/backup-restore/punkty": PostRead("Lista punktów przywracania: katalogi kopii i `veeamconfig` (lista); bez montowania punktu.", frozenset({"kopie-punkty"})),
    "/api/backup-restore/historia": PostRead("Historia przywracania z dziennika akcji usługi; odczyt pliku dziennika."),
    "/api/konfiguracja/stan": PostRead("Stan repozytorium danaco-config: `git status` z `GIT_OPTIONAL_LOCKS=0`, `rev-list`; bez zapisu w repozytorium.", frozenset({"konfig-stan"})),
    "/api/konfiguracja/pliki": PostRead("Nazwy plików repozytorium danaco-config (`git ls-files`, `ls-tree`); bez treści plików.", frozenset({"konfig-pliki"})),
    "/api/konfiguracja/historia": PostRead("Rewizje repozytorium danaco-config (`git log`); bez różnic i bez treści plików.", frozenset({"konfig-historia"})),
    "/api/connectivity/tunnel": PostRead("Stan tunelu WireGuard i przekierowań SSH: `ip`, `systemctl`, `ping`, odczyt ustawień; kod trasy deklaruje „tylko odczyt”.", frozenset({"connectivity-tunnel"})),
    "/api/connectivity/terminals": PostRead("Terminale Diagnostic i sesje tmux/screen kont: `systemctl list-units`, lista sesji; bez wejścia do terminala.", frozenset({"connectivity-terminals"})),
    "/api/shared-files/overview": PostRead("Stan katalogów repozytorium plików i ulubione: odczyt katalogów i pliku ulubionych; zmienia je tylko `shared-files/favorite`."),
}
# Odczyty zarządzania (`odczyt` w żądaniu `/api/zarzadzanie/odczyt`) dozwolone dla weryfikatora; reszta z `odczyty_zarzadzania.ODCZYTY` jest zamknięta.
MANAGEMENT_READS = frozenset({
    "konta", "zapora", "witryny", "montowania", "pomiar-wynik", "procesy-lista", "procesy-zywe", "kontenery-montowania", "alarmy-historia", "aktualizacje-historia",
    "kopie-sesje", "kopie-sesja-dziennik", "agenci-modelu", "config-raport", "config-programy", "config-publikacja", "config-hooki-statystyki", "config-synchronizacja",
    "projekty-lista", "projekt-szczegoly", "repozytoria-lokalne", "activity-log", "connectivity-tunnel", "connectivity-terminals", "logowania", "sesje-dodatki",
})
# Katalog montażu punktu kopii: odczyt w nim odnotowuje czynność (opóźnia odmontowanie), więc ścieżki z tego katalogu są dla weryfikatora zamknięte.
BACKUP_MOUNT_SEGMENT = f"/{NAZWA_KATALOGU}/"


def post_read_route(path: str) -> bool:
    return path in POST_READ_ROUTES


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def post_body_error(path: str, body: Any) -> str | None:
    """Kod odmowy dla treści żądania POST albo `None`: `odczyt` spoza `MANAGEMENT_READS` to `verifier-read-only`, ścieżka w katalogu punktu kopii albo z `..` to `verifier-route-denied`."""
    entry = POST_READ_ROUTES.get(path)
    if entry is None or not isinstance(body, dict):
        return ERROR_READ_ONLY
    if path == "/api/zarzadzanie/odczyt" and body.get("odczyt") not in MANAGEMENT_READS:
        return ERROR_READ_ONLY
    for field in entry.path_fields:
        for text in _strings(body.get(field)):
            if ".." in text or BACKUP_MOUNT_SEGMENT in text + "/":
                return ERROR_ROUTE_DENIED
    return None


def source_allowed(source: str | None) -> bool:
    return source in LOCAL_SOURCES


def method_allowed(method: str) -> bool:
    return method in READ_METHODS


def route_allowed(path: str) -> bool:
    """Czy sesja weryfikatora może odczytać trasę (`path` bez zapytania); ścieżki z `..`, `//` i `%` są odrzucane."""
    if not path.startswith("/") or ".." in path or "//" in path or "%" in path:
        return False
    if path in DENIED_ROUTES or path.startswith(DENIED_PREFIXES):
        return False
    return path in EXACT_ROUTES or path.startswith(PREFIX_ROUTES)
