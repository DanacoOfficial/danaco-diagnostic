# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Historia napraw z dziennika akcji: wybór wpisów napraw, filtr po akcji, serwerze i wyniku oraz łączenie serii operacji kosza.

Naprawą jest wykonanie akcji (`zdarzenie: wykonanie`) albo odrzucone hasło przy akcji; przygotowania, logowania i inne zdarzenia
nie trafiają do historii. Naprawa zatwierdzona z kolejki napraw ma w dzienniku kilka zdarzeń z tym samym polem `kolejka` (zatwierdzenie, wykonanie,
weryfikacja, cofnięcie); historia pokazuje je jako jeden wiersz z polem `przebieg` (kolumna „Weryfikacja” i filtr „Pochodzi z kolejki”). Przywracanie i usuwanie z kosza strona wysyła paczkami, a starsze wersje usługi zapisywały każdy element
osobno, więc kolejne wpisy tej samej operacji kosza (ten sam serwer i źródło, przerwy do `PRZERWA_SERII_S`) są pokazywane jako
jeden wpis z listą elementów (w odpowiedzi do `MAKS_ELEMENTOW_W_ODPOWIEDZI`, bez ścieżki wewnątrz kosza). Plik dziennika się nie zmienia: połączenie jest liczone przy każdym odczycie.
"""

from datetime import datetime, timezone
from typing import Any

AKCJE_SERII = frozenset({"kosz-usun", "kosz-przywroc"})
PRZERWA_SERII_S = 120
MAKS_PRZEGLADANYCH_WPISOW = 50_000
MAKS_ELEMENTOW_W_ODPOWIEDZI = 50
POLA_ELEMENTU = ("zrodlo", "do", "wynik", "komunikat")
DOMYSLNY_LIMIT = 300
MAKS_LIMIT = 1000
WYNIKI = ("ok", "nieudane", "czesciowo")


ZDARZENIA_PRZEBIEGU = ("naprawa-zatwierdzona", "weryfikacja", "cofniecie")
MAKS_KONTROLI_W_WIERSZU = 8


def jest_naprawa(wpis: Any) -> bool:
    """Wykonanie akcji, odrzucone hasło przy akcji oraz zdarzenia przebiegu naprawy z kolejki (zatwierdzenie, weryfikacja, cofnięcie);
    przygotowania, wycofania i pozostałe zdarzenia nie są naprawami."""
    if not isinstance(wpis, dict):
        return False
    return wpis.get("zdarzenie") in ("wykonanie", *ZDARZENIA_PRZEBIEGU) or (wpis.get("zdarzenie") == "haslo" and wpis.get("wynik") != "ok")


def rodzaj_wyniku(wynik: Any) -> str:
    """`ok`, `czesciowo` albo `nieudane` (odmowa, błąd i każdy inny zapis)."""
    tekst = str(wynik or "")
    return tekst if tekst in ("ok", "czesciowo") else "nieudane"


def _zdarzenie_przebiegu(w: dict[str, Any]) -> dict[str, Any]:
    pola = {k: w.get(k) for k in ("czas", "zdarzenie", "wynik", "komunikat", "zrodlo", "skutek", "zatwierdzil", "tryb", "akcja_cofajaca") if w.get(k) is not None}
    kontrole = w.get("kontrole")
    if isinstance(kontrole, list):
        pola["kontrole"] = [k for k in kontrole if isinstance(k, dict)][:MAKS_KONTROLI_W_WIERSZU]
    return pola


def _podsumowanie_weryfikacji(weryfikacja: dict[str, Any] | None, cofniecie: dict[str, Any] | None, pozycja: dict[str, Any] | None) -> dict[str, Any]:
    """Gotowa etykieta kolumny „Weryfikacja” (poziom plakietki, tekst, opis): cofnięta, potwierdzona, bez skutku, trwa kontrola albo brak wyniku."""
    if cofniecie is not None and cofniecie.get("wynik") == "ok":
        return {"poziom": "neutralna", "tekst": "Cofnięta", "opis": None}
    if weryfikacja is not None:
        udana = weryfikacja.get("wynik") == "ok"
        return {"poziom": "ok" if udana else "krytyczne", "tekst": "Potwierdzona" if udana else "Bez skutku", "opis": weryfikacja.get("komunikat")}
    trwa = isinstance(pozycja, dict) and pozycja.get("state") == "running"
    return {"poziom": "uwaga", "tekst": "Trwa kontrola" if trwa else "Brak wyniku", "opis": None}


def _wiersz_przebiegu(identyfikator: str, zdarzenia: list[dict[str, Any]], pozycje: dict[str, Any] | None) -> dict[str, Any]:
    """Jeden wiersz z ciągu zdarzeń naprawy z kolejki (zdarzenia od najnowszego). Podstawą jest wpis `wykonanie` (a bez niego najstarsze zdarzenie);
    `wynik` wiersza jest `ok` tylko wtedy, gdy wykonanie się udało i kontrola skutku, jeśli już się skończyła, też przeszła."""
    chronologicznie = list(reversed(zdarzenia))
    wykonanie = next((w for w in chronologicznie if w.get("zdarzenie") == "wykonanie"), None)
    zatwierdzenie = next((w for w in chronologicznie if w.get("zdarzenie") == "naprawa-zatwierdzona"), None)
    weryfikacja = next((w for w in zdarzenia if w.get("zdarzenie") == "weryfikacja"), None)
    cofniecie = next((w for w in zdarzenia if w.get("zdarzenie") == "cofniecie"), None)
    podstawa = wykonanie or zatwierdzenie or chronologicznie[0]
    wiersz = {k: v for k, v in podstawa.items() if k not in ("kontrole", "tryb", "zatwierdzil")}
    wiersz["zdarzenie"] = "wykonanie"
    if podstawa.get("wynik") == "ok" and weryfikacja is not None and weryfikacja.get("wynik") != "ok":
        wiersz["wynik"] = "blad:weryfikacja-nieudana"
        wiersz["komunikat"] = weryfikacja.get("komunikat") or wiersz.get("komunikat")
    pozycja = (pozycje or {}).get(identyfikator)
    wiersz["przebieg"] = {
        "kolejka": identyfikator, "zdarzenia": [_zdarzenie_przebiegu(w) for w in chronologicznie],
        "zatwierdzil": (zatwierdzenie or {}).get("zatwierdzil"), "tryb": (zatwierdzenie or {}).get("tryb"),
        "weryfikacja": _zdarzenie_przebiegu(weryfikacja) if weryfikacja is not None else None,
        "cofniecie": _zdarzenie_przebiegu(cofniecie) if cofniecie is not None else None,
        "pozycja": {k: pozycja.get(k) for k in ("state", "name", "problem")} if isinstance(pozycja, dict) else None,
    }
    wiersz["przebieg"]["podsumowanie"] = _podsumowanie_weryfikacji(weryfikacja, cofniecie, pozycja if isinstance(pozycja, dict) else None)
    return wiersz


def polacz_przebiegi(wpisy: list[dict[str, Any]], pozycje: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Zdarzenia tej samej naprawy z kolejki (wspólne pole `kolejka`) jako jeden wiersz w miejscu najnowszego z nich; pozostałe wpisy bez zmian.
    `pozycje` (identyfikator → pozycja kolejki) uzupełnia wiersz o stan pozycji, także gdy jej serwer zapisał weryfikację we własnym dzienniku."""
    grupy: dict[str, list[dict[str, Any]]] = {}
    for wpis in wpisy:
        identyfikator = wpis.get("kolejka")
        if isinstance(identyfikator, str) and identyfikator and wpis.get("zdarzenie") in ("wykonanie", *ZDARZENIA_PRZEBIEGU):
            grupy.setdefault(identyfikator, []).append(wpis)
    wynik: list[dict[str, Any]] = []
    zrobione: set[str] = set()
    for wpis in wpisy:
        identyfikator = wpis.get("kolejka")
        if isinstance(identyfikator, str) and identyfikator in grupy and wpis.get("zdarzenie") in ("wykonanie", *ZDARZENIA_PRZEBIEGU):
            if identyfikator not in zrobione:
                zrobione.add(identyfikator)
                wynik.append(_wiersz_przebiegu(identyfikator, grupy[identyfikator], pozycje))
            continue
        wynik.append(wpis)
    return wynik


