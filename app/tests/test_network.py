# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import time
import unittest
from unittest import mock

from danaco_diagnostic import network
from danaco_diagnostic.settings import Siec

from .base import PrzypadekZKatalogiem, ustawienia_probne

IP = [
    {"ifname": "lo", "flags": ["LOOPBACK", "UP", "LOWER_UP"], "mtu": 65536, "operstate": "UNKNOWN", "addr_info": [{"family": "inet", "local": "127.0.0.1", "prefixlen": 8}]},
    {"ifname": "enp6s0", "flags": ["BROADCAST", "UP", "LOWER_UP"], "mtu": 1500, "operstate": "UP", "addr_info": [{"family": "inet", "local": "5.39.69.152", "prefixlen": 24}, {"family": "inet6", "local": "fe80::1", "prefixlen": 64}]},
    {"ifname": "enp7s0", "flags": ["BROADCAST", "MULTICAST"], "mtu": 9000, "operstate": "DOWN", "addr_info": []},
    {"ifname": "docker0", "flags": ["BROADCAST", "UP", "LOWER_UP"], "mtu": 1500, "operstate": "UP", "addr_info": [{"family": "inet", "local": "172.17.0.1", "prefixlen": 16}]},
    {"ifname": "br-abc", "flags": ["BROADCAST", "UP"], "mtu": 1500, "operstate": "DOWN", "addr_info": []},
    {"ifname": "veth1", "flags": ["UP", "LOWER_UP"], "mtu": 1500, "operstate": "UP", "addr_info": []},
    {"ifname": "ifb0", "flags": ["UP", "LOWER_UP"], "mtu": 1500, "operstate": "UNKNOWN", "addr_info": []},
    {"ifname": "enx52c0", "flags": ["BROADCAST"], "mtu": 1500, "operstate": "DOWN", "addr_info": []},
    {"ifname": "tun0", "flags": ["POINTOPOINT", "UP", "LOWER_UP"], "mtu": 1400, "operstate": "UNKNOWN", "addr_info": []},
]


