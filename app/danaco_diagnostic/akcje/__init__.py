"""Warstwa 5: zamknięta lista akcji naprawczych — token, walidacja celu, hasło, wykonanie lokalne albo na innym serwerze Danaco i wpis w dzienniku.

Pakiet jest fasadą: `usluga`, `polecenia`, trasy HTTP i testy importują stąd `Akcje` oraz listy akcji (`AKCJE`, `AKCJE_ODCZYTU`,
`AKCJE_JEDNOCZESNE_POJEDYNCZO`, `WALIDATORY_CELU`, `SEKRETY`, `TYLKO_LOKALNIE`), tak jak przed podziałem dawnego modułu `akcje.py`. Pod spodem:
`wykonanie` (klasa `Akcje`), `rejestr` (moduły akcji domen i listy z nich złożone), `cele`, `zdalnie`, `odczyty` i `historia_napraw`.
"""

import time  # noqa: F401 — `mock.patch("danaco_diagnostic.akcje.time.sleep")` w testach podmienia funkcję w module `time`

from ..rdzen.dziennik import dziennik  # noqa: F401 — punkt podmiany dziennika akcji w testach: `wykonanie` czyta go z tego pakietu przy każdym wpisie
from ..zbieracze import kontenery, maszyny  # noqa: F401 — testy innych pakietów podmieniają `danaco_diagnostic.akcje.kontenery.zbierz` i `….maszyny.zbierz`
from .cele import opis_z_pol as _opis_przygotowania  # noqa: F401 — dawna nazwa; pomoce testów innych pakietów wołają `akcje._opis_przygotowania(*opis)`
from .rejestr import AKCJE, AKCJE_JEDNOCZESNE_POJEDYNCZO, AKCJE_ODCZYTU, SEKRETY, TYLKO_LOKALNIE, WALIDATORY_CELU
from .wykonanie import Akcje

__all__ = ["AKCJE", "AKCJE_JEDNOCZESNE_POJEDYNCZO", "AKCJE_ODCZYTU", "Akcje", "SEKRETY", "TYLKO_LOKALNIE", "WALIDATORY_CELU"]