def _czas(wpis: dict[str, Any]) -> float | None:
    try:
        return datetime.strptime(str(wpis.get("czas")), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def _elementy_wpisu(wpis: dict[str, Any]) -> tuple[list[dict[str, Any]], int, int]:
    """Elementy jednego wpisu kosza oraz liczby udanych i nieudanych; obsługuje zapis paczką, zapis pojedynczy i odmowę całej paczki."""
    cel = wpis.get("cel") if isinstance(wpis.get("cel"), dict) else {}
    if isinstance(cel.get("elementy"), list):
        elementy = [e for e in cel["elementy"] if isinstance(e, dict)]
        nieudane = cel.get("nieudane") if isinstance(cel.get("nieudane"), int) else sum(1 for e in elementy if e.get("wynik") != "ok")
        udane = cel.get("udane") if isinstance(cel.get("udane"), int) else len(elementy) - nieudane
        return elementy, udane, nieudane
    if isinstance(cel.get("wpisy"), int):
        return [], 0, cel["wpisy"]
    element = {"wpis": cel.get("wpis"), "zrodlo": cel.get("zrodlo"), "do": cel.get("do"), "wynik": wpis.get("wynik")}
    if wpis.get("wynik") != "ok" and wpis.get("komunikat"):
        element["komunikat"] = wpis["komunikat"]
    return [element], int(wpis.get("wynik") == "ok"), int(wpis.get("wynik") != "ok")


def _naleze_do_serii(seria: dict[str, Any], wpis: dict[str, Any]) -> bool:
    ostatni = seria["ostatni"]
    if wpis.get("akcja") != ostatni.get("akcja") or wpis.get("serwer") != ostatni.get("serwer") or wpis.get("zrodlo") != ostatni.get("zrodlo"):
        return False
    czas, czas_ostatniego = _czas(wpis), _czas(ostatni)
    return czas is not None and czas_ostatniego is not None and 0 <= czas_ostatniego - czas <= PRZERWA_SERII_S


def _zamknij_serie(seria: dict[str, Any]) -> dict[str, Any]:
    pierwszy = seria["wpisy"][0]
    elementy: list[dict[str, Any]] = []
    udane = nieudane = 0
    wyniki_nieudane = []
    for wpis in seria["wpisy"]:
        e, u, n = _elementy_wpisu(wpis)
        elementy.extend(e)
        udane += u
        nieudane += n
        if wpis.get("wynik") != "ok":
            wyniki_nieudane.append(wpis)
    wynik = "ok" if not nieudane else ("czesciowo" if udane else str(wyniki_nieudane[0].get("wynik") if wyniki_nieudane else "blad"))
    komunikat = next((w.get("komunikat") for w in wyniki_nieudane if w.get("komunikat")), None)
    return {
        "czas": pierwszy.get("czas"), "akcja": pierwszy.get("akcja"), "serwer": pierwszy.get("serwer"), "zrodlo": pierwszy.get("zrodlo"),
        "zdarzenie": "wykonanie", "wynik": wynik, "komunikat": komunikat if wynik != "ok" else None,
        "cel": {"liczba": udane + nieudane, "udane": udane, "nieudane": nieudane, "elementy": [{k: e[k] for k in POLA_ELEMENTU if e.get(k) is not None} for e in elementy[:MAKS_ELEMENTOW_W_ODPOWIEDZI]]},
        "seria": {"wpisow": len(seria["wpisy"]), "od": seria["ostatni"].get("czas")},
    }


def polacz_serie(wpisy: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Kolejne wpisy tej samej operacji kosza (od najnowszego) jako jeden wpis; pozostałe wpisy bez zmian."""
    wynik: list[dict[str, Any]] = []
    seria: dict[str, Any] | None = None
    for wpis in wpisy:
        if seria is not None and _naleze_do_serii(seria, wpis):
            seria["wpisy"].append(wpis)
            seria["ostatni"] = wpis
            continue
        if seria is not None:
            wynik.append(_zamknij_serie(seria))
            seria = None
        if wpis.get("akcja") in AKCJE_SERII:
            seria = {"wpisy": [wpis], "ostatni": wpis}
        else:
            wynik.append(wpis)
    if seria is not None:
        wynik.append(_zamknij_serie(seria))
    return wynik


def historia(akcje: list[dict[str, Any]], *, akcja: str | None = None, serwer: str | None = None, wynik: str | None = None,
             limit: int = DOMYSLNY_LIMIT, niepelna: bool = False, z_kolejki: bool | None = None, pozycje: dict[str, Any] | None = None) -> dict[str, Any]:
    """Wpisy napraw od najnowszego po połączeniu serii i filtrach. Wpis bez serwera (np. poczta, ustawienia asystenta) dotyczy
    usługi diagnostyki, więc pasuje do każdego serwera. `akcje` to liczba wpisów każdej akcji przy filtrze serwera (do listy wyboru)."""
    naprawy = [w for w in akcje if jest_naprawa(w) and (not serwer or not w.get("serwer") or w.get("serwer") == serwer)]
    polaczone = polacz_serie(polacz_przebiegi(naprawy, pozycje))
    liczby: dict[str, int] = {}
    for w in polaczone:
        if isinstance(w.get("akcja"), str):
            liczby[w["akcja"]] = liczby.get(w["akcja"], 0) + 1
    wybrane = [
        w for w in polaczone
        if (not akcja or w.get("akcja") == akcja) and (not wynik or rodzaj_wyniku(w.get("wynik")) == wynik)
        and (z_kolejki is None or bool(w.get("kolejka")) == z_kolejki)
    ]
    serwery = sorted({w["serwer"] for w in akcje if jest_naprawa(w) and isinstance(w.get("serwer"), str)})
    return {"wpisy": wybrane[:limit], "wiecej": len(wybrane) > limit, "akcje": liczby, "serwery": serwery, "niepelna": niepelna}