class TestSieci(PrzypadekZKatalogiem):
    def wykonawca(self, argv, czas_s):
        self.assertEqual(argv[:2], ["ip", "-j"])
        return 0, json.dumps(IP)

    def test_interfejsy_role_i_stany(self) -> None:
        k = self.kontekst(wykonawca=self.wykonawca)
        interfejsy = network._interfejsy(k)
        self.assertEqual([i["nazwa"] for i in interfejsy], ["enp6s0", "enp7s0", "danaco-vrack", "br-abc", "docker0", "tun0"])
        po_nazwie = {i["nazwa"]: i for i in interfejsy}
        self.assertEqual((po_nazwie["enp6s0"]["rola"], po_nazwie["enp6s0"]["stan"], po_nazwie["enp6s0"]["adresy"]), ("publiczny", "dziala", ["5.39.69.152/24"]))
        self.assertEqual((po_nazwie["enp7s0"]["rola"], po_nazwie["enp7s0"]["stan"], po_nazwie["enp7s0"]["mtu"]), ("vrack", "wylaczony", 9000))
        self.assertEqual((po_nazwie["danaco-vrack"]["rola"], po_nazwie["danaco-vrack"]["stan"]), ("wireguard", "brak"))
        self.assertEqual(po_nazwie["docker0"]["rola"], "kontenery")
        self.assertEqual(po_nazwie["br-abc"]["stan"], "wylaczony")

    def test_tylko_petla_zwrotna_jest_pomijana_a_nie_kazda_nazwa_od_lo(self) -> None:
        ip = [IP[0], {"ifname": "lo0-tunel", "flags": ["UP", "LOWER_UP"], "mtu": 1500, "operstate": "UP", "addr_info": []}]
        interfejsy = network._interfejsy(self.kontekst(wykonawca=lambda argv, czas_s: (0, json.dumps(ip))))
        self.assertIn("lo0-tunel", [i["nazwa"] for i in interfejsy])
        self.assertNotIn("lo", [i["nazwa"] for i in interfejsy])

    def test_peery_wireguard_z_nazwami(self) -> None:
        k = self.kontekst(wykonawca=self.wykonawca)
        stan = {"port": 51820, "peery": [
            {"adresy_dozwolone": ["10.77.0.10/32"], "punkt_koncowy": None, "ostatnie_uzgodnienie_s": 1790000000, "odebrano_b": 5, "wyslano_b": 6, "keepalive_s": 25},
            {"adresy_dozwolone": ["10.77.0.1/32"], "punkt_koncowy": "193.70.46.37:51820", "ostatnie_uzgodnienie_s": None, "odebrano_b": 0, "wyslano_b": 0, "keepalive_s": None},
            {"adresy_dozwolone": ["10.99.0.5/32"], "punkt_koncowy": None, "ostatnie_uzgodnienie_s": None, "odebrano_b": 0, "wyslano_b": 0, "keepalive_s": None},
        ]}
        with mock.patch("danaco_diagnostic.network.wireguard.odczytaj", return_value=stan):
            wynik = network._wireguard(k)
        self.assertTrue(wynik["jest"])
        self.assertEqual(wynik["port"], 51820)
        self.assertEqual([p["nazwa"] for p in wynik["peery"]], ["danaco-server", "komputer", None])
        komputer = wynik["peery"][1]
        self.assertEqual((komputer["adres"], komputer["ostatnie_uzgodnienie"], komputer["odebrano_b"]), ("10.77.0.10/32", "2026-09-21T14:13:20Z", 5))
        self.assertIsNone(wynik["peery"][0]["ostatnie_uzgodnienie"])

    def test_brak_wireguard(self) -> None:
        k = self.kontekst(wykonawca=self.wykonawca)
        with mock.patch("danaco_diagnostic.network.wireguard.odczytaj", return_value=None):
            self.assertEqual(network._wireguard(k), {"jest": False, "port": None, "peery": []})

    def test_sasiedzi_z_kontekstu(self) -> None:
        u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}])
        k = self.kontekst(u, wykonawca=self.wykonawca)
        self.assertEqual(network._sasiedzi(k)[0]["powod"], "Pierwsze sprawdzenie jeszcze trwa.")
        k.sasiedzi["danaco-server"] = {"droga": "ssh", "osiagalny": True, "opoznienie_ms": 3.5, "ostatni_kontakt": "2026-10-03T10:00:00Z", "powod": None}
        self.assertEqual(network._sasiedzi(k), [{"serwer": "danaco-server", "droga": "ssh", "osiagalny": True, "opoznienie_ms": 3.5, "ostatni_kontakt": "2026-10-03T10:00:00Z", "powod": None}])

    def test_monitoring_sieci_jest_opcjonalny_a_brak_pliku_nie_daje_bledu_ani_alarmu(self) -> None:
        self.assertIsNone(Siec().monitoring_json)
        u = ustawienia_probne(self.katalog, siec={"monitoring_json": str(self.katalog / "nie-ma" / "stan.json")})
        self.assertIsNone(network._monitoring(u, time.time()))
        k = self.kontekst(u, wykonawca=self.wykonawca)
        self.assertIsNone(network.zbierz(k)["monitoring_sieci"])

    def test_monitoring_sieci(self) -> None:
        plik = self.katalog / "stan.json"
        u = ustawienia_probne(self.katalog, siec={"monitoring_json": str(plik)})
        self.assertIsNone(network._monitoring(u, time.time()))
        plik.write_text(json.dumps({"wygenerowano": "2026-10-03T10:00:00Z", "sprawdzenia": [
            {"nazwa": "vRack ping", "stan": "dziala", "szczegoly": "0,4 ms", "inne": 1}, {"nazwa": "WG", "stan": "brak"}]}), encoding="utf-8")
        wynik = network._monitoring(u, time.time())
        self.assertTrue(wynik["dostepne"])
        self.assertEqual(wynik["wygenerowano"], "2026-10-03T10:00:00Z")
        self.assertEqual(wynik["sprawdzenia"], [{"nazwa": "vRack ping", "stan": "dziala", "szczegoly": "0,4 ms"}, {"nazwa": "WG", "stan": "brak", "szczegoly": None}])
        self.assertLess(wynik["wiek_s"], 5)
        plik.write_text("{", encoding="utf-8")
        self.assertIs(network._monitoring(u, time.time())["dostepne"], False)
        plik.write_text("[1]", encoding="utf-8")
        self.assertIs(network._monitoring(u, time.time())["dostepne"], False)

    def test_monitoring_z_pliku_obok_strony(self) -> None:
        u = ustawienia_probne(self.katalog)
        (self.katalog / "wyjscie").mkdir()
        (self.katalog / "wyjscie" / "siec.json").write_text(json.dumps({"sprawdzenia": [{"nazwa": "a", "stan": "dziala"}]}), encoding="utf-8")
        self.assertTrue(network._monitoring(u, time.time())["dostepne"])


if __name__ == "__main__":
    unittest.main()
