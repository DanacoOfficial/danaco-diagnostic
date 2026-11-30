# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import ipaddress
import json
import os
import socket
import struct
import subprocess
import unittest
import unittest.mock

from danaco_diagnostic import wireguard
from danaco_diagnostic.wireguard import atrybut, wiadomosc

NLA_F_NESTED = 0x8000
NLM_F_ACK = 0x4


def _adres_dozwolony(adres: str, maska: int) -> bytes:
    ip = ipaddress.ip_address(adres)
    rodzina = socket.AF_INET if ip.version == 4 else socket.AF_INET6
    return (
        atrybut(wireguard.WGALLOWEDIP_A_FAMILY, struct.pack("=H", rodzina))
        + atrybut(wireguard.WGALLOWEDIP_A_IPADDR, ip.packed)
        + atrybut(wireguard.WGALLOWEDIP_A_CIDR_MASK, bytes([maska]))
    )


def _peer(klucz: bytes, adresy: list[tuple[str, int]], endpoint: tuple[str, int] | None = None, keepalive: int = 0,
          uzgodnienie: int = 0, rx: int = 0, tx: int = 0, klucz_wstepny: bytes | None = None) -> bytes:
    wynik = atrybut(wireguard.WGPEER_A_PUBLIC_KEY, klucz)
    if klucz_wstepny:
        wynik += atrybut(2, klucz_wstepny)
    if endpoint:
        wynik += atrybut(wireguard.WGPEER_A_ENDPOINT, struct.pack("=H", socket.AF_INET) + struct.pack("!H", endpoint[1]) + socket.inet_aton(endpoint[0]) + b"\0" * 8)
    if keepalive:
        wynik += atrybut(wireguard.WGPEER_A_PERSISTENT_KEEPALIVE_INTERVAL, struct.pack("=H", keepalive))
    wynik += atrybut(wireguard.WGPEER_A_LAST_HANDSHAKE_TIME, struct.pack("=qq", uzgodnienie, 0))
    wynik += atrybut(wireguard.WGPEER_A_RX_BYTES, struct.pack("=Q", rx)) + atrybut(wireguard.WGPEER_A_TX_BYTES, struct.pack("=Q", tx))
    wynik += atrybut(wireguard.WGPEER_A_ALLOWEDIPS | NLA_F_NESTED, b"".join(
        atrybut(i | NLA_F_NESTED, _adres_dozwolony(a, m)) for i, (a, m) in enumerate(adresy)))
    return wynik


def _urzadzenie(port: int, peery: list[bytes], prywatny: bytes = b"P" * 32) -> bytes:
    genl = struct.pack("=BBH", 0, 1, 0)
    atrybuty = (
        atrybut(wireguard.WGDEVICE_A_IFNAME, b"wg-test\0") + atrybut(3, prywatny) + atrybut(wireguard.WGDEVICE_A_LISTEN_PORT, struct.pack("=H", port))
        + atrybut(wireguard.WGDEVICE_A_PEERS | NLA_F_NESTED, b"".join(atrybut(i | NLA_F_NESTED, p) for i, p in enumerate(peery)))
    )
    return genl + atrybuty


class TestRozbioruWireGuard(unittest.TestCase):
    def test_port_i_peery(self) -> None:
        ladunek = _urzadzenie(51820, [
            _peer(b"A" * 32, [("10.77.0.1", 32)], ("193.70.46.37", 51820), 25, 1790000000, 1000, 2000, klucz_wstepny=b"S" * 32),
            _peer(b"B" * 32, [("10.77.0.10", 32), ("fd00::10", 128)]),
        ])
        wynik = wireguard.rozbierz_odpowiedz([ladunek])
        self.assertEqual(wynik["port"], 51820)
        pierwszy, drugi = wynik["peery"]
        self.assertEqual(pierwszy["adresy_dozwolone"], ["10.77.0.1/32"])
        self.assertEqual(pierwszy["punkt_koncowy"], "193.70.46.37:51820")
        self.assertEqual((pierwszy["keepalive_s"], pierwszy["ostatnie_uzgodnienie_s"], pierwszy["odebrano_b"], pierwszy["wyslano_b"]), (25, 1790000000, 1000, 2000))
        self.assertEqual(drugi["adresy_dozwolone"], ["10.77.0.10/32", "fd00::10/128"])
        self.assertIsNone(drugi["ostatnie_uzgodnienie_s"])
        self.assertIsNone(drugi["punkt_koncowy"])

    def test_klucze_prywatne_nie_trafiaja_do_wyniku(self) -> None:
        ladunek = _urzadzenie(1, [_peer(b"A" * 32, [("10.0.0.1", 32)], klucz_wstepny=b"SEKRETPSK" + b"x" * 23)], prywatny=b"SEKRETPRYWATNY" + b"y" * 18)
        tekst = json.dumps(wireguard.rozbierz_odpowiedz([ladunek]))
        for fragment in ("SEKRETPSK", "SEKRETPRYWATNY", "AAAAAAAA", "U0VLUkVU"):
            self.assertNotIn(fragment, tekst)

    def test_peer_rozbity_na_wiele_wiadomosci_jest_scalany(self) -> None:
        klucz = b"A" * 32
        wynik = wireguard.rozbierz_odpowiedz([
            _urzadzenie(51820, [_peer(klucz, [("10.0.0.1", 32)], uzgodnienie=5)]),
            _urzadzenie(51820, [_peer(klucz, [("10.0.0.2", 32)])]),
        ])
        self.assertEqual(len(wynik["peery"]), 1)
        self.assertEqual(wynik["peery"][0]["adresy_dozwolone"], ["10.0.0.1/32", "10.0.0.2/32"])
        self.assertEqual(wynik["peery"][0]["ostatnie_uzgodnienie_s"], 5)

    def test_urzadzenie_bez_peerow(self) -> None:
        self.assertEqual(wireguard.rozbierz_odpowiedz([_urzadzenie(0, [])]), {"port": None, "peery": []})

    def test_brak_uprawnien_do_jadra_to_blad_zrodla(self) -> None:
        with unittest.mock.patch.object(wireguard, "_identyfikator_rodziny", side_effect=PermissionError(1, "Operation not permitted")):
            with self.assertRaises(wireguard.BladNetlink):
                wireguard.odczytaj("wgtest")

    def test_wiadomosci_z_bufora_odrzuca_urwane(self) -> None:
        pelna = wiadomosc(16, 0, 1, 0, 1, atrybut(2, b"x\0"))
        with self.assertRaises(wireguard.BladNetlink):
            wireguard.wiadomosci_z_bufora(pelna[:-2])
        self.assertEqual(len(wireguard.wiadomosci_z_bufora(pelna + pelna)), 2)


