# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dekoder CBOR (RFC 8949) w zakresie potrzebnym do WebAuthn: liczby, bajty, tekst, tablice, mapy, wartości proste.

Bez liczb zmiennoprzecinkowych, znaczników i długości nieokreślonych — uwierzytelniacze ich w tych danych nie używają,
a każda inna konstrukcja kończy się błędem zamiast cichego zgadywania.
"""

from typing import Any

MAKS_ZAGLEBIENIE = 16


class BladCbor(ValueError):
    """Dane nie są obsługiwanym CBOR."""


def _dlugosc(dane: bytes, pozycja: int, dodatkowa: int) -> tuple[int, int]:
    if dodatkowa < 24:
        return dodatkowa, pozycja
    rozmiary = {24: 1, 25: 2, 26: 4, 27: 8}
    if dodatkowa not in rozmiary:
        raise BladCbor("Nieobsługiwana długość CBOR.")
    koniec = pozycja + rozmiary[dodatkowa]
    if koniec > len(dane):
        raise BladCbor("Urwane dane CBOR.")
    return int.from_bytes(dane[pozycja:koniec], "big"), koniec


def _element(dane: bytes, pozycja: int, zaglebienie: int) -> tuple[Any, int]:
    if zaglebienie > MAKS_ZAGLEBIENIE:
        raise BladCbor("Zbyt głęboko zagnieżdżone dane CBOR.")
    if pozycja >= len(dane):
        raise BladCbor("Urwane dane CBOR.")
    bajt = dane[pozycja]
    typ, dodatkowa = bajt >> 5, bajt & 0x1F
    pozycja += 1
    if typ == 7:
        proste = {20: False, 21: True, 22: None}
        if dodatkowa not in proste:
            raise BladCbor("Nieobsługiwana wartość prosta CBOR.")
        return proste[dodatkowa], pozycja
    wartosc, pozycja = _dlugosc(dane, pozycja, dodatkowa)
    if typ == 0:
        return wartosc, pozycja
    if typ == 1:
        return -1 - wartosc, pozycja
    if typ in (2, 3):
        koniec = pozycja + wartosc
        if koniec > len(dane):
            raise BladCbor("Urwane dane CBOR.")
        surowe = dane[pozycja:koniec]
        return (surowe if typ == 2 else surowe.decode("utf-8")), koniec
    if typ == 4:
        lista = []
        for _ in range(wartosc):
            element, pozycja = _element(dane, pozycja, zaglebienie + 1)
            lista.append(element)
        return lista, pozycja
    if typ == 5:
        mapa = {}
        for _ in range(wartosc):
            klucz, pozycja = _element(dane, pozycja, zaglebienie + 1)
            mapa[klucz], pozycja = _element(dane, pozycja, zaglebienie + 1)
        return mapa, pozycja
    raise BladCbor("Nieobsługiwany typ CBOR.")


def dekoduj_poczatek(dane: bytes) -> tuple[Any, int]:
    """Pierwszy element i liczba zużytych bajtów (dane uwierzytelniacza mają klucz CBOR w środku ciągu)."""
    try:
        return _element(dane, 0, 0)
    except (UnicodeDecodeError, TypeError) as blad:
        # Tekst spoza UTF-8 albo klucz mapy, którego nie da się zahaszować (tablica, mapa), to dane nieobsługiwane, nie błąd usługi.
        raise BladCbor("Niepoprawne dane CBOR.") from blad


def dekoduj(dane: bytes) -> Any:
    wartosc, koniec = dekoduj_poczatek(dane)
    if koniec != len(dane):
        raise BladCbor("Nadmiarowe bajty po danych CBOR.")
    return wartosc
