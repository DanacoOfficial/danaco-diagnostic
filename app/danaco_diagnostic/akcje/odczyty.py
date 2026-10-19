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

from ..domeny.konfiguracja_code_cli import synchronizacja
from ..domeny.konfiguracja_code_cli.hooki import zainstalowane as config_hooki_zainstalowane
from ..domeny.konfiguracja_code_cli.uruchomienia import raport as config_raport
from ..domeny.konfiguracja_code_cli.zasoby import mcp as config_mcp
from ..domeny.konfiguracja_code_cli.zasoby import potok as config_zasoby
from ..domeny.serwery.sasiedzi import ssh_do
from ..domeny.strony import na_zadanie as strony_na_zadanie
from ..domeny.zarzadzanie import (
    dyski_szczegoly, dziennik_systemowy, konta_serwera, kontenery_akcje, procesy_lista, tokeny_github, witryny_caddy, zapora,
)
from ..domeny.zarzadzanie import sesje_code_cli as danaco_code_cli_sessions
from ..domeny.zarzadzanie.zadania_szczegoly import NAKLADKA, odmowa
from ..rdzen.kontekst import SRODOWISKO_POLECEN, BladZrodla, Kontekst
from ..ustawienia import Ustawienia
from ..uwierzytelnianie import BladAkcji
from ..zbieracze import aktualizacje, historia_alarmow, kopie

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
            raise odmowa(wynik.returncode, wynik.stderr, serwer)
        try:
            dane = json.loads(wynik.stdout)
        except ValueError as blad:
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} zwrócił niepoprawną odpowiedź.") from blad
        if not isinstance(dane, dict):
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} zwrócił niepoprawną odpowiedź.")
        return dane

