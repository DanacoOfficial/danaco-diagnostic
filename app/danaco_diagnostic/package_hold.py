# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wstrzymanie pakietów systemu (`apt-mark hold` i `apt-mark unhold`): wstrzymany pakiet nie jest aktualizowany, także przez
automatyczne aktualizacje, dopóki wstrzymanie nie zostanie zdjęte.

Stan pakietu czytam z bazy dpkg (`dpkg-query`, pierwszy znak `db:Status-Abbrev` to `h` dla wstrzymanego), a zmianę wykonuje
`apt-mark` poza sandboxem usługi, bo zapisuje w `/var/lib/dpkg`. Zmiana jest odmawiana, gdy trwa instalacja albo inny program
trzyma blokadę apt.
"""

import re
import threading
from typing import Any

from . import updates as aktualizacje, outside_sandbox as poza_sandbox
from .context import BladZrodla, Kontekst
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

WSTRZYMAJ = "wstrzymaj-pakiet"
ZDEJMIJ = "zdejmij-wstrzymanie-pakietu"
AKCJE = (WSTRZYMAJ, ZDEJMIJ)
WZOR_NAZWY_PAKIETU = re.compile(r"^[a-z0-9][a-z0-9+.-]{1,100}$")
LIMIT_ODCZYTU_S = 10.0
LIMIT_ZMIANY_S = 60.0
_BLOKADA_ZMIAN = threading.Lock()


def waliduj_cel(_: str, cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"pakiet"}:
        raise BladAkcji("zle-zadanie", "Pakiet trzeba wskazać nazwą (pakiet).")
    if not isinstance(cel["pakiet"], str) or not WZOR_NAZWY_PAKIETU.fullmatch(cel["pakiet"]):
        raise BladAkcji("zle-zadanie", "Nazwa pakietu jest niepoprawna.")
    return {"pakiet": cel["pakiet"]}


def _stan_pakietu(k: Kontekst, nazwa: str) -> dict[str, Any]:
    """`zainstalowany`, `wstrzymany` i `wersja` pakietu według bazy dpkg; pakiet nieznany bazie to pakiet niezainstalowany."""
    kod, tekst = k.uruchom(["dpkg-query", "-W", "-f", "${db:Status-Abbrev}|${Version}\n", nazwa], LIMIT_ODCZYTU_S)
    wiersze = [w.split("|", 1) for w in tekst.splitlines() if "|" in w] if kod == 0 else []
    zainstalowane = [(skrot, wersja) for skrot, wersja in wiersze if len(skrot) >= 2 and skrot[1] == "i"]
    return {
        "zainstalowany": bool(zainstalowane), "wstrzymany": any(skrot[0] == "h" for skrot, _ in zainstalowane),
        "wersja": zainstalowane[0][1].strip() if zainstalowane else None,
    }


def _sprawdz_mozliwosc(k: Kontekst, akcja: str, nazwa: str) -> dict[str, Any]:
    try:
        aktualizacje.sprawdz_czy_mozna_zaczac(k)
    except BladZrodla as blad:
        raise BladAkcji("cel-niedozwolony", str(blad)) from blad
    stan = _stan_pakietu(k, nazwa)
    if not stan["zainstalowany"]:
        raise BladAkcji("cel-zmienil-sie", f"Pakiet {nazwa} nie jest zainstalowany na tym serwerze. Odśwież stronę.")
    if akcja == WSTRZYMAJ and stan["wstrzymany"]:
        raise BladAkcji("cel-niedozwolony", f"Pakiet {nazwa} jest już wstrzymany.")
    if akcja == ZDEJMIJ and not stan["wstrzymany"]:
        raise BladAkcji("cel-niedozwolony", f"Pakiet {nazwa} nie jest wstrzymany.")
    return stan


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    nazwa = cel["pakiet"]
    stan = _sprawdz_mozliwosc(k, akcja, nazwa)
    serwer = ustawienia.serwer
    fakty = [("Pakiet", nazwa), ("Zainstalowana wersja", stan["wersja"] or "nieznana")]
    if akcja == WSTRZYMAJ:
        return OpisAkcji(
            f"Wstrzymać aktualizacje pakietu {nazwa} na serwerze {serwer}?",
            ["Pakiet zostanie w obecnej wersji: nie zaktualizuje go ani instalacja z tej strony, ani automatyczne aktualizacje.",
             "Wstrzymanie obejmuje także poprawki bezpieczeństwa tego pakietu."],
            "srednie", "pakiet przestaje dostawać poprawki, także bezpieczeństwa, dopóki wstrzymanie nie zostanie zdjęte.", "tak",
            "Przycisk „Zdejmij wstrzymanie” przy tym pakiecie przywraca aktualizacje.", fakty,
        )
    return OpisAkcji(
        f"Zdjąć wstrzymanie pakietu {nazwa} na serwerze {serwer}?",
        ["Pakiet znów będzie aktualizowany: przy najbliższej instalacji z tej strony albo w nocnych automatycznych aktualizacjach.",
         "Nowa wersja może zmienić działanie programów, które z niej korzystają."],
        "srednie", "po aktualizacji pakiet może zachowywać się inaczej niż dotąd.", "tak",
        "Przycisk „Wstrzymaj” przy tym pakiecie wstrzymuje go ponownie, ale nie cofa już zainstalowanej aktualizacji.", fakty,
    )


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    nazwa = cel["pakiet"]
    with _BLOKADA_ZMIAN:
        _sprawdz_mozliwosc(k, akcja, nazwa)
        polecenie = "hold" if akcja == WSTRZYMAJ else "unhold"
        kod, tekst = poza_sandbox.uruchom(k, ["apt-mark", polecenie, nazwa], LIMIT_ZMIANY_S)
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Nie udało się zmienić wstrzymania pakietu {nazwa}. System odpowiedział: {poza_sandbox.ostatni_wiersz(tekst)}")
        if _stan_pakietu(k, nazwa)["wstrzymany"] != (akcja == WSTRZYMAJ):
            raise BladAkcji("blad-wykonania", f"System przyjął polecenie, ale stan wstrzymania pakietu {nazwa} się nie zmienił.")
    if akcja == WSTRZYMAJ:
        return {"komunikat": f"Pakiet {nazwa} został wstrzymany. Nie będzie aktualizowany, dopóki nie zdejmiesz wstrzymania.", "szczegoly": {"pakiet": nazwa, "wstrzymany": True}}
    return {"komunikat": f"Wstrzymanie pakietu {nazwa} zostało zdjęte. Pakiet znów będzie aktualizowany.", "szczegoly": {"pakiet": nazwa, "wstrzymany": False}}
