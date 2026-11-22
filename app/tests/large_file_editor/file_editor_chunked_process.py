# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Proces operacji trybu porcjowego edytora plików bez ustawień usługi — do testów i pomiarów pamięci.

Działa jak `danaco-diagnostic pliki <operacja> -` (parametry JSON w pierwszym wierszu wejścia, dalsze bajty to dane operacji, wynik JSON na stdout, odmowa jako JSON
na stderr i kod 2), ale zasady kosza bierze ze zmiennych środowiska:

- `DANACO_PROBA_KOSZ` — katalog głównego kosza (wymagany);
- `DANACO_PROBA_NAKLADKA` — nakładka rm kosza (bez niej serwer nie ma kosza);
- `DANACO_PROBA_PAMIEC` — plik, do którego proces dopisuje wiersz JSON z szczytowym zużyciem pamięci (`ru_maxrss`, KiB) po zakończeniu operacji.

Użycie: `python3 file_editor_chunked_process.py <operacja>`.
"""

import json
import os
import resource
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from danaco_diagnostic import explorer, file_editor_chunked  # noqa: E402

MAKS_PARAMETROW_B = 4 * 1024 * 1024


def main() -> int:
    operacja = sys.argv[1]
    nakladka = os.environ.get("DANACO_PROBA_NAKLADKA")
    zasady = explorer.ZasadyKosza(Path(nakladka) if nakladka else None)
    kosz = Path(os.environ["DANACO_PROBA_KOSZ"])
    wykonawca = file_editor_chunked.wykonawca(explorer.wykonaj, kosz)
    kod = explorer.main(operacja, sys.stdin.buffer.readline(MAKS_PARAMETROW_B).decode("utf-8", errors="replace"), zasady, wykonawca)
    plik_pamieci = os.environ.get("DANACO_PROBA_PAMIEC")
    if plik_pamieci:
        with open(plik_pamieci, "a", encoding="utf-8") as plik:
            plik.write(json.dumps({"operacja": operacja, "kod": kod, "szczyt_pamieci_kib": szczyt_pamieci_kib()}) + "\n")
    return kod


def szczyt_pamieci_kib() -> int:
    """Szczyt zużycia pamięci tego procesu [KiB]: VmHWM z /proc/self/status. `ru_maxrss` procesu potomnego zawyżałby wynik o pamięć rodzica z chwili `fork`
    (jądro dolicza do niego szczyt odziedziczonej przestrzeni adresowej), więc służy tylko jako zapas."""
    try:
        for linia in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
            if linia.startswith("VmHWM:"):
                return int(linia.split()[1])
    except OSError:
        pass
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


if __name__ == "__main__":
    sys.exit(main())
