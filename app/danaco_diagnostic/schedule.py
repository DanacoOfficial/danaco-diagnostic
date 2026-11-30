# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Harmonogram timera systemd prostym językiem: z wyrażeń `OnCalendar` i `On…USec` powstaje opis po polsku i okres między uruchomieniami.

systemd podaje wyrażenia w postaci znormalizowanej („*-*-* 21:45:00”, „Sun *-*-01..07 00:45:00 UTC”), więc rozbiór
obsługuje tylko tę postać. Wyrażenie spoza obsługiwanych kształtów (np. dzień od końca miesiąca) wraca jako
„według harmonogramu: …”, żeby strona nie pokazywała błędnego opisu. Godziny podane w UTC mają dopisany czas polski
dla daty odniesienia (zwykle następnego uruchomienia), bo różnica zależy od czasu letniego.
"""

import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .context import STREFA_WYSWIETLANIA, liczba_z_nazwa

DNI_TYGODNIA = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
# (mianownik liczby mnogiej, biernik liczby pojedynczej z przymiotnikiem „każdy/każdą”, rodzaj żeński)
DNI_PO_POLSKU = {
    0: ("poniedziałki", "poniedziałek", False), 1: ("wtorki", "wtorek", False), 2: ("środy", "środę", True),
    3: ("czwartki", "czwartek", False), 4: ("piątki", "piątek", False), 5: ("soboty", "sobotę", True), 6: ("niedziele", "niedzielę", True),
}
MIESIACE_DOPELNIACZ = (
    "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia",
)
MIESIACE_MIEJSCOWNIK = (
    "styczniu", "lutym", "marcu", "kwietniu", "maju", "czerwcu", "lipcu", "sierpniu", "wrześniu", "październiku", "listopadzie", "grudniu",
)
PORZADKOWE = {1: ("pierwszy", "pierwszą"), 2: ("drugi", "drugą"), 3: ("trzeci", "trzecią"), 4: ("czwarty", "czwartą")}
MAKS_GODZIN_NA_LISCIE = 6
SEKUNDY_W_JEDNOSTCE = {"us": 1e-6, "usec": 1e-6, "ms": 1e-3, "msec": 1e-3, "s": 1.0, "sec": 1.0, "second": 1.0, "seconds": 1.0, "min": 60.0,
                       "minute": 60.0, "minutes": 60.0, "h": 3600.0, "hr": 3600.0, "hour": 3600.0, "hours": 3600.0, "d": 86400.0, "day": 86400.0,
                       "days": 86400.0, "w": 604800.0, "week": 604800.0, "weeks": 604800.0, "month": 2629800.0, "months": 2629800.0,
                       "y": 31557600.0, "year": 31557600.0, "years": 31557600.0}
WZOR_CZASU_TRWANIA = re.compile(r"(\d+(?:\.\d+)?)\s*([a-z]+)")
WZOR_STREFY = re.compile(r"^[A-Za-z][A-Za-z0-9_+\-]*(?:/[A-Za-z0-9_+\-]+)*$")
WZOR_KALENDARZA = re.compile(r"OnCalendar=(.*?)\s*(?:;|\}|$)")
WZOR_MONOTONICZNY = re.compile(r"(On[A-Za-z]+USec)=([^;}]*?)\s*(?:;|\}|$)")
DOBA_S = 86400.0


class NieobslugiwanyHarmonogram(ValueError):
    """Wyrażenie ma kształt, którego opis po polsku nie obejmuje."""


@dataclass(frozen=True)
class Kalendarz:
    dni_tygodnia: tuple[int, ...] | None
    lata: tuple[int, ...] | None
    miesiace: tuple[int, ...] | None
    dni_miesiaca: tuple[int, ...] | None
    godziny: tuple[int, ...] | None
    minuty: tuple[int, ...] | None
    sekundy: tuple[int, ...] | None
    strefa: str | None


def kalendarze_z_show(tekst: str) -> list[str]:
    """Wyrażenia `OnCalendar` z wierszy `TimersCalendar={ OnCalendar=… ; next_elapse=… }` wyjścia `systemctl show`."""
    return [m.group(1) for m in WZOR_KALENDARZA.finditer(tekst)]


def monotoniczne_z_show(tekst: str) -> list[tuple[str, str]]:
    """Pary (rodzaj, czas) z wierszy `TimersMonotonic={ OnUnitActiveUSec=10min ; next_elapse=… }`."""
    return [(m.group(1), m.group(2).strip()) for m in WZOR_MONOTONICZNY.finditer(tekst)]


def sekundy_z_tekstu(tekst: str) -> float:
    """„1h 30min” → 5400.0; rzuca ValueError, gdy w tekście jest coś poza liczbami z jednostkami."""
    reszta = WZOR_CZASU_TRWANIA.sub("", tekst).strip()
    pasujace = WZOR_CZASU_TRWANIA.findall(tekst)
    if reszta or not pasujace:
        raise ValueError(f"niepoprawny czas: {tekst}")
    suma = 0.0
    for liczba, jednostka in pasujace:
        if jednostka not in SEKUNDY_W_JEDNOSTCE:
            raise ValueError(f"nieznana jednostka czasu: {jednostka}")
        suma += float(liczba) * SEKUNDY_W_JEDNOSTCE[jednostka]
    return suma


def _rozwin_czesc(czesc: str, minimum: int, maksimum: int) -> list[int]:
    krok = 1
    if "/" in czesc:
        czesc, _, tekst_kroku = czesc.partition("/")
        krok = int(tekst_kroku)
        if krok < 1:
            raise NieobslugiwanyHarmonogram("krok musi być dodatni")
    if czesc == "*":
        od, do = minimum, maksimum
    elif ".." in czesc:
        tekst_od, _, tekst_do = czesc.partition("..")
        od, do = int(tekst_od), int(tekst_do)
    else:
        od = int(czesc)
        do = maksimum if krok != 1 else od
    if od > do or od < minimum or do > maksimum:
        raise NieobslugiwanyHarmonogram("wartość poza zakresem")
    return list(range(od, do + 1, krok))


def _rozwin_pole(tekst: str, minimum: int, maksimum: int) -> tuple[int, ...] | None:
    """Pole kalendarza jako posortowana lista wartości; None oznacza „każda” (samo „*”)."""
    if tekst == "*":
        return None
    wartosci: set[int] = set()
    try:
        for czesc in tekst.split(","):
            wartosci.update(_rozwin_czesc(czesc, minimum, maksimum))
    except ValueError as blad:
        if isinstance(blad, NieobslugiwanyHarmonogram):
            raise
        raise NieobslugiwanyHarmonogram(f"niepoprawne pole „{tekst}”") from blad
    return tuple(sorted(wartosci))


def _dni_tygodnia(tekst: str) -> tuple[int, ...]:
    wartosci: set[int] = set()
    for czesc in tekst.split(","):
        od, _, do = czesc.partition("..")
        if od not in DNI_TYGODNIA or (do and do not in DNI_TYGODNIA):
            raise NieobslugiwanyHarmonogram(f"nieznany dzień tygodnia „{czesc}”")
        poczatek = DNI_TYGODNIA.index(od)
        koniec = DNI_TYGODNIA.index(do) if do else poczatek
        wartosci.update(range(poczatek, koniec + 1) if poczatek <= koniec else [*range(poczatek, 7), *range(0, koniec + 1)])
    return tuple(sorted(wartosci))


def rozbierz_kalendarz(wyrazenie: str) -> Kalendarz:
    """Rozbiór znormalizowanego `OnCalendar`; wyjątek `NieobslugiwanyHarmonogram` dla kształtów, których nie opisujemy."""
    czesci = wyrazenie.split()
    strefa = None
    if len(czesci) > 1 and ":" not in czesci[-1] and WZOR_STREFY.match(czesci[-1]) and not _wyglada_na_dni_tygodnia(czesci[-1]):
        strefa = czesci.pop()
    if not czesci or ":" not in czesci[-1]:
        raise NieobslugiwanyHarmonogram("brak godziny")
    godzina = czesci.pop().split(":")
    if len(godzina) not in (2, 3):
        raise NieobslugiwanyHarmonogram("niepoprawna godzina")
    dni_tygodnia = None
    data = "*-*-*"
    for czesc in czesci:
        if "-" in czesc and re.match(r"^[\d*]", czesc):
            data = czesc
        elif _wyglada_na_dni_tygodnia(czesc):
            dni_tygodnia = _dni_tygodnia(czesc)
        else:
            raise NieobslugiwanyHarmonogram(f"nieznany fragment „{czesc}”")
    if "~" in data:
        raise NieobslugiwanyHarmonogram("dzień liczony od końca miesiąca")
    pola_daty = data.split("-")
    if len(pola_daty) == 2:
        pola_daty = ["*", *pola_daty]
    if len(pola_daty) != 3:
        raise NieobslugiwanyHarmonogram("niepoprawna data")
    return Kalendarz(
        dni_tygodnia=dni_tygodnia,
        lata=_rozwin_pole(pola_daty[0], 1970, 2199),
        miesiace=_rozwin_pole(pola_daty[1], 1, 12),
        dni_miesiaca=_rozwin_pole(pola_daty[2], 1, 31),
        godziny=_rozwin_pole(godzina[0], 0, 23),
        minuty=_rozwin_pole(godzina[1], 0, 59),
        sekundy=_rozwin_pole(godzina[2], 0, 59) if len(godzina) == 3 else (0,),
        strefa=strefa,
    )


def _wyglada_na_dni_tygodnia(tekst: str) -> bool:
    return all(x[:3] in DNI_TYGODNIA for x in re.split(r"[,.]+", tekst) if x)


def _postep_arytmetyczny(wartosci: tuple[int, ...]) -> int | None:
    """Krok, jeśli wartości tworzą ciąg 0, k, 2k… (kończący się przed granicą), inaczej None."""
    if len(wartosci) < 2 or wartosci[0] != 0:
        return None
    krok = wartosci[1] - wartosci[0]
    return krok if all(b - a == krok for a, b in zip(wartosci, wartosci[1:], strict=False)) else None


def _lista(elementy: list[str]) -> str:
    return elementy[0] if len(elementy) == 1 else ", ".join(elementy[:-1]) + " i " + elementy[-1]


def _czestotliwosc(sekundy: float) -> str:
    """„co 10 minut”, „co godzinę”, „co 6 godzin”, „co dobę” z odstępu w sekundach."""
    jednostki = ((604800, "tydzień", "tygodnie", "tygodni", "tydzień"), (86400, "dobę", "doby", "dób", "dobę"),
                 (3600, "godzinę", "godziny", "godzin", "godzinę"), (60, "minutę", "minuty", "minut", "minutę"),
                 (1, "sekundę", "sekundy", "sekund", "sekundę"))
    calkowite = round(sekundy)
    for wielkosc, jeden, kilka, wiele, _ in jednostki:
        if calkowite >= wielkosc and calkowite % wielkosc == 0:
            n = calkowite // wielkosc
            return f"co {jeden}" if n == 1 else f"co {liczba_z_nazwa(n, jeden, kilka, wiele)}"
    return f"co {sekundy:g} s".replace(".", ",")


def _czas_po(sekundy: float) -> str:
    """Odstęp w bierniku: „2 minuty”, „1 godzinę”, „90 sekund” (dla „… po uruchomieniu serwera”)."""
    jednostki = ((86400, "dobę", "doby", "dób"), (3600, "godzinę", "godziny", "godzin"), (60, "minutę", "minuty", "minut"),
                 (1, "sekundę", "sekundy", "sekund"))
    calkowite = round(sekundy)
    for wielkosc, jeden, kilka, wiele in jednostki:
        if calkowite >= wielkosc and calkowite % wielkosc == 0:
            return liczba_z_nazwa(calkowite // wielkosc, jeden, kilka, wiele)
    return f"{sekundy:g} s".replace(".", ",")


def _strefa(nazwa: str) -> ZoneInfo | None:
    try:
        return ZoneInfo(nazwa)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def _nazwa_strefy(nazwa: str) -> str:
    return "UTC" if nazwa in ("UTC", "Etc/UTC", "Z", "GMT", "Etc/GMT") else nazwa


def _godziny_tekst(kal: Kalendarz, strefa_serwera: str, odniesienie: datetime) -> str:
    """„o 21:45 UTC (23:45 w Polsce)” albo „o 07:00 w Polsce”; dla wielu godzin lista z jednym dopiskiem."""
    godziny = kal.godziny if kal.godziny is not None else (0,)
    minuty = kal.minuty if kal.minuty is not None else (0,)
    pary = [(g, m) for g in godziny for m in minuty]
    nazwa = kal.strefa or strefa_serwera
    wyswietlana = _nazwa_strefy(nazwa)
    polska = _strefa(STREFA_WYSWIETLANIA)
    zrodlowa = _strefa(nazwa)
    teksty = [f"{g:02d}:{m:02d}" for g, m in pary]
    lista = _lista(teksty if len(teksty) <= MAKS_GODZIN_NA_LISCIE else [*teksty[:MAKS_GODZIN_NA_LISCIE], "…"])
    if wyswietlana == STREFA_WYSWIETLANIA or polska is None or zrodlowa is None:
        return f"o {lista} w Polsce" if wyswietlana == STREFA_WYSWIETLANIA else f"o {lista} {wyswietlana}"
    przesuniete = []
    for g, m in pary:
        lokalny = datetime(odniesienie.year, odniesienie.month, odniesienie.day, g, m, tzinfo=zrodlowa).astimezone(polska)
        nastepny_dzien = lokalny.date() != datetime(odniesienie.year, odniesienie.month, odniesienie.day).date()
        przesuniete.append(f"{lokalny:%H:%M}" + (" następnego dnia" if nastepny_dzien else ""))
    polskie = _lista(przesuniete if len(przesuniete) <= MAKS_GODZIN_NA_LISCIE else [*przesuniete[:MAKS_GODZIN_NA_LISCIE], "…"])
    return f"o {lista} {wyswietlana} ({polskie} w Polsce)"


def _czestotliwosc_dnia(kal: Kalendarz) -> str | None:
    """Częstość w obrębie doby, gdy godziny nie są pojedynczymi porami: „co godzinę”, „co 10 minut”; inaczej None."""
    if kal.sekundy != (0,):
        if kal.godziny is None and kal.minuty is None:
            krok = _postep_arytmetyczny(kal.sekundy or ())
            if krok:
                return _czestotliwosc(krok)
        raise NieobslugiwanyHarmonogram("sekundy w harmonogramie")
    if kal.godziny is None:
        if kal.minuty is None:
            return "co minutę"
        krok = _postep_arytmetyczny(kal.minuty)
        if kal.minuty == (0,):
            return "co godzinę"
        if krok and 60 % krok == 0 and len(kal.minuty) == 60 // krok:
            return _czestotliwosc(krok * 60)
        return "co godzinę, w " + _lista([f"{m}." for m in kal.minuty]) + " minucie"
    krok = _postep_arytmetyczny(kal.godziny)
    if krok and len(kal.godziny) >= 3 and 24 % krok == 0 and len(kal.godziny) == 24 // krok and kal.minuty is not None and len(kal.minuty) == 1:
        return _czestotliwosc(krok * 3600)
    return None


def _data_tekst(kal: Kalendarz) -> str:
    """Część dotycząca dni: „codziennie”, „w dni robocze”, „w każdą niedzielę”, „w pierwszą niedzielę miesiąca” i podobne."""
    dni, dni_m, miesiace, lata = kal.dni_tygodnia, kal.dni_miesiaca, kal.miesiace, kal.lata
    if dni_m is None and miesiace is None and lata is None:
        return _dni_tygodnia_tekst(dni)
    rok = ""
    if lata is not None:
        rok = f" {lata[0]}" if len(lata) == 1 else f" (lata {lata[0]}–{lata[-1]})"
    miesiace_dopelniacz = _lista([MIESIACE_DOPELNIACZ[m - 1] for m in miesiace]) if miesiace is not None else None
    porzadkowy = _porzadkowy_dzien(dni, dni_m)
    if porzadkowy:
        return f"w {porzadkowy} {miesiace_dopelniacz or 'miesiąca'}{rok}"
    prefiks = f"{_dni_tygodnia_tekst(dni)}, " if dni else ""
    if dni_m is None:
        return f"{prefiks}codziennie w {_lista([MIESIACE_MIEJSCOWNIK[m - 1] for m in miesiace or ()])}{rok}"
    if len(dni_m) == 1 and miesiace_dopelniacz:
        return f"{prefiks}w dniu {dni_m[0]} {miesiace_dopelniacz}{rok}"
    if len(dni_m) == 1:
        return f"{prefiks}{'pierwszego' if dni_m[0] == 1 else f'{dni_m[0]}.'} dnia miesiąca{rok}"
    return f"{prefiks}w dniach {_zakres_dni_miesiaca(dni_m)} {miesiace_dopelniacz or 'miesiąca'}{rok}"


def _zakres_dni_miesiaca(dni_m: tuple[int, ...] | None) -> str:
    if not dni_m:
        return ""
    if dni_m == tuple(range(dni_m[0], dni_m[-1] + 1)) and len(dni_m) > 2:
        return f"{dni_m[0]}–{dni_m[-1]}"
    return _lista([str(d) for d in dni_m])


def _porzadkowy_dzien(dni: tuple[int, ...] | None, dni_m: tuple[int, ...] | None) -> str | None:
    """„pierwszą niedzielę”, „ostatnią sobotę”: dzień tygodnia z siedmiodniowym oknem dni miesiąca (1–7, 8–14, 15–21, 22–28, 25–31)."""
    if not dni or len(dni) != 1 or not dni_m:
        return None
    okno = (dni_m[0], dni_m[-1])
    if len(dni_m) != 7 or okno[1] - okno[0] != 6:
        return None
    _, biernik, zenski = DNI_PO_POLSKU[dni[0]]
    if okno[0] >= 25:
        return f"ostatnią {biernik}" if zenski else f"ostatni {biernik}"
    numer = (okno[0] - 1) // 7 + 1
    if (okno[0] - 1) % 7 != 0 or numer not in PORZADKOWE:
        return None
    mianownik, zenski_wariant = PORZADKOWE[numer]
    return f"{zenski_wariant} {biernik}" if zenski else f"{mianownik} {biernik}"


def _dni_tygodnia_tekst(dni: tuple[int, ...] | None) -> str:
    if not dni:
        return "codziennie"
    if dni == (0, 1, 2, 3, 4):
        return "w dni robocze"
    if dni == (5, 6):
        return "w weekendy"
    if len(dni) == 1:
        _, biernik, zenski = DNI_PO_POLSKU[dni[0]]
        return f"w każdą {biernik}" if zenski else f"w każdy {biernik}"
    return "w " + _lista([DNI_PO_POLSKU[d][0] for d in dni])


def opisz_kalendarz(wyrazenie: str, strefa_serwera: str, odniesienie: datetime) -> str:
    try:
        kal = rozbierz_kalendarz(wyrazenie)
        czestotliwosc = _czestotliwosc_dnia(kal)
        data = _data_tekst(kal)
        if czestotliwosc is not None:
            return czestotliwosc if data == "codziennie" else f"{czestotliwosc}, {data}"
        godziny = _godziny_tekst(kal, strefa_serwera, odniesienie)
        return f"{data} {godziny}"
    except NieobslugiwanyHarmonogram:
        return f"według harmonogramu: {wyrazenie}"


def opisz_monotoniczny(rodzaj: str, czas: str) -> str:
    try:
        sekundy = sekundy_z_tekstu(czas)
    except ValueError:
        return f"według harmonogramu: {rodzaj}={czas}"
    if rodzaj == "OnUnitActiveUSec":
        return _czestotliwosc(sekundy)
    if rodzaj == "OnUnitInactiveUSec":
        return f"{_czas_po(sekundy)} po zakończeniu poprzedniego przebiegu"
    if rodzaj in ("OnBootUSec", "OnStartupUSec"):
        # Dla timerów systemowych start menedżera systemd (OnStartupUSec) to chwila uruchomienia serwera, więc opis jest jeden.
        return f"{_czas_po(sekundy)} po uruchomieniu serwera"
    if rodzaj == "OnActiveUSec":
        return f"jednorazowo, {_czas_po(sekundy)} po włączeniu timera"
    return f"według harmonogramu: {rodzaj}={czas}"


def opisz(kalendarze: list[str], monotoniczne: list[tuple[str, str]], strefa_serwera: str, odniesienie_unix: float) -> str:
    """Jedno zdanie o harmonogramie timera; kilka wyrażeń łączy średnikiem, a pierwsze uruchomienie po starcie serwera dopisuje na końcu."""
    odniesienie = datetime.fromtimestamp(odniesienie_unix, timezone.utc)
    po_starcie = [opisz_monotoniczny(r, c) for r, c in monotoniczne if r in ("OnBootUSec", "OnStartupUSec")]
    czesci = [opisz_kalendarz(w, strefa_serwera, odniesienie) for w in kalendarze]
    czesci += [opisz_monotoniczny(r, c) for r, c in monotoniczne if r not in ("OnBootUSec", "OnStartupUSec")]
    if not czesci and not po_starcie:
        return "bez harmonogramu"
    if not czesci:
        return "; ".join(po_starcie)
    tekst = "; ".join(czesci)
    return f"{tekst}; pierwszy raz {'; '.join(po_starcie)}" if po_starcie else tekst


def _najwiekszy_odstep_w_dobie(kal: Kalendarz) -> float:
    godziny = kal.godziny if kal.godziny is not None else tuple(range(24))
    minuty = kal.minuty if kal.minuty is not None else tuple(range(60))
    sekundy = kal.sekundy if kal.sekundy is not None else tuple(range(60))
    chwile = sorted(g * 3600 + m * 60 + s for g in godziny for m in minuty for s in sekundy)
    if len(chwile) == 1:
        return DOBA_S
    odstepy = [b - a for a, b in zip(chwile, chwile[1:], strict=False)] + [chwile[0] + DOBA_S - chwile[-1]]
    return float(max(odstepy))


def _najwiekszy_odstep_cykliczny(wartosci: tuple[int, ...], okres: int) -> int:
    odstepy = [b - a for a, b in zip(wartosci, wartosci[1:], strict=False)] + [wartosci[0] + okres - wartosci[-1]]
    return max(odstepy)


def okres_kalendarza_s(wyrazenie: str) -> float | None:
    """Największy odstęp między kolejnymi uruchomieniami wyrażenia (doba, tydzień, miesiąc…); None, gdy go nie da się ustalić (np. jednorazowa data)."""
    try:
        kal = rozbierz_kalendarz(wyrazenie)
    except NieobslugiwanyHarmonogram:
        return None
    if kal.lata is not None:
        return None
    odstep = _najwiekszy_odstep_w_dobie(kal)
    if kal.dni_tygodnia is not None and kal.dni_miesiaca is None:
        odstep = max(odstep, _najwiekszy_odstep_cykliczny(kal.dni_tygodnia, 7) * DOBA_S)
    if kal.dni_miesiaca is not None:
        # Dzień tygodnia razem z oknem dni miesiąca („pierwsza niedziela”) zdarza się raz na miesiąc, a bez dnia tygodnia
        # odstęp zależy od liczby dni; 31 dni bezpiecznie obejmuje każdy miesiąc.
        odstep = max(odstep, 35 * DOBA_S if kal.dni_tygodnia is not None else 31 * DOBA_S)
    if kal.miesiace is not None:
        odstep = max(odstep, _najwiekszy_odstep_cykliczny(kal.miesiace, 12) * 31 * DOBA_S)
    return odstep


def okres_s(kalendarze: list[str], monotoniczne: list[tuple[str, str]]) -> float | None:
    """Najkrótszy okres spośród wyrażeń timera; wyrażenia startowe (po uruchomieniu serwera) okresu nie mają."""
    okresy: list[float] = []
    for wyrazenie in kalendarze:
        okres = okres_kalendarza_s(wyrazenie)
        if okres is not None:
            okresy.append(okres)
    for rodzaj, czas in monotoniczne:
        if rodzaj in ("OnUnitActiveUSec", "OnUnitInactiveUSec"):
            try:
                okresy.append(sekundy_z_tekstu(czas))
            except ValueError:
                continue
    return min(okresy) if okresy else None


def strefa_serwera_z_plikow(sciezka_localtime: str = "/etc/localtime") -> str:
    """Strefa czasowa serwera z dowiązania /etc/localtime (np. „Etc/UTC”); UTC, gdy jej nie da się ustalić."""
    try:
        cel = os.path.realpath(sciezka_localtime)
    except OSError:
        return "UTC"
    znacznik = "zoneinfo/"
    if znacznik in cel:
        return cel.split(znacznik, 1)[1] or "UTC"
    return "UTC"
