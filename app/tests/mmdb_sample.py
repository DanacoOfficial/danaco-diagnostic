# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zapis małej bazy MMDB na potrzeby testów (drzewo bitów, sekcja danych, metadane) — odwrotność czytnika `danaco_diagnostic.mmdb`."""

import ipaddress
import struct
from typing import Any

ZNACZNIK = b"\xab\xcd\xefMaxMind.com"


class Koder:
    """Koduje wartości do sekcji danych; powtórzone teksty zapisuje jako wskaźniki, żeby test sprawdzał także ich dekodowanie."""

    def __init__(self, wskazniki: bool) -> None:
        self.bajty = bytearray()
        self._wskazniki = wskazniki
        self._teksty: dict[str, int] = {}

    def _naglowek(self, typ: int, rozmiar: int) -> bytes:
        if rozmiar < 29:
            wartosc_rozmiaru, dodatkowe = rozmiar, b""
        elif rozmiar < 285:
            wartosc_rozmiaru, dodatkowe = 29, bytes([rozmiar - 29])
        else:
            wartosc_rozmiaru, dodatkowe = 30, (rozmiar - 285).to_bytes(2, "big")
        if typ <= 7:
            return bytes([(typ << 5) | wartosc_rozmiaru]) + dodatkowe
        return bytes([wartosc_rozmiaru, typ - 7]) + dodatkowe

    def _wskaznik(self, przesuniecie: int) -> bytes:
        if przesuniecie < 2048:
            return bytes([0x20 | (przesuniecie >> 8), przesuniecie & 0xFF])
        wartosc = przesuniecie - 2048
        return bytes([0x28 | (wartosc >> 16)]) + (wartosc & 0xFFFF).to_bytes(2, "big")

    def zapisz(self, wartosc: Any) -> int:
        poczatek = len(self.bajty)
        if isinstance(wartosc, str):
            znany = self._teksty.get(wartosc)
            if self._wskazniki and znany is not None:
                self.bajty += self._wskaznik(znany)
                return poczatek
            surowe = wartosc.encode("utf-8")
            self._teksty[wartosc] = poczatek
            self.bajty += self._naglowek(2, len(surowe)) + surowe
        elif isinstance(wartosc, bool):
            self.bajty += self._naglowek(14, int(wartosc))
        elif isinstance(wartosc, float):
            self.bajty += self._naglowek(3, 8) + struct.pack(">d", wartosc)
        elif isinstance(wartosc, int):
            surowe = wartosc.to_bytes((wartosc.bit_length() + 7) // 8, "big")
            self.bajty += self._naglowek(6 if wartosc < 2 ** 32 else 9, len(surowe)) + surowe
        elif isinstance(wartosc, dict):
            self.bajty += self._naglowek(7, len(wartosc))
            for klucz, element in wartosc.items():
                self.zapisz(klucz)
                self.zapisz(element)
        elif isinstance(wartosc, list):
            self.bajty += self._naglowek(11, len(wartosc))
            for element in wartosc:
                self.zapisz(element)
        else:
            raise TypeError(f"Nieobsługiwany typ w bazie próbnej: {type(wartosc)}")
        return poczatek


def zbuduj(rekordy: dict[str, dict[str, Any]], rozmiar_rekordu: int = 24, wersja_ip: int = 6, typ: str = "DBIP-City-Lite", wskazniki: bool = True,
           zbudowano: int = 1790818881) -> bytes:
    """Baza MMDB z rekordami dla sieci (np. `{"8.8.8.0/24": {...}, "2001:db8::/32": {...}}`)."""
    koder = Koder(wskazniki)
    przesuniecia: dict[str, int] = {}
    drzewo: list[list[Any]] = [[None, None]]
    for siec, rekord in rekordy.items():
        przesuniecia[siec] = koder.zapisz(rekord)
        adres = ipaddress.ip_network(siec)
        bity = [int(b) for b in format(int(adres.network_address), f"0{adres.max_prefixlen}b")[: adres.prefixlen]]
        if wersja_ip == 6 and adres.version == 4:
            bity = [0] * 96 + bity
        wezel = 0
        for numer, bit in enumerate(bity):
            if numer == len(bity) - 1:
                drzewo[wezel][bit] = ("dane", siec)
                break
            nastepny = drzewo[wezel][bit]
            if not isinstance(nastepny, int):
                drzewo.append([None, None])
                nastepny = len(drzewo) - 1
                drzewo[wezel][bit] = nastepny
            wezel = nastepny
    liczba_wezlow = len(drzewo)

    def wartosc_rekordu(element: Any) -> int:
        if element is None:
            return liczba_wezlow
        if isinstance(element, int):
            return element
        return liczba_wezlow + 16 + przesuniecia[element[1]]

    bajty_drzewa = bytearray()
    for lewy, prawy in drzewo:
        a, b = wartosc_rekordu(lewy), wartosc_rekordu(prawy)
        if rozmiar_rekordu == 24:
            bajty_drzewa += a.to_bytes(3, "big") + b.to_bytes(3, "big")
        elif rozmiar_rekordu == 28:
            bajty_drzewa += a.to_bytes(4, "big")[1:] + bytes([((a >> 24) << 4) | (b >> 24)]) + (b & 0xFFFFFF).to_bytes(3, "big")
        else:
            bajty_drzewa += a.to_bytes(4, "big") + b.to_bytes(4, "big")
    metadane = Koder(False)
    metadane.zapisz({
        "node_count": liczba_wezlow, "record_size": rozmiar_rekordu, "ip_version": wersja_ip, "database_type": typ, "languages": ["en"],
        "binary_format_major_version": 2, "binary_format_minor_version": 0, "build_epoch": zbudowano, "description": {"en": "baza próbna"},
    })
    return bytes(bajty_drzewa) + b"\x00" * 16 + bytes(koder.bajty) + ZNACZNIK + bytes(metadane.bajty)
