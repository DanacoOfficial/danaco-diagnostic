# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Weryfikatory napraw Caddy, procesów i dostępu oraz dodatkowe kontrole planu (wzrost pamięci, odpowiedź agenta kopii) w kolejce napraw.

Kontrakt weryfikatorów: `przeladuj-caddy` (usługa `active`, port 443 odpowiada, alarm zniknął; ustalanie 5 s, termin 60 s), `zakoncz-proces` (numer i czas startu
procesu nie istnieją albo proces jest zombie; 5 s / 30 s), `przywroc-dostep` i `przywroc-klucze-ssh` (ponowny odczyt kluczy, ustawień SSH i tunelu względem wzorca oraz
`sshd -t`; 0 / 30 s). Kontrole dodatkowe (`plan.verify_extra`) dopisują się do wyniku weryfikatora akcji:

* `memory-release` — `MemAvailable` urosło o co najmniej połowę pamięci zwolnionego procesu (`repair_actions_process.memory_release_checks`);
* `veeam-job-list` — po restarcie usługi agent kopii odpowiada na `veeamconfig job list` i zwraca listę zadań.

Moduł tylko odczytuje stan systemu. Importuje go `repair_verification` na końcu, więc rejestry są wypełnione przy każdym użyciu kolejki.
"""

from __future__ import annotations

import socket
from collections.abc import Callable
from typing import Any

from . import repair_actions_process, repair_actions_veeam, caddy_sites
from .access import Dostep
from .context import Kontekst
from .repair_verification import DODATKOWE_KONTROLE, Kontrola, Okno, Przebieg, WynikWeryfikacji, _z_alarmem, weryfikator
from .authentication import BladAkcji

PORT_HTTPS = 443
LIMIT_POLACZENIA_S = 3.0
PRZYWROC_DOSTEP = "przywroc-dostep"
PRZYWROC_KLUCZE = "przywroc-klucze-ssh"


def _tcp_otwarty(adres: str, port: int, limit_s: float) -> bool:
    try:
        with socket.create_connection((adres, port), timeout=limit_s):
            return True
    except OSError:
        return False


# Podmieniane w testach: próba połączenia TCP i fabryka obiektu dostępu.
POLACZENIE_TCP: Callable[[str, int, float], bool] = _tcp_otwarty


def _fabryka_dostepu(k: Any) -> Dostep:
    return Dostep(k.ustawienia, k.wykonawca)


FABRYKA_DOSTEPU: Callable[[Any], Dostep] = _fabryka_dostepu


@weryfikator("przeladuj-caddy", okno=Okno(5.0, 60.0))
def _caddy_przeladowany(k: Kontekst, przebieg: Przebieg) -> WynikWeryfikacji:
    jednostka = caddy_sites._jednostka_caddy(k)  # noqa: SLF001 — ten sam odczyt jednostki, który wykonuje akcja
    stan = jednostka.get("ActiveState") or "?"
    otwarty = POLACZENIE_TCP("127.0.0.1", PORT_HTTPS, LIMIT_POLACZENIA_S)
    kontrole = [
        Kontrola("Usługa Caddy", "active", f"{stan}/{jednostka.get('SubState') or '?'}", stan == "active"),
        Kontrola("Port 443", "odpowiada", "odpowiada" if otwarty else "nie odpowiada", otwarty),
    ]
    return _z_alarmem(k, przebieg, kontrole)


def proces_zakonczony(k: Kontekst, pid: int, start: str) -> tuple[bool, str]:
    """(czy proces zakończył pracę, opis): nie ma go w /proc, numer dostał inny program albo został po nim tylko wpis zombie."""
    stat = repair_actions_process._stat(k, pid)  # noqa: SLF001 — odczyt /proc/<pid>/stat jak w naprawie zombie
    if stat is None:
        return True, "proces nie istnieje"
    if stat["start"] != start:
        return True, "numer należy już do innego programu"
    if stat["stan"] == "Z":
        return True, "zakończony (zombie czeka na odebranie przez proces nadrzędny)"
    return False, f"PID {pid} nadal działa (stan {stat['stan']})"


@weryfikator("zakoncz-proces", okno=Okno(5.0, 30.0))
def _proces_zakonczony(k: Kontekst, przebieg: Przebieg) -> WynikWeryfikacji:
    zakonczony, opis = proces_zakonczony(k, int(przebieg.cel["pid"]), str(przebieg.cel["start"]))
    return _z_alarmem(k, przebieg, [Kontrola("Proces", "nie istnieje", opis, zakonczony)])


@weryfikator(PRZYWROC_DOSTEP, PRZYWROC_KLUCZE, okno=Okno(0.0, 30.0))
def _dostep_zgodny_ze_wzorcem(k: Kontekst, przebieg: Przebieg) -> WynikWeryfikacji:
    dostep = FABRYKA_DOSTEPU(k)
    plan = dostep.plan()
    pola = (("klucze", "Klucze logowania"),) if przebieg.akcja == PRZYWROC_KLUCZE else (("klucze", "Klucze logowania"), ("sshd", "Ustawienia SSH"), ("tunel", "Tunel"))
    kontrole = [Kontrola(etykieta, "zgodne ze wzorcem", "zgodne" if not plan[pole] else f"{len(plan[pole])} różnic: {plan[pole][0]}", not plan[pole]) for pole, etykieta in pola]
    skladnia_ok, blad = dostep._skladnia()  # noqa: SLF001 — ten sam sshd -t, którym akcja sprawdza ustawienia przed zapisem
    kontrole.append(Kontrola("sshd -t", "ustawienia poprawne", "poprawne" if skladnia_ok else str(blad or "błąd składni"), skladnia_ok))
    return _z_alarmem(k, przebieg, kontrole)


# --- kontrole dodatkowe planu ---------------------------------------------------------------------


def _pamiec_zwolniona(k: Kontekst, przebieg: Przebieg, parametry: dict[str, Any]) -> list[Kontrola]:
    return repair_actions_process.memory_release_checks(k, parametry)  # type: ignore[return-value]


def _agent_kopii_odpowiada(k: Kontekst, przebieg: Przebieg, parametry: dict[str, Any]) -> list[Kontrola]:
    try:
        zadania = repair_actions_veeam._jobs(k)  # noqa: SLF001
    except BladAkcji as blad:
        return [Kontrola("Agent kopii Veeam", "veeamconfig job list zwraca listę zadań", str(blad.komunikat)[:160], False)]
    return [Kontrola("Agent kopii Veeam", "veeamconfig job list zwraca listę zadań", f"{len(zadania)} zadań" if zadania else "pusta lista", bool(zadania))]


DODATKOWE_KONTROLE["memory-release"] = _pamiec_zwolniona
DODATKOWE_KONTROLE["veeam-job-list"] = _agent_kopii_odpowiada
