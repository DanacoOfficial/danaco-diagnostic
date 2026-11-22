# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pełna lista procesów na żądanie: wyszukiwanie po nazwie, koncie i poleceniu.

Stan serwera niesie tylko procesy wymagające uwagi i największe, bo kilkaset wierszy co 10 sekund byłoby zbyt ciężkie.
Strona prosi o pełną listę osobnym odczytem `procesy-lista`; na innym serwerze odczyt idzie przez `zarzadzanie-odczyt`.
Wiersze mają ten sam kształt co procesy w stanie (w tym ocenę możliwości zakończenia), więc „Zakończ” działa jak dotąd.
"""

from typing import Any

from . import containers as kontenery, processes as procesy, session_processes as sesje
from .context import Kontekst, iso
from .cleanup import oczysc_polecenie
from .processes import Proces
from .authentication import BladAkcji

DOMYSLNY_LIMIT = 300
MAKS_LIMIT = 500
MAKS_DLUGOSC_SZUKANIA = 100


def _szukany_tekst(wartosc: Any) -> str:
    if wartosc is None:
        return ""
    if not isinstance(wartosc, str) or len(wartosc) > MAKS_DLUGOSC_SZUKANIA or not wartosc.isprintable():
        raise BladAkcji("zle-zadanie", f"Szukany tekst musi mieć najwyżej {MAKS_DLUGOSC_SZUKANIA} znaków i nie może zawierać znaków sterujących.")
    return " ".join(wartosc.split())


def _flaga(wartosc: Any, nazwa: str) -> bool:
    if wartosc is None:
        return False
    if not isinstance(wartosc, bool):
        raise BladAkcji("zle-zadanie", f"Pole {nazwa} musi mieć wartość prawda albo fałsz.")
    return wartosc


def _limit(wartosc: Any) -> int:
    if wartosc is None:
        return DOMYSLNY_LIMIT
    if isinstance(wartosc, bool) or not isinstance(wartosc, int) or not 1 <= wartosc <= MAKS_LIMIT:
        raise BladAkcji("zle-zadanie", f"Liczba wierszy musi być od 1 do {MAKS_LIMIT}.")
    return wartosc


def _polecenie_do_szukania(p: Proces) -> str:
    """Polecenie tak, jak widzi je strona: zasłonięte sekrety nie mogą wyjść przez szukanie."""
    return oczysc_polecenie(p.argv, procesy.MAKS_POLECENIE_PELNE) if p.argv else p.polecenie


def _pasuje(p: Proces, slowa: list[str]) -> bool:
    if not slowa:
        return True
    tekst = f"{p.nazwa} {p.uzytkownik} {_polecenie_do_szukania(p)} {p.pid}".casefold()
    return all(slowo in tekst for slowo in slowa)


def _wiersz(k: Kontekst, p: Proces, po_pid: dict[int, Proces]) -> dict[str, Any]:
    wiersz = procesy.do_slownika(k, p, po_pid)
    if wiersz["polecenie_pelne"] == wiersz["polecenie"]:
        del wiersz["polecenie_pelne"]
    wiersz["jadro"] = p.jadro
    return wiersz


def odczytaj_zywe(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Numer i czas startu każdego procesu, który żyje w chwili odczytu. Stan serwera bywa starszy o ponad minutę (na drugim serwerze to migawka),
    więc strona porównuje z tym odczytem swoje listy i usuwa procesy, które już się zakończyły, zanim właściciel kliknie „Zakończ”."""
    try:
        tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
    except OSError as blad:
        raise BladAkcji("blad-wykonania", "Nie udało się odczytać listy procesów z systemu.") from blad
    return {"zywe": [[x.pid, x.start] for x in tabela], "pobrano": iso(k.teraz_unix())}


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Procesy pasujące do wszystkich słów z `szukaj` (nazwa, konto, polecenie albo PID), od największego zużycia pamięci.

    `jadro` dołącza wątki jądra, `limit` ogranicza liczbę wierszy (do `MAKS_LIMIT`); odpowiedź mówi, ile procesów pasuje i ile pokazano.
    """
    p = parametry or {}
    szukane = _szukany_tekst(p.get("szukaj"))
    z_jadrem = _flaga(p.get("jadro"), "jadro")
    limit = _limit(p.get("limit"))
    sesje.podlacz(k)
    kontenery.zbierz(k)
    try:
        tabela = procesy.odczytaj_tabele(k)
    except OSError as blad:
        raise BladAkcji("blad-wykonania", "Nie udało się odczytać listy procesów z systemu.") from blad
    po_pid = {x.pid: x for x in tabela}
    procesy.klasyfikuj_podstawowo(k, tabela, po_pid)
    widoczne = [x for x in tabela if z_jadrem or not x.jadro]
    slowa = szukane.casefold().split()
    pasujace = sorted((x for x in widoczne if _pasuje(x, slowa)), key=lambda x: (-(x.pss_b + x.swap_b), x.pid))
    wybrane = pasujace[:limit]
    return {
        "szukaj": szukane, "jadro": z_jadrem, "razem": len(widoczne), "pasuje": len(pasujace), "pokazano": len(wybrane),
        "ucieto": len(pasujace) > len(wybrane), "procesy": [_wiersz(k, x, po_pid) for x in wybrane], "pobrano": iso(k.teraz_unix()),
    }
