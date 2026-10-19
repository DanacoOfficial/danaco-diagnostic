"""Wejście `python3 -m danaco_diagnostic`: polecenia programu leżą w pakiecie `polecenia` (lista i argumenty podpoleceń są zamrożone w
`testy/kontraktowe/kontrakt/podpolecenia.json`)."""

import sys

from .polecenia import KOD_BLEDU_USTAWIEN, POLECENIA, main, zbuduj_parser
from .polecenia.dostep_komputera import wykonaj as polecenie_dostep_komputera
from .polecenia.pliki import wykonaj as polecenie_pliki
from .polecenia.wejscie import parametry_z_wejscia as _parametry_z_wejscia
from .polecenia.zadania_szczegoly import wykonaj as polecenie_zadania_szczegoly
from .polecenia.zarzadzanie_odczyt import wykonaj as polecenie_zarzadzanie_odczyt

# Zgodność do fali 3: testy innych pakietów sięgają po te nazwy przez `danaco_diagnostic.__main__`.
__all__ = [
    "KOD_BLEDU_USTAWIEN", "POLECENIA", "_parametry_z_wejscia", "main", "polecenie_dostep_komputera", "polecenie_pliki", "polecenie_zadania_szczegoly",
    "polecenie_zarzadzanie_odczyt", "zbuduj_parser",
]

if __name__ == "__main__":
    sys.exit(main())
