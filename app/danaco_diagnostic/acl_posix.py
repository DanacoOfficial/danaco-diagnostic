# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Listy kontroli dostępu POSIX jako atrybuty rozszerzone jądra (`system.posix_acl_access`, `system.posix_acl_default`).

Odczyt i zapis idą na deskryptorze otwartego pliku, więc nie podążają za dowiązaniami i nie wymagają programów
`getfacl` ani `setfacl`. Jądro przyjmuje wpisy tylko w ustalonej kolejności (właściciel, konta rosnąco po UID, grupa
właściciela, grupy rosnąco po GID, maska, pozostali), dlatego serializacja sama je porządkuje.
"""

import errno
import os
import struct
from dataclasses import dataclass, field

KLUCZ_DOSTEPU = "system.posix_acl_access"
KLUCZ_DOMYSLNY = "system.posix_acl_default"
VERSION = 2
NIEOKRESLONY_ID = 0xFFFFFFFF
TAG_WLASCICIEL, TAG_KONTO, TAG_GRUPA_WLASCICIELA, TAG_GRUPA, TAG_MASKA, TAG_INNI = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
BRAK_OBSLUGI = {errno.ENOTSUP, errno.EOPNOTSUPP}


class AclNieobslugiwane(Exception):
    """System plików nie przechowuje list ACL."""


class AclUszkodzone(ValueError):
    """Atrybut ACL ma niepoprawny format."""


@dataclass
class Acl:
    """Prawa właściciela, grupy właściciela i pozostałych (0–7) oraz wpisy dla wskazanych kont i grup."""

    wlasciciel: int
    grupa: int
    inni: int
    konta: dict[int, int] = field(default_factory=dict)
    grupy: dict[int, int] = field(default_factory=dict)
    maska: int | None = None

    def maska_wyliczona(self) -> int:
        """Maska obejmująca prawa grupy właściciela i wszystkich wpisów nazwanych (jak w `setfacl`)."""
        wynik = self.grupa
        for prawa in (*self.konta.values(), *self.grupy.values()):
            wynik |= prawa
        return wynik

    def ma_wpisy_nazwane(self) -> bool:
        return bool(self.konta or self.grupy)

    def kopia(self) -> "Acl":
        return Acl(self.wlasciciel, self.grupa, self.inni, dict(self.konta), dict(self.grupy), self.maska)

    def bajty(self) -> bytes:
        maska = self.maska if self.maska is not None else (self.maska_wyliczona() if self.ma_wpisy_nazwane() else None)
        wpisy: list[tuple[int, int, int]] = [(TAG_WLASCICIEL, self.wlasciciel, NIEOKRESLONY_ID)]
        wpisy += [(TAG_KONTO, prawa, uid) for uid, prawa in sorted(self.konta.items())]
        wpisy.append((TAG_GRUPA_WLASCICIELA, self.grupa, NIEOKRESLONY_ID))
        wpisy += [(TAG_GRUPA, prawa, gid) for gid, prawa in sorted(self.grupy.items())]
        if maska is not None:
            wpisy.append((TAG_MASKA, maska, NIEOKRESLONY_ID))
        wpisy.append((TAG_INNI, self.inni, NIEOKRESLONY_ID))
        return struct.pack("<I", VERSION) + b"".join(struct.pack("<HHI", tag, prawa, ident) for tag, prawa, ident in wpisy)


def parsuj(bajty: bytes) -> Acl:
    if len(bajty) < 4 or (len(bajty) - 4) % 8 or struct.unpack_from("<I", bajty)[0] != VERSION:
        raise AclUszkodzone("Niepoprawny format listy ACL.")
    acl = Acl(0, 0, 0)
    for przesuniecie in range(4, len(bajty), 8):
        tag, prawa, ident = struct.unpack_from("<HHI", bajty, przesuniecie)
        prawa &= 7
        if tag == TAG_WLASCICIEL:
            acl.wlasciciel = prawa
        elif tag == TAG_KONTO:
            acl.konta[ident] = prawa
        elif tag == TAG_GRUPA_WLASCICIELA:
            acl.grupa = prawa
        elif tag == TAG_GRUPA:
            acl.grupy[ident] = prawa
        elif tag == TAG_MASKA:
            acl.maska = prawa
        elif tag == TAG_INNI:
            acl.inni = prawa
        else:
            raise AclUszkodzone("Nieznany wpis listy ACL.")
    return acl


def czytaj(deskryptor: int, klucz: str) -> Acl | None:
    """Lista ACL pliku albo `None`, gdy go nie ma. Błąd `AclNieobslugiwane`, gdy system plików nie obsługuje ACL."""
    try:
        return parsuj(os.getxattr(deskryptor, klucz))
    except OSError as blad:
        if blad.errno == errno.ENODATA:
            return None
        if blad.errno in BRAK_OBSLUGI:
            raise AclNieobslugiwane() from blad
        raise


def zapisz(deskryptor: int, klucz: str, acl: Acl | None) -> None:
    """Ustawia listę ACL; `None` ją usuwa (brak listy nie jest błędem)."""
    try:
        if acl is None:
            os.removexattr(deskryptor, klucz)
        else:
            os.setxattr(deskryptor, klucz, acl.bajty())
    except OSError as blad:
        if blad.errno == errno.ENODATA and acl is None:
            return
        if blad.errno in BRAK_OBSLUGI:
            raise AclNieobslugiwane() from blad
        raise
