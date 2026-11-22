# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Uprawnienia procesu usługi: root albo konto usługi (`danaco-diagnostic-service`) z uprawnieniami nadanymi w jednostce systemd (AmbientCapabilities).

Usługa przestała działać jako root (konto usługi z CAP_CHOWN, CAP_DAC_OVERRIDE…), więc warunek „root” (`geteuid() == 0`) nie mówi już, czy proces
może przekazać plik innemu kontu. Bez tego katalog roboczy asystenta zostawał własnością konta usługi (0750), a proces asystenta na koncie miejsca
kończył się kodem 200 (CHDIR: „jednostka nie weszła do katalogu roboczego”) — rozmowa tekstowa i głosowa nie działały."""

import os

CAP_CHOWN = 0
SCIEZKA_STATUSU = "/proc/self/status"


def ma_uprawnienie(numer: int, sciezka_statusu: str = SCIEZKA_STATUSU) -> bool:
    """Czy proces ma w zbiorze efektywnym uprawnienie o numerze `numer` (root ma wszystkie)."""
    if os.geteuid() == 0:
        return True
    try:
        with open(sciezka_statusu, encoding="ascii") as plik:
            for wiersz in plik:
                if wiersz.startswith("CapEff:"):
                    return bool(int(wiersz.split()[1], 16) >> numer & 1)
    except (OSError, ValueError, IndexError):
        return False
    return False


def moze_zmieniac_wlasciciela(sciezka_statusu: str = SCIEZKA_STATUSU) -> bool:
    """Czy proces może zmienić właściciela pliku na inne konto (root albo CAP_CHOWN)."""
    return ma_uprawnienie(CAP_CHOWN, sciezka_statusu)
