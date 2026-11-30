# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Odczyty obszarów zarządzania serwerem pobierane na żądanie (konta, zapora, dziennik, kontenery, witryny, dyski, procesy, sesje Claude,
sprawdzenie ustawień Caddy, sprawdzenie strony na żądanie historia minionych alarmów i raport miejsc Code CLI).

Ciężkie dane nie wchodzą do stanu serwera: strona prosi o nie osobnym zapytaniem. Na tym serwerze odczyt idzie w procesie
usługi, na pozostałych przez SSH poleceniem `danaco-diagnostic zarzadzanie-odczyt` (ten sam kod, wynik JSON).
"""

import json
import shlex
import subprocess
from collections.abc import Callable
from typing import Any

from . import connectivity_terminals, connectivity_tunnel, git_api, login_history, repair_actions, sessions
from . import activity_log, model_agents as agenci_modelu, updates as aktualizacje, config_installed_hooks as config_hooki_zainstalowane, config_mcp, config_report as config_raport, config_resources as config_zasoby, disk_details as dyski_szczegoly, system_log as dziennik_systemowy, alert_history as historia_alarmow, server_accounts as konta_serwera, containers_actions as kontenery_akcje, backups as kopie, process_list as procesy_lista, projects, repositories, danaco_code_cli_sessions, on_demand_pages as strony_na_zadanie, synchronization as synchronizacja, github_tokens as tokeny_github, caddy_sites as witryny_caddy, firewall as zapora
from .context import SRODOWISKO_POLECEN, BladZrodla, Kontekst
from .neighbors import ssh_do
from .settings import Ustawienia
from .authentication import BladAkcji
from .task_details import NAKLADKA, _odmowa

ODCZYTY: dict[str, Callable[[Kontekst, dict[str, Any] | None], dict[str, Any]]] = {
    "konta": konta_serwera.odczytaj,
    "zapora": zapora.odczytaj,
    "dziennik": dziennik_systemowy.odczytaj,
    "kontener-dziennik": kontenery_akcje.odczytaj_dziennik,
    "witryny": witryny_caddy.odczytaj,
    "montowania": dyski_szczegoly.odczytaj_montowania,
    "pomiar-start": dyski_szczegoly.rozpocznij_pomiar,
    "pomiar-wynik": dyski_szczegoly.odczytaj_wynik_pomiaru,
    "sesje-claude": danaco_code_cli_sessions.odczytaj_liste,
    "sesja-opis": danaco_code_cli_sessions.odczytaj_opis,
    "sesja-przebieg": danaco_code_cli_sessions.odczytaj_przebieg,
    "agenci-modelu": agenci_modelu.odczytaj,
    witryny_caddy.CADDY_SPRAWDZENIE: witryny_caddy.sprawdz_ustawienia,
    "strona-sprawdzenie": strony_na_zadanie.sprawdz_teraz,
    "kopie-sesje": kopie.odczytaj_sesje,
    "kopie-sesja-dziennik": kopie.odczytaj_dziennik_sesji,
    "aktualizacje-historia": aktualizacje.odczytaj_historie,
    "procesy-lista": procesy_lista.odczytaj,
    "procesy-zywe": procesy_lista.odczytaj_zywe,
    "kontenery-montowania": kontenery_akcje.odczytaj_montowania,
    "alarmy-historia": historia_alarmow.odczytaj,
    "config-raport": config_raport.odczytaj,
    "config-programy": config_mcp.odczytaj_programy,
    "config-publikacja": lambda k, _parametry: config_zasoby.stan_publikacji(k.ustawienia),
    "config-hooki-statystyki": config_hooki_zainstalowane.statystyki,
    "tokeny-github": tokeny_github.odczytaj,
    synchronizacja.ODCZYT: synchronizacja.odczytaj,
    # Strony „Projekty” i „Repozytoria”: tylko odczyt projektów serwera i jego lokalnych klonów git.
    "projekty-lista": projects.read_list,
    "projekt-szczegoly": projects.read_detail,
    "repozytoria-lokalne": repositories.read_clones,
    activity_log.NAZWA_ODCZYTU: activity_log.odczytaj,
    connectivity_tunnel.ODCZYT: connectivity_tunnel.odczytaj,
    connectivity_terminals.ODCZYT: connectivity_terminals.odczytaj,
    login_history.ODCZYT: login_history.odczytaj,
    **git_api.ODCZYTY,
    # Strona „Sesje”: podagenci i koszt sesji tego serwera oraz ostatnie kroki sesji (same metadane).
    sessions.ODCZYT_DODATKI: sessions.odczytaj_dodatki,
    sessions.ODCZYT_KROKI: sessions.odczytaj_kroki,
    # Wybór celu napraw przy braku pamięci i przy przeciążeniu dysku (tylko odczyt).
    **repair_actions.ODCZYTY,
}
LIMIT_ZDALNY_S = 90.0
ARGUMENT_PARAMETROW = "-"


def odczytaj(k: Kontekst, nazwa: Any, parametry: Any) -> dict[str, Any]:
    if not isinstance(nazwa, str) or nazwa not in ODCZYTY:
        raise BladAkcji("zle-zadanie", "Nieznany odczyt.")
    if parametry is not None and not isinstance(parametry, dict):
        raise BladAkcji("zle-zadanie", "Parametry odczytu muszą być obiektem JSON.")
    try:
        return ODCZYTY[nazwa](k, parametry)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", str(blad)) from blad


class OdczytySerwerow:
    def __init__(self, ustawienia: Callable[[], Ustawienia], uruchom: Callable[..., subprocess.CompletedProcess[bytes]] = subprocess.run) -> None:
        self._ustawienia = ustawienia
        self._uruchom = uruchom
        self.program_zdalny: list[str] = [NAKLADKA]

    def odczytaj(self, serwer: Any, nazwa: Any, parametry: Any) -> dict[str, Any]:
        ustawienia = self._ustawienia()
        if serwer == ustawienia.serwer:
            return odczytaj(Kontekst(ustawienia), nazwa, parametry)
        sasiad = ustawienia.sasiad(serwer) if isinstance(serwer, str) else None
        if sasiad is None or not sasiad.ssh or sasiad.wylaczony:
            raise BladAkcji("serwer-nieznany", f"Serwera {serwer} nie ma na liście albo jest wyłączony.")
        if not isinstance(nazwa, str) or nazwa not in ODCZYTY:
            raise BladAkcji("zle-zadanie", "Nieznany odczyt.")
        # Parametry (szukany tekst, nazwa kontenera) idą na standardowe wejście: argumenty trafiłyby do dziennika sudo i na listę procesów.
        zlecenie = json.dumps({"odczyt": nazwa, "parametry": parametry}, ensure_ascii=False).encode("utf-8") + b"\n"
        polecenie = ssh_do(sasiad, "sudo -n " + shlex.join([*self.program_zdalny, "zarzadzanie-odczyt", ARGUMENT_PARAMETROW]))
        try:
            wynik = self._uruchom(polecenie, capture_output=True, timeout=LIMIT_ZDALNY_S, env=SRODOWISKO_POLECEN, input=zlecenie, check=False)
        except subprocess.TimeoutExpired as blad:
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} nie odpowiedział na czas.") from blad
        except OSError as blad:
            raise BladAkcji("serwer-niedostepny", f"Nie udało się połączyć z serwerem {serwer} przez SSH.") from blad
        if wynik.returncode != 0:
            raise _odmowa(wynik.returncode, wynik.stderr, serwer)
        try:
            dane = json.loads(wynik.stdout)
        except ValueError as blad:
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} zwrócił niepoprawną odpowiedź.") from blad
        if not isinstance(dane, dict):
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} zwrócił niepoprawną odpowiedź.")
        return dane

