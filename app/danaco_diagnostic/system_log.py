# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przeglądarka dziennika systemowego: wpisy `journalctl` jednostki albo całego systemu z filtrami i stronicowaniem.

Wpisy idą od najnowszego. Pierwsza odpowiedź ustala kotwicę czasu, a kolejne strony ją powtarzają, więc nowe wpisy nie
przesuwają stron. Treść przechodzi przez maskowanie sekretów.

Porcje: zamiast `strona` można podać `limit` (do 500) i `offset` (koniec okna najwyżej 2000); `before` to to samo co `kotwica`.
Odpowiedź ma wtedy `has_more`, `offset`, `limit`, `before` i `total` (znane tylko przy szukaniu w pełnym odczycie, inaczej null).

Szukany tekst filtruje już zamaskowaną treść w tym programie, a nie `journalctl -g`: filtr po surowej treści pozwalałby
odgadywać zamaskowane hasła i klucze znak po znaku, bo liczba trafień zdradzałaby, czy zgadnięty początek jest prawdziwy.
"""

import json
import re
from datetime import datetime, timezone
from typing import Any

from .context import BladZrodla, Kontekst, iso, unix_z_iso
from .cleanup import oczysc_tekst
from .paging import PagingError, read_before, read_window
from .authentication import BladAkcji

NA_STRONE = 100
MAKS_PRZESZUKIWANYCH = 5000
MAKS_STRON = 20
MAKS_KONIEC_OKNA = MAKS_STRON * NA_STRONE  # dalej niż 20 stron (2000 wpisów) lista nie sięga, także przy `limit` i `offset`
MAKS_LIMIT_OKNA = 500
LIMIT_ODCZYTU_S = 30.0
MAKS_DLUGOSC_WPISU = 700
MAKS_DLUGOSC_SZUKANIA = 100
PRZEDZIALY_S = {"15m": 900, "1h": 3600, "6h": 6 * 3600, "24h": 86400, "7d": 7 * 86400}
POLA = "MESSAGE,PRIORITY,_SYSTEMD_UNIT,SYSLOG_IDENTIFIER,_PID,UNIT"
WZOR_JEDNOSTKI = re.compile(r"^[A-Za-z0-9_\\][A-Za-z0-9@._:\\-]{0,119}\.(service|timer|socket|mount|path|target|slice|scope)$")


def _zle(opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", opis)


def _czas_iso(wartosc: Any, pole: str) -> float | None:
    if wartosc in (None, ""):
        return None
    czas = unix_z_iso(wartosc) if isinstance(wartosc, str) else None
    if czas is None:
        raise _zle(f"Pole {pole} musi być datą w zapisie 2026-10-07T12:30:00Z.")
    return czas


def _znacznik(czas: float) -> str:
    return datetime.fromtimestamp(czas, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def waliduj_parametry(parametry: dict[str, Any] | None) -> dict[str, Any]:
    p = parametry or {}
    jednostka = p.get("jednostka") or None
    if jednostka is not None and (not isinstance(jednostka, str) or not WZOR_JEDNOSTKI.fullmatch(jednostka)):
        raise _zle("Nazwa jednostki jest niepoprawna.")
    przedzial = p.get("przedzial", "1h")
    od, do = _czas_iso(p.get("od"), "od"), _czas_iso(p.get("do"), "do")
    if przedzial not in PRZEDZIALY_S and przedzial != "dowolny":
        raise _zle("Przedział czasu jest niepoprawny.")
    if przedzial == "dowolny" and od is None:
        raise _zle("Przedział dowolny wymaga daty początku.")
    if od is not None and do is not None and od >= do:
        raise _zle("Początek przedziału musi być wcześniejszy niż koniec.")
    poziom = p.get("poziom", 7)
    if isinstance(poziom, bool) or not isinstance(poziom, int) or not 0 <= poziom <= 7:
        raise _zle("Poziom musi być liczbą od 0 do 7.")
    szukaj = p.get("szukaj") or ""
    if not isinstance(szukaj, str) or len(szukaj) > MAKS_DLUGOSC_SZUKANIA or not szukaj.isprintable():
        raise _zle("Szukany tekst jest niepoprawny albo za długi.")
    strona = p.get("strona", 1)
    if isinstance(strona, bool) or not isinstance(strona, int) or not 1 <= strona <= MAKS_STRON:
        raise _zle(f"Numer strony musi być od 1 do {MAKS_STRON}.")
    try:
        okno = read_window(p, max_limit=MAKS_LIMIT_OKNA, max_end=MAKS_KONIEC_OKNA, default_limit=NA_STRONE)
        przed = read_before(p.get("before"))
    except PagingError as blad:
        raise _zle(str(blad)) from blad
    if okno is not None and "strona" in p:
        raise _zle("Pole strona nie łączy się z polami limit i offset; użyj jednego sposobu.")
    kotwica = _czas_iso(p.get("kotwica"), "kotwica")
    if przed is not None and kotwica is not None and przed != kotwica:
        raise _zle("Pola before i kotwica oznaczają to samo; podaj jedno z nich.")
    return {"jednostka": jednostka, "przedzial": przedzial, "od": od, "do": do, "poziom": poziom, "szukaj": szukaj, "strona": strona,
            "kotwica": kotwica if kotwica is not None else przed, "okno": okno}


def _argumenty(w: dict[str, Any], teraz: float) -> tuple[list[str], float, float]:
    koniec = w["do"] if w["do"] is not None else (w["kotwica"] if w["kotwica"] is not None else teraz)
    poczatek = w["od"] if w["od"] is not None else koniec - PRZEDZIALY_S[w["przedzial"]]
    if w["szukaj"]:
        ile = MAKS_PRZESZUKIWANYCH
    else:
        rozmiar, od_indeksu = w["okno"] if w["okno"] is not None else (NA_STRONE, (w["strona"] - 1) * NA_STRONE)
        ile = od_indeksu + rozmiar + 1
    argv = ["journalctl", "--no-pager", "-o", "json", "-r", "-n", str(ile), f"--output-fields={POLA}",
            "--since", _znacznik(poczatek), "--until", _znacznik(koniec)]
    if w["jednostka"]:
        argv += ["-u", w["jednostka"]]
    if w["poziom"] < 7:
        argv += ["-p", str(w["poziom"])]
    return argv, poczatek, koniec


def _tekst(wpis: dict[str, Any]) -> str:
    wiadomosc = wpis.get("MESSAGE", "")
    if isinstance(wiadomosc, list):
        return bytes(b for b in wiadomosc if isinstance(b, int) and 0 <= b < 256).decode("utf-8", errors="replace")
    return str(wiadomosc)


def _wiersz(wpis: dict[str, Any]) -> dict[str, Any] | None:
    mikrosekundy = wpis.get("__REALTIME_TIMESTAMP")
    if not isinstance(mikrosekundy, str) or not mikrosekundy.isdigit():
        return None
    priorytet = int(wpis["PRIORITY"]) if str(wpis.get("PRIORITY", "")).isdigit() else 6
    zrodlo = wpis.get("_SYSTEMD_UNIT") or wpis.get("UNIT") or wpis.get("SYSLOG_IDENTIFIER") or "system"
    return {
        "czas": iso(int(mikrosekundy) / 1e6), "priorytet": priorytet, "poziom": "blad" if priorytet <= 3 else ("uwaga" if priorytet == 4 else "info"),
        "zrodlo": oczysc_tekst(str(zrodlo), 80), "pid": wpis.get("_PID"), "tekst": oczysc_tekst(_tekst(wpis), MAKS_DLUGOSC_WPISU),
    }


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    w = waliduj_parametry(parametry)
    argv, poczatek, koniec = _argumenty(w, k.teraz_unix())
    try:
        kod, tekst = k.uruchom(argv, LIMIT_ODCZYTU_S)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", str(blad)) from blad
    if kod != 0 and (kod != 1 or tekst.strip()):
        raise BladAkcji("blad-wykonania", "Nie udało się odczytać dziennika systemowego (journalctl).")
    wpisy, przeczytano = [], 0
    szukane = w["szukaj"].lower()
    for linia in tekst.splitlines():
        try:
            dane = json.loads(linia)
        except ValueError:
            continue
        wiersz = _wiersz(dane) if isinstance(dane, dict) else None
        if wiersz is None:
            continue
        przeczytano += 1
        if not szukane or szukane in wiersz["tekst"].lower():
            wpisy.append(wiersz)
    rozmiar, od_indeksu = w["okno"] if w["okno"] is not None else (NA_STRONE, (w["strona"] - 1) * NA_STRONE)
    koniec_okna = od_indeksu + rozmiar
    jest_wiecej = koniec_okna < MAKS_KONIEC_OKNA and len(wpisy) > koniec_okna
    przeszukano_do_limitu = bool(szukane) and przeczytano >= MAKS_PRZESZUKIWANYCH
    kotwica = iso(w["kotwica"] if w["kotwica"] is not None else koniec)
    return {
        "wpisy": wpisy[od_indeksu:koniec_okna], "strona": w["strona"] if w["okno"] is None else None, "jest_wiecej": jest_wiecej,
        "przeszukano_do_limitu": przeszukano_do_limitu, "kotwica": kotwica, "zakres": {"od": iso(poczatek), "do": iso(koniec)}, "pobrano": iso(k.teraz_unix()),
        # Porcje: `total` jest znane tylko przy szukaniu w pełnym odczycie (bez szukania odczyt kończy się tuż za oknem), a `before` to to samo co `kotwica`.
        "total": len(wpisy) if szukane and not przeszukano_do_limitu else None, "has_more": jest_wiecej, "offset": od_indeksu, "limit": rozmiar, "before": kotwica,
    }
