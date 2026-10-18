"""Czy proces może zmienić właściciela pliku: root albo CAP_CHOWN nadane w jednostce systemd.

Usługa działa na koncie usługi (`danaco-diagnostic-service`) z uprawnieniami z `AmbientCapabilities`, więc sam warunek `geteuid() == 0`
nie mówi, czy proces przekaże plik innemu kontu (np. katalog roboczy asystenta kontu miejsca Code CLI); zbiór efektywny uprawnień
jest czytany z `/proc/self/status` (`CapEff`)."""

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
