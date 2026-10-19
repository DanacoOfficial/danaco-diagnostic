"""Wejście `python3 -m danaco_diagnostic`: polecenia programu leżą w pakiecie `polecenia` (lista i argumenty podpoleceń są zamrożone w
`testy/kontraktowe/kontrakt/podpolecenia.json`)."""

import sys

from .polecenia import (
    KOD_BLEDU_USTAWIEN,
    POLECENIA,
    _parametry_z_wejscia,
    main,
    polecenie_dostep_komputera,
    polecenie_pliki,
    polecenie_zadania_szczegoly,
    zbuduj_parser,
)

# Zgodność do fali 3: testy innych pakietów sięgają po te nazwy przez `danaco_diagnostic.__main__`.
__all__ = [
    "KOD_BLEDU_USTAWIEN", "POLECENIA", "_parametry_z_wejscia", "main", "polecenie_dostep_komputera", "polecenie_pliki", "polecenie_zadania_szczegoly",
    "zbuduj_parser",
]

if __name__ == "__main__":
    sys.exit(main())
