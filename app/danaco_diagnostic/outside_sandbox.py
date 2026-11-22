# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Polecenia wykonywane poza sandboxem usługi.

Jednostka usługi ma `ProtectSystem=full`, więc /etc i /usr są dla niej tylko do odczytu, a konta, zapora i grupy
zapisują właśnie tam. Polecenie uruchomione przez `systemd-run` działa w osobnej jednostce menedżera systemd, bez tych
ograniczeń. Opis jednostki jest stały, bo domyślnie systemd opisuje jednostkę całym poleceniem (z nazwą konta czy komentarzem reguły)
i zapisuje go w dzienniku. Wynik zawiera także komunikaty błędów, bo to one tłumaczą właścicielowi odmowę systemu.
"""

from .context import Kontekst

POLECENIE_POZA_SANDBOX = ("systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec", "--setenv=LC_ALL=C", "--description=danaco-diagnostic: zarzadzanie serwerem")
LIMIT_DOMYSLNY_S = 30.0


def uruchom(k: Kontekst, argv: list[str], limit_s: float = LIMIT_DOMYSLNY_S) -> tuple[int, str]:
    """Kod wyjścia i połączone wyjście (stdout oraz stderr) polecenia `argv` uruchomionego poza sandboxem."""
    return k.uruchom(["sh", "-c", 'exec "$@" 2>&1', "sh", *POLECENIE_POZA_SANDBOX, *argv], limit_s)


def ostatni_wiersz(tekst: str, domyslny: str = "brak opisu błędu") -> str:
    """Ostatni niepusty wiersz wyjścia polecenia: zwykle to on podaje przyczynę odmowy."""
    wiersze = [w.strip() for w in tekst.splitlines() if w.strip()]
    return wiersze[-1] if wiersze else domyslny
