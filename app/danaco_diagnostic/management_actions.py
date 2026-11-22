# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Akcje zarządzania serwerem (konta, zapora, kontenery, Caddy, sesje Claude, katalogi dysku, konfiguracja i wersje Code CLI) zebrane w jednym miejscu dla modułu `akcje`."""

from collections.abc import Callable
from functools import partial
from typing import Any

from . import connectivity_terminals
from . import api_direct_switch, backup_restore_actions, cloud_actions, cloud_dns_actions, repair_queue_actions, config_accounts_actions as config_accounts_akcje, config_actions as config_akcje, accesses_actions as dostepy_akcje, git_actions, config_hooks_actions as config_hooks_akcje, config_versions as config_wersje, disk_details as dyski_szczegoly, fail2ban, account_security as konta_bezpieczenstwo, server_accounts as konta_serwera, containers_actions as kontenery_akcje, orders_actions, printer_actions, releases_actions, repair_actions, danaco_code_cli_sessions, synchronization as synchronizacja, caddy_sites as witryny_caddy, package_hold as wstrzymanie_pakietow, alert_mutes as wyciszenia_alarmow, firewall as zapora
from .context import Kontekst
from .action_description import OpisAkcji
from .settings import Ustawienia

MODULY: dict[str, Any] = {
    **dict.fromkeys(konta_serwera.AKCJE, konta_serwera),
    **dict.fromkeys(zapora.AKCJE, zapora),
    **dict.fromkeys(kontenery_akcje.AKCJE, kontenery_akcje),
    **dict.fromkeys(witryny_caddy.AKCJE, witryny_caddy),
    **dict.fromkeys(danaco_code_cli_sessions.AKCJE, danaco_code_cli_sessions),
    **dict.fromkeys(wstrzymanie_pakietow.AKCJE, wstrzymanie_pakietow),
    **dict.fromkeys(dyski_szczegoly.AKCJE, dyski_szczegoly),
    **dict.fromkeys(wyciszenia_alarmow.AKCJE, wyciszenia_alarmow),
    **dict.fromkeys(fail2ban.AKCJE, fail2ban),
    **dict.fromkeys(konta_bezpieczenstwo.AKCJE, konta_bezpieczenstwo),
    **dict.fromkeys(config_akcje.AKCJE, config_akcje),
    **dict.fromkeys(config_wersje.AKCJE, config_wersje),
    # Wydania z panelu (przygotuj, wydaj, cofnij, push main) — tylko na serwerze z projektem.
    **dict.fromkeys(releases_actions.AKCJE, releases_actions),
    # Centrum zleceń agentów (start do kolejki silnika, wstrzymanie, zatrzymanie, przejęcie, wiadomość, wyłącznik awaryjny).
    **dict.fromkeys(orders_actions.AKCJE, orders_actions),
    # Edytor hooków (wyłącznik awaryjny i wznowienie reguły).
    **dict.fromkeys(config_hooks_akcje.AKCJE, config_hooks_akcje),
    # Konta modelu: odsłonięcie, zapis i logowanie OAuth nowego tokenu (po haśle), pomiar kont na żądanie.
    **dict.fromkeys(config_accounts_akcje.AKCJE, config_accounts_akcje),
    # Synchronizacja danaco-config serwer ↔ GitHub ↔ drugi serwer i złożenie miejsc Code CLI.
    **dict.fromkeys(synchronizacja.AKCJE, synchronizacja),
    # Ekran Dostępy: klucze SSH modelu na serwerze źródłowym, zapis modelu ze skutkami w danaco-config (po haśle) i wdrożenie skutków na serwerze.
    **dict.fromkeys(dostepy_akcje.AKCJE, dostepy_akcje),
    **dict.fromkeys(printer_actions.AKCJE, printer_actions),
    # Strona „Terminale”: zamknięcie terminala Diagnostic z listy (po potwierdzeniu, z weryfikacją jednostki).
    **dict.fromkeys(connectivity_terminals.AKCJE, connectivity_terminals),
    # Strona „Git”: zatwierdzanie commitów agentów (commit, scalenie fast-forward, push), cofnięcie, odrzucenie i pobranie zmian.
    **dict.fromkeys(git_actions.AKCJE, git_actions),
    # Nowe akcje napraw (Veeam, zombie, ograniczenie zapisu, sprzątanie dysku i kosza, wdrożenie obszaru konfiguracji) z cofnięciem i weryfikacją skutku.
    **dict.fromkeys(repair_actions.AKCJE, repair_actions),
    # Strona Przywracanie: przywrócenie plików i katalogów z kopii (obok albo na miejsce z koszem, suma kontrolna, hasło przy ryzyku).
    **dict.fromkeys(backup_restore_actions.AKCJE, backup_restore_actions),
    # Kolejka przygotowanych napraw: odrzucenie pozycji, cofnięcie wykonanej naprawy i włącznik przygotowawcy (zatwierdzenie idzie akcją naprawy z `queue_id`).
    **dict.fromkeys(repair_queue_actions.AKCJE, repair_queue_actions),
    # Przełącznik połączenia bezpośredniego z silnikiem (bez bramy API): tylko tu, zawsze z hasłem, tylko na serwerze otwartej strony.
    **dict.fromkeys(api_direct_switch.AKCJE, api_direct_switch),
    # Strona „Chmura”: wysłanie pliku do zasobnika S3 i usunięcie obiektu (usunięcie po ponownym haśle).
    **dict.fromkeys(cloud_actions.AKCJE, cloud_actions),
    # Edycja DNS w Cloudflare (dodanie, zmiana, usunięcie, proxy): zawsze z hasłem, porównaniem przed/po, weryfikacją skutku i historią z cofnięciem.
    **dict.fromkeys(cloud_dns_actions.AKCJE, cloud_dns_actions),
}
SEKRETY: dict[str, Callable[[dict[str, Any], Any], str]] = {
    konta_bezpieczenstwo.USTAW_HASLO: konta_bezpieczenstwo.waliduj_sekret, config_accounts_akcje.SET: config_accounts_akcje.waliduj_sekret,
    config_accounts_akcje.OAUTH_FINISH: config_accounts_akcje.waliduj_kod_logowania,
}
# Akcje, których hasło sprawdza tylko serwer strony: nie przechodzą kanałem podpisanym do drugiego serwera (tam hasła nikt by nie sprawdził).
TYLKO_LOKALNIE = frozenset((*api_direct_switch.LOKALNE, *config_accounts_akcje.LOKALNE, *dostepy_akcje.LOKALNE, *cloud_actions.LOKALNE, *cloud_dns_actions.LOKALNE))
AKCJE = tuple(MODULY)
WALIDATORY: dict[str, Callable[[Any], dict[str, Any]]] = {akcja: partial(modul.waliduj_cel, akcja) for akcja, modul in MODULY.items()}


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    """Czy wykonanie akcji z tym celem wymaga ponownego hasła w zalogowanej sesji (moduł akcji może udostępniać `wymaga_hasla`; domyślnie nie)."""
    funkcja = getattr(MODULY.get(akcja), "wymaga_hasla", None)
    return bool(funkcja and funkcja(ustawienia, akcja, cel))


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    return MODULY[akcja].przygotuj(k, ustawienia, akcja, cel)


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    return MODULY[akcja].wykonaj(k, ustawienia, akcja, cel)
