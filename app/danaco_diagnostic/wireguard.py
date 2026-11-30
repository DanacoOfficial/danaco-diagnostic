# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Odczyt stanu interfejsu WireGuard przez generic netlink (rodzina „wireguard”), bez narzędzia `wg`.

Z odpowiedzi jądra czytane są tylko dane publiczne: port, adresy dozwolone, punkt końcowy, czas ostatniego
uzgodnienia i liczniki bajtów. Klucz prywatny interfejsu i klucze wstępne (PSK) są pomijane przy rozbiorze
atrybutów i nigdzie nie trafiają.
"""

import errno
import ipaddress
import socket
import struct
from typing import Any

from .context import BladZrodla

NETLINK_GENERIC = 16
GENL_ID_CTRL = 0x10
CTRL_CMD_GETFAMILY = 3
CTRL_ATTR_FAMILY_ID = 1
CTRL_ATTR_FAMILY_NAME = 2
NLM_F_REQUEST = 0x1
NLM_F_MULTI = 0x2
NLM_F_DUMP = 0x300
NLMSG_ERROR = 2
NLMSG_DONE = 3
MASKA_TYPU_ATRYBUTU = 0x3FFF
NAGLOWEK_NETLINK = struct.Struct("=IHHII")
NAGLOWEK_GENL = struct.Struct("=BBH")
NAGLOWEK_ATRYBUTU = struct.Struct("=HH")
WG_CMD_GET_DEVICE = 0
WG_GENL_VERSION = 1
WGDEVICE_A_IFNAME = 2
WGDEVICE_A_PUBLIC_KEY = 4
WGDEVICE_A_LISTEN_PORT = 6
WGDEVICE_A_PEERS = 8
WGPEER_A_PUBLIC_KEY = 1
WGPEER_A_ENDPOINT = 4
WGPEER_A_PERSISTENT_KEEPALIVE_INTERVAL = 5
WGPEER_A_LAST_HANDSHAKE_TIME = 6
WGPEER_A_RX_BYTES = 7
WGPEER_A_TX_BYTES = 8
WGPEER_A_ALLOWEDIPS = 9
WGALLOWEDIP_A_FAMILY = 1
WGALLOWEDIP_A_IPADDR = 2
WGALLOWEDIP_A_CIDR_MASK = 3
LIMIT_CZASU_S = 3.0
MAKS_ODPOWIEDZI_B = 1 << 20


class BladNetlink(BladZrodla):
    """Odpowiedź jądra jest niepoprawna albo połączenie netlink się nie powiodło."""


def atrybut(typ: int, dane: bytes) -> bytes:
    dlugosc = NAGLOWEK_ATRYBUTU.size + len(dane)
    return NAGLOWEK_ATRYBUTU.pack(dlugosc, typ) + dane + b"\0" * (-dlugosc % 4)


def wiadomosc(typ: int, flagi: int, numer: int, polecenie: int, wersja: int, atrybuty: bytes) -> bytes:
    genl = NAGLOWEK_GENL.pack(polecenie, wersja, 0)
    return NAGLOWEK_NETLINK.pack(NAGLOWEK_NETLINK.size + len(genl) + len(atrybuty), typ, flagi, numer, 0) + genl + atrybuty


def atrybuty_z_bufora(bufor: bytes) -> list[tuple[int, bytes]]:
    wynik = []
    pozycja = 0
    while pozycja + NAGLOWEK_ATRYBUTU.size <= len(bufor):
        dlugosc, typ = NAGLOWEK_ATRYBUTU.unpack_from(bufor, pozycja)
        if dlugosc < NAGLOWEK_ATRYBUTU.size or pozycja + dlugosc > len(bufor):
            break
        wynik.append((typ & MASKA_TYPU_ATRYBUTU, bufor[pozycja + NAGLOWEK_ATRYBUTU.size:pozycja + dlugosc]))
        pozycja += (dlugosc + 3) & ~3
    return wynik


def wiadomosci_z_bufora(bufor: bytes) -> list[tuple[int, int, bytes]]:
    """(typ, flagi, ładunek) kolejnych wiadomości netlink z jednego odczytu gniazda."""
    wynik = []
    pozycja = 0
    while pozycja + NAGLOWEK_NETLINK.size <= len(bufor):
        dlugosc, typ, flagi, _, _ = NAGLOWEK_NETLINK.unpack_from(bufor, pozycja)
        if dlugosc < NAGLOWEK_NETLINK.size or pozycja + dlugosc > len(bufor):
            raise BladNetlink("Jądro zwróciło urwaną wiadomość netlink.")
        wynik.append((typ, flagi, bufor[pozycja + NAGLOWEK_NETLINK.size:pozycja + dlugosc]))
        pozycja += (dlugosc + 3) & ~3
    return wynik


def _odpowiedz(gniazdo: socket.socket, zadanie: bytes) -> list[bytes]:
    """Ładunki wiadomości odpowiedzi (bez nagłówka netlink); wynik ujemny w NLMSG_ERROR zamieniany na OSError."""
    gniazdo.send(zadanie)
    ladunki: list[bytes] = []
    odebrano = 0
    while True:
        bufor = gniazdo.recv(65536)
        odebrano += len(bufor)
        if odebrano > MAKS_ODPOWIEDZI_B:
            raise BladNetlink("Odpowiedź jądra jest zbyt duża.")
        for typ, flagi, ladunek in wiadomosci_z_bufora(bufor):
            if typ == NLMSG_ERROR:
                kod = struct.unpack_from("=i", ladunek)[0] if len(ladunek) >= 4 else -errno.EIO
                if kod != 0:
                    raise OSError(-kod, "błąd netlink")
                return ladunki
            if typ == NLMSG_DONE:
                return ladunki
            ladunki.append(ladunek)
            if not flagi & NLM_F_MULTI:
                return ladunki


def _identyfikator_rodziny(gniazdo: socket.socket) -> int:
    zadanie = wiadomosc(
        GENL_ID_CTRL, NLM_F_REQUEST, 1, CTRL_CMD_GETFAMILY, 1, atrybut(CTRL_ATTR_FAMILY_NAME, b"wireguard\0"),
    )
    for ladunek in _odpowiedz(gniazdo, zadanie):
        for typ, wartosc in atrybuty_z_bufora(ladunek[NAGLOWEK_GENL.size:]):
            if typ == CTRL_ATTR_FAMILY_ID:
                return struct.unpack("=H", wartosc[:2])[0]
    raise BladNetlink("Jądro nie zna rodziny netlink „wireguard”.")


def _adres_punktu_koncowego(dane: bytes) -> str | None:
    if len(dane) < 8:
        return None
    rodzina = struct.unpack_from("=H", dane, 0)[0]
    port = struct.unpack_from("!H", dane, 2)[0]
    if rodzina == socket.AF_INET and len(dane) >= 8:
        return f"{ipaddress.IPv4Address(dane[4:8])}:{port}"
    if rodzina == socket.AF_INET6 and len(dane) >= 24:
        return f"[{ipaddress.IPv6Address(dane[8:24])}]:{port}"
    return None


def _adresy_dozwolone(dane: bytes) -> list[str]:
    wynik = []
    for _, wpis in atrybuty_z_bufora(dane):
        rodzina = adres = maska = None
        for typ, wartosc in atrybuty_z_bufora(wpis):
            if typ == WGALLOWEDIP_A_FAMILY:
                rodzina = struct.unpack("=H", wartosc[:2])[0]
            elif typ == WGALLOWEDIP_A_IPADDR:
                adres = wartosc
            elif typ == WGALLOWEDIP_A_CIDR_MASK:
                maska = wartosc[0]
        if adres is not None and maska is not None and rodzina in (socket.AF_INET, socket.AF_INET6):
            wynik.append(f"{ipaddress.ip_address(adres)}/{maska}")
    return wynik


def _peer(dane: bytes) -> tuple[bytes, dict[str, Any]]:
    klucz = b""
    peer: dict[str, Any] = {
        "adresy_dozwolone": [], "punkt_koncowy": None, "ostatnie_uzgodnienie_s": None,
        "odebrano_b": 0, "wyslano_b": 0, "keepalive_s": None,
    }
    for typ, wartosc in atrybuty_z_bufora(dane):
        if typ == WGPEER_A_PUBLIC_KEY:
            klucz = bytes(wartosc)
        elif typ == WGPEER_A_ENDPOINT:
            peer["punkt_koncowy"] = _adres_punktu_koncowego(wartosc)
        elif typ == WGPEER_A_PERSISTENT_KEEPALIVE_INTERVAL and len(wartosc) >= 2:
            peer["keepalive_s"] = struct.unpack("=H", wartosc[:2])[0] or None
        elif typ == WGPEER_A_LAST_HANDSHAKE_TIME and len(wartosc) >= 16:
            sekundy = struct.unpack_from("=q", wartosc, 0)[0]
            peer["ostatnie_uzgodnienie_s"] = sekundy or None
        elif typ == WGPEER_A_RX_BYTES and len(wartosc) >= 8:
            peer["odebrano_b"] = struct.unpack("=Q", wartosc[:8])[0]
        elif typ == WGPEER_A_TX_BYTES and len(wartosc) >= 8:
            peer["wyslano_b"] = struct.unpack("=Q", wartosc[:8])[0]
        elif typ == WGPEER_A_ALLOWEDIPS:
            peer["adresy_dozwolone"] = _adresy_dozwolone(wartosc)
    return klucz, peer


def rozbierz_odpowiedz(ladunki: list[bytes]) -> dict[str, Any]:
    """Port i peery z kolejnych wiadomości odpowiedzi; peer rozbity na kilka wiadomości jest scalany po kluczu publicznym."""
    port = None
    peery: dict[bytes, dict[str, Any]] = {}
    for ladunek in ladunki:
        for typ, wartosc in atrybuty_z_bufora(ladunek[NAGLOWEK_GENL.size:]):
            if typ == WGDEVICE_A_LISTEN_PORT and len(wartosc) >= 2:
                port = struct.unpack("=H", wartosc[:2])[0]
            elif typ == WGDEVICE_A_PEERS:
                for _, wpis in atrybuty_z_bufora(wartosc):
                    klucz, peer = _peer(wpis)
                    if klucz in peery:
                        peery[klucz]["adresy_dozwolone"].extend(peer["adresy_dozwolone"])
                        for pole in ("punkt_koncowy", "ostatnie_uzgodnienie_s", "keepalive_s"):
                            peery[klucz][pole] = peery[klucz][pole] or peer[pole]
                    else:
                        peery[klucz] = peer
    return {"port": port or None, "peery": list(peery.values())}


def odczytaj(interfejs: str) -> dict[str, Any] | None:
    """Stan interfejsu WireGuard albo None, gdy interfejsu (albo modułu WireGuard) nie ma."""
    try:
        gniazdo = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, NETLINK_GENERIC)
    except OSError as blad:
        raise BladNetlink("Nie udało się otworzyć połączenia netlink do jądra.") from blad
    try:
        gniazdo.settimeout(LIMIT_CZASU_S)
        gniazdo.bind((0, 0))
        try:
            rodzina = _identyfikator_rodziny(gniazdo)
        except OSError as blad:
            if blad.errno in (errno.ENOENT, errno.ENODEV):
                return None
            raise
        zadanie = wiadomosc(
            rodzina, NLM_F_REQUEST | NLM_F_DUMP, 2, WG_CMD_GET_DEVICE, WG_GENL_VERSION,
            atrybut(WGDEVICE_A_IFNAME, interfejs.encode() + b"\0"),
        )
        try:
            return rozbierz_odpowiedz(_odpowiedz(gniazdo, zadanie))
        except OSError as blad:
            if blad.errno in (errno.ENODEV, errno.ENOENT):
                return None
            raise
    except TimeoutError as blad:
        raise BladNetlink("Jądro nie odpowiedziało na zapytanie o WireGuard.") from blad
    except OSError as blad:
        # Brak uprawnień (EPERM), przepełniony bufor i inne błędy gniazda to błąd źródła, a nie awaria zbierania stanu.
        raise BladNetlink(f"Zapytanie do jądra o WireGuard nie powiodło się ({blad.strerror or blad}).") from blad
    finally:
        gniazdo.close()