def _ustaw_urzadzenie(nazwa: str, port: int, peery: list[bytes]) -> None:
    gniazdo = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, wireguard.NETLINK_GENERIC)
    try:
        gniazdo.settimeout(3)
        gniazdo.bind((0, 0))
        rodzina = wireguard._identyfikator_rodziny(gniazdo)
        atrybuty = (
            atrybut(wireguard.WGDEVICE_A_IFNAME, nazwa.encode() + b"\0") + atrybut(3, os.urandom(32))
            + atrybut(wireguard.WGDEVICE_A_LISTEN_PORT, struct.pack("=H", port))
            + atrybut(wireguard.WGDEVICE_A_PEERS | NLA_F_NESTED, b"".join(atrybut(i | NLA_F_NESTED, p) for i, p in enumerate(peery)))
        )
        zadanie = wiadomosc(rodzina, wireguard.NLM_F_REQUEST | NLM_F_ACK, 9, 1, wireguard.WG_GENL_VERSION, atrybuty)
        wireguard._odpowiedz(gniazdo, zadanie)
    finally:
        gniazdo.close()


def _w_przestrzeni_nazw() -> dict:
    """Prawdziwy interfejs WireGuard w osobnej przestrzeni sieci (nie dotyka sieci serwera)."""
    os.unshare(os.CLONE_NEWNET)
    subprocess.run(["/usr/sbin/ip", "link", "add", "dev", "wgtest", "type", "wireguard"], check=True)
    subprocess.run(["/usr/sbin/ip", "link", "set", "wgtest", "up"], check=True)
    _ustaw_urzadzenie("wgtest", 51999, [
        _peer(os.urandom(32), [("10.77.0.1", 32)], ("203.0.113.5", 51820), keepalive=25),
        _peer(os.urandom(32), [("10.77.0.10", 32)]),
    ])
    return {"wynik": wireguard.odczytaj("wgtest"), "brak": wireguard.odczytaj("nie-ma-takiego")}


@unittest.skipUnless(os.geteuid() == 0 and os.path.exists("/usr/sbin/ip"), "wymaga roota (przestrzeń sieci z interfejsem WireGuard)")
class TestWireGuardWPrzestrzeniNazw(unittest.TestCase):
    def test_odczyt_prawdziwego_interfejsu(self) -> None:
        odczyt, zapis = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(odczyt)
            try:
                dane = {"ok": _w_przestrzeni_nazw()}
            except BaseException as blad:  # noqa: BLE001 — wynik dziecka trafia do rodzica jako tekst
                dane = {"blad": f"{type(blad).__name__}: {blad}"}
            os.write(zapis, json.dumps(dane).encode())
            os._exit(0)
        os.close(zapis)
        with os.fdopen(odczyt, "rb") as plik:
            tresc = plik.read()
        os.waitpid(pid, 0)
        dane = json.loads(tresc)
        self.assertNotIn("blad", dane, dane.get("blad"))
        wynik = dane["ok"]["wynik"]
        self.assertEqual(wynik["port"], 51999)
        peery = sorted(wynik["peery"], key=lambda p: p["adresy_dozwolone"])
        self.assertEqual([p["adresy_dozwolone"] for p in peery], [["10.77.0.1/32"], ["10.77.0.10/32"]])
        self.assertEqual(peery[0]["punkt_koncowy"], "203.0.113.5:51820")
        self.assertEqual(peery[0]["keepalive_s"], 25)
        self.assertIsNone(peery[0]["ostatnie_uzgodnienie_s"])
        self.assertEqual((peery[0]["odebrano_b"], peery[0]["wyslano_b"]), (0, 0))
        self.assertIsNone(dane["ok"]["brak"])


if __name__ == "__main__":
    unittest.main()
