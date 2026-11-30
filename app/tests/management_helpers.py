# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wspólne pomoce testów obszarów zarządzania: rozpakowanie poleceń uruchamianych poza sandboxem i podstawa z mockiem systemu."""

from danaco_diagnostic.outside_sandbox import POLECENIE_POZA_SANDBOX

from .test_actions import PodstawaAkcji


def polecenie_wewnetrzne(argv: list[str]) -> list[str]:
    """Polecenie właściwe, bez opakowania w `sh -c` i `systemd-run` z `poza_sandbox.uruchom`."""
    if argv[:3] == ["sh", "-c", 'exec "$@" 2>&1'] and tuple(argv[4:4 + len(POLECENIE_POZA_SANDBOX)]) == POLECENIE_POZA_SANDBOX:
        return argv[4 + len(POLECENIE_POZA_SANDBOX):]
    return argv


class PodstawaZarzadzania(PodstawaAkcji):
    """Akcje z mockiem systemu: podklasa implementuje `symuluj` dla poleceń poza sandboxem i dla pozostałych poleceń."""

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        wynik = self.symuluj(polecenie_wewnetrzne(argv))
        if wynik is None:
            return super().wykonawca(argv, czas_s)
        self.polecenia.append(argv)
        return wynik

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        return None

    def wewnetrzne(self) -> list[list[str]]:
        return [polecenie_wewnetrzne(a) for a in self.polecenia]
