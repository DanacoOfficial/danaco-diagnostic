# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Sprawdzenie jednej strony albo usługi na żądanie (odczyt `strona-sprawdzenie`, przycisk „Sprawdź teraz” w szczegółach celu).

Cel jest brany z ostatniego stanu tego serwera (`strony.cele`: cele własne i drugiego serwera), więc sprawdzić można tylko to, co
serwer i tak sprawdza w cyklu. Sprawdzenie idzie tą samą sondą co cykl (`strony_sondy`), ale jednorazowo i bez powtórek: nie zmienia
historii dostępności, liczników potwierdzeń ani alarmów — wynik trafia tylko do odpowiedzi.
"""

import json
from typing import Any

from . import pages as strony, page_probes as strony_sondy
from .public_dns import Resolwer
from .context import Kontekst, iso
from .page_targets import Cel
from .settings import Ustawienia
from .authentication import BladAkcji

# Ten sam plik, który zapisuje usługa (`usluga.NAZWA_PLIKU_STANU`); import modułu usługi zamknąłby cykl importów.
NAZWA_PLIKU_STANU = "stan.json"
MAKS_DLUGOSC_ID = 300


def _cele_z_ostatniego_stanu(ustawienia: Ustawienia) -> dict[str, Cel]:
    try:
        stan = json.loads((ustawienia.katalog_stanu / NAZWA_PLIKU_STANU).read_text(encoding="utf-8"))
    except (OSError, ValueError) as blad:
        raise BladAkcji("blad-wykonania", f"Serwer {ustawienia.serwer} nie ma jeszcze stanu ze sprawdzaniem stron. Spróbuj za chwilę.") from blad
    sekcja = stan.get("strony") if isinstance(stan, dict) else None
    if not isinstance(sekcja, dict) or sekcja.get("dostepne") is False:
        raise BladAkcji("cel-niedozwolony", f"Serwer {ustawienia.serwer} jeszcze nie sprawdza stron. Spróbuj za chwilę.")
    return {c.id: c for x in sekcja.get("cele", []) if (c := Cel.z_slownika(x)) is not None}


def sprawdz_teraz(k: Kontekst, parametry: dict[str, Any] | None = None) -> dict[str, Any]:
    ustawienia = k.ustawienia
    if not ustawienia.strony.wlaczone:
        raise BladAkcji("cel-niedozwolony", f"Sprawdzanie stron i usług jest wyłączone w ustawieniach serwera {ustawienia.serwer}.")
    id_celu = parametry.get("id") if isinstance(parametry, dict) else None
    if not isinstance(id_celu, str) or not id_celu or len(id_celu) > MAKS_DLUGOSC_ID or set(parametry) != {"id"}:
        raise BladAkcji("zle-zadanie", "Brakuje identyfikatora strony albo usługi.")
    cel = _cele_z_ostatniego_stanu(ustawienia).get(id_celu)
    if cel is None:
        raise BladAkcji("cel-niedozwolony", f"Serwer {ustawienia.serwer} nie sprawdza tej strony ani usługi. Mogła zniknąć z konfiguracji; odśwież widok.")
    teraz = k.teraz_unix()
    wynik = strony_sondy.sprawdz(cel, Resolwer(ustawienia.strony.resolwery), ustawienia.strony, strony.nazwa_ehlo(ustawienia))
    ocena = strony_sondy.ocen(cel, wynik, ustawienia.strony)
    return {
        "id": cel.id, "sprawdzajacy": ustawienia.serwer, "droga": "lokalnie" if cel.serwer == ustawienia.serwer else "zewnatrz",
        "stan": ocena.stan, "powody": ocena.powody, "kod": wynik.kod, "czas_ms": wynik.czas_ms, "certyfikat_dni": wynik.certyfikat_dni,
        "certyfikat_do": wynik.certyfikat_do, "dns_zgodny": wynik.dns_zgodny, "dns_adresy": wynik.dns_adresy, "sprawdzono": iso(teraz),
        "co_ile_s": ustawienia.strony.co_ile_s,
    }
