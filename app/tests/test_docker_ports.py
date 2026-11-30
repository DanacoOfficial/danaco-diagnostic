# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import socket
import threading
import unittest

from danaco_diagnostic import docker_ports
from danaco_diagnostic.context import Kontekst

from .base import PrzypadekZKatalogiem, ustawienia_probne
from .management_helpers import polecenie_wewnetrzne

WPISY_DOCKERA = [
    {"Id": "a" * 64, "Names": ["/nexus-caddy-1"], "Labels": {"com.docker.compose.project": "nexus"}, "Ports": [
        {"IP": "0.0.0.0", "PrivatePort": 443, "PublicPort": 443, "Type": "tcp"}, {"IP": "::", "PrivatePort": 443, "PublicPort": 443, "Type": "tcp"},
        {"IP": "127.0.0.1", "PrivatePort": 2019, "PublicPort": 2019, "Type": "tcp"}]},
    {"Id": "b" * 64, "Names": ["/nexus-postgres-1"], "Labels": {}, "Ports": [{"PrivatePort": 5432, "Type": "tcp"}]},
    {"Id": "c" * 64, "Names": ["/nexus-vpn-1"], "Labels": {}, "Ports": [{"IP": "10.77.0.2", "PrivatePort": 8080, "PublicPort": 8081, "Type": "tcp"}, {"IP": "93.184.216.34", "PrivatePort": 53, "PublicPort": 53, "Type": "udp"}]},
]


class TestPortowDockera(unittest.TestCase):
    def test_zasiegi_adresow(self) -> None:
        self.assertEqual([docker_ports.zasieg_adresu(a) for a in ("0.0.0.0", "::", "", "127.0.0.1", "::1", "10.77.0.2", "93.184.216.34", "zly")],
                         ["swiat", "swiat", "swiat", "lokalnie", "lokalnie", "siec-prywatna", "adres", "adres"])

    def test_wiersze_porow_ipv4_i_ipv6_lacza_sie_i_sa_posortowane_od_najszerszego_zasiegu(self) -> None:
        wiersze = docker_ports.porty_kontenerow(WPISY_DOCKERA)
        self.assertEqual([(w["kontener"], w["port_hosta"], w["zasieg"], w["omija_zapore"]) for w in wiersze], [
            ("nexus-caddy-1", 443, "swiat", True), ("nexus-vpn-1", 8081, "siec-prywatna", True), ("nexus-vpn-1", 53, "adres", True), ("nexus-caddy-1", 2019, "lokalnie", False)])
        self.assertEqual(wiersze[0]["adresy"], ["0.0.0.0", "::"])
        self.assertEqual(wiersze[0]["projekt"], "nexus")

    def test_porty_wewnetrzne_bez_publikacji_sa_pomijane(self) -> None:
        self.assertEqual(docker_ports.porty_kontenerow([WPISY_DOCKERA[1]]), [])


REGULY_DANACO_ZAPORA_DOCKER = """-N DOCKER-USER
-A DOCKER-USER -i enp6s0 -m conntrack --ctstate RELATED,ESTABLISHED -j RETURN
-A DOCKER-USER -i enp6s0 -j DROP
"""


class TestOdczytuOdcietychInterfejsow(unittest.TestCase):
    def odciete(self, reguly: str) -> list[str]:
        return docker_ports.interfejsy_odciete(reguly)

    def test_reguly_danaco_zapora_docker_odcinaja_interfejs_publiczny(self) -> None:
        self.assertEqual(self.odciete(REGULY_DANACO_ZAPORA_DOCKER), ["enp6s0"])

    def test_odrzucenie_zamiast_porzucenia_tez_odcina(self) -> None:
        reguly = "-A DOCKER-USER -i enp6s0 -j REJECT --reject-with icmp-port-unreachable\n"
        self.assertEqual(self.odciete(reguly), ["enp6s0"])

    def test_regula_bez_interfejsu_odcina_wszystkie(self) -> None:
        self.assertEqual(self.odciete("-A DOCKER-USER -j DROP\n"), [docker_ports.WSZYSTKIE_INTERFEJSY])

    def test_puste_i_domyslne_reguly_nie_odcinaja_niczego(self) -> None:
        self.assertEqual(self.odciete("-N DOCKER-USER\n-A DOCKER-USER -j RETURN\n"), [])
        self.assertEqual(self.odciete(""), [])

    def test_wyjatek_przed_odcieciem_zostawia_interfejs_otwarty(self) -> None:
        przepuszczenie_portu = "-A DOCKER-USER -i enp6s0 -p tcp --dport 443 -j ACCEPT\n-A DOCKER-USER -i enp6s0 -j DROP\n"
        przejscie_do_lancucha = "-A DOCKER-USER -i enp6s0 -j WLASNY-LANCUCH\n-A DOCKER-USER -i enp6s0 -j DROP\n"
        przepuszczenie_wszystkiego = "-A DOCKER-USER -j RETURN\n-A DOCKER-USER -i enp6s0 -j DROP\n"
        for nazwa, reguly in (("port", przepuszczenie_portu), ("lancuch", przejscie_do_lancucha), ("wszystko", przepuszczenie_wszystkiego)):
            with self.subTest(nazwa):
                self.assertEqual(self.odciete(reguly), [])

    def test_wyjatek_po_odcieciu_nie_cofa_odciecia(self) -> None:
        self.assertEqual(self.odciete("-A DOCKER-USER -i enp6s0 -j DROP\n-A DOCKER-USER -j RETURN\n"), ["enp6s0"])

    def test_odciecie_czesciowe_nie_liczy_sie(self) -> None:
        czesciowe = (
            "-A DOCKER-USER -i enp6s0 -p tcp -j DROP\n",
            "-A DOCKER-USER -i enp6s0 -s 198.51.100.0/24 -j DROP\n",
            "-A DOCKER-USER ! -i enp7s0 -j DROP\n",
            "-A DOCKER-USER -i enp6s0 -m conntrack --ctstate NEW -j DROP\n",
        )
        for reguly in czesciowe:
            with self.subTest(reguly=reguly):
                self.assertEqual(self.odciete(reguly), [])

    def test_dziennik_i_komentarz_nie_przeszkadzaja(self) -> None:
        reguly = ("-A DOCKER-USER -i enp6s0 -j LOG --log-prefix \"docker \"\n"
                  "-A DOCKER-USER -i enp6s0 -m comment --comment \"odciecie\" -j DROP\n")
        self.assertEqual(self.odciete(reguly), ["enp6s0"])

    def test_niepoprawny_wiersz_jest_pomijany(self) -> None:
        self.assertEqual(self.odciete("-A DOCKER-USER -i \"enp6s0 -j DROP\n" + REGULY_DANACO_ZAPORA_DOCKER), ["enp6s0"])


ODCIETE_PUBLICZNY = {"ipv4": ["enp6s0"], "ipv6": ["enp6s0"]}


class TestZasieguZZapora(unittest.TestCase):
    def wiersze(self, odciete: dict[str, list[str]]) -> dict[tuple[str, int], dict]:
        wynik = docker_ports.porty_kontenerow(WPISY_DOCKERA, odciete, "enp6s0")
        return {(w["kontener"], w["port_hosta"]): w for w in wynik}

    def test_port_na_wszystkich_adresach_za_zapora_jest_tylko_w_sieci_prywatnej(self) -> None:
        caddy = self.wiersze(ODCIETE_PUBLICZNY)[("nexus-caddy-1", 443)]
        self.assertEqual((caddy["zasieg"], caddy["zasieg_opublikowany"], caddy["omija_zapore"], caddy["odciety_przez_zapore_docker"]),
                         ("siec-prywatna", "swiat", False, True))

    def test_adres_publiczny_za_zapora_jest_tylko_w_sieci_prywatnej(self) -> None:
        dns = self.wiersze(ODCIETE_PUBLICZNY)[("nexus-vpn-1", 53)]
        self.assertEqual((dns["zasieg"], dns["zasieg_opublikowany"], dns["omija_zapore"]), ("siec-prywatna", "adres", False))

    def test_port_w_sieci_prywatnej_i_lokalny_zostaja_bez_zmian(self) -> None:
        wiersze = self.wiersze(ODCIETE_PUBLICZNY)
        vpn = wiersze[("nexus-vpn-1", 8081)]
        self.assertEqual((vpn["zasieg"], vpn["omija_zapore"], vpn["odciety_przez_zapore_docker"]), ("siec-prywatna", True, False))
        lokalny = wiersze[("nexus-caddy-1", 2019)]
        self.assertEqual((lokalny["zasieg"], lokalny["omija_zapore"], lokalny["odciety_przez_zapore_docker"]), ("lokalnie", False, False))

    def test_odciecie_tylko_ipv4_zostawia_ipv6_otwarte(self) -> None:
        caddy = self.wiersze({"ipv4": ["enp6s0"], "ipv6": []})[("nexus-caddy-1", 443)]
        self.assertEqual((caddy["zasieg"], caddy["omija_zapore"], caddy["odciety_przez_zapore_docker"]), ("swiat", True, False))

    def test_odciecie_innego_interfejsu_nie_zmienia_zasiegu(self) -> None:
        caddy = self.wiersze({"ipv4": ["enp7s0"], "ipv6": ["enp7s0"]})[("nexus-caddy-1", 443)]
        self.assertEqual((caddy["zasieg"], caddy["omija_zapore"]), ("swiat", True))

    def test_odciecie_wszystkich_interfejsow_zostawia_tylko_serwer(self) -> None:
        wszystkie = {"ipv4": [docker_ports.WSZYSTKIE_INTERFEJSY], "ipv6": [docker_ports.WSZYSTKIE_INTERFEJSY]}
        self.assertEqual({k: (w["zasieg"], w["omija_zapore"]) for k, w in self.wiersze(wszystkie).items()},
                         {k: ("lokalnie", False) for k in (("nexus-caddy-1", 443), ("nexus-vpn-1", 8081), ("nexus-vpn-1", 53), ("nexus-caddy-1", 2019))})

    def test_bez_odczytanych_regul_zasieg_jest_taki_jak_opublikowany(self) -> None:
        caddy = docker_ports.porty_kontenerow(WPISY_DOCKERA)[0]
        self.assertEqual((caddy["zasieg"], caddy["zasieg_opublikowany"], caddy["omija_zapore"]), ("swiat", "swiat", True))

    def test_nieznany_interfejs_publiczny_nie_zmienia_zasiegu(self) -> None:
        wynik = docker_ports.porty_kontenerow(WPISY_DOCKERA, ODCIETE_PUBLICZNY, None)
        self.assertEqual(wynik[0]["zasieg"], "swiat")


class TestOdczytuZGniazda(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        sciezka = self.katalog / "var/run/docker.sock"
        sciezka.parent.mkdir(parents=True)
        self.gniazdo = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.gniazdo.bind(str(sciezka))
        self.gniazdo.listen(4)
        threading.Thread(target=self._obsluz, daemon=True).start()
        self.addCleanup(self.gniazdo.close)
        self.u = ustawienia_probne(self.katalog)
        self.polecenia: list[list[str]] = []
        self.wpisy = WPISY_DOCKERA
        self.reguly = {"iptables": (0, REGULY_DANACO_ZAPORA_DOCKER), "ip6tables": (0, REGULY_DANACO_ZAPORA_DOCKER)}

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        wewnetrzne = polecenie_wewnetrzne(argv)
        self.polecenia.append(wewnetrzne)
        if wewnetrzne[1:] == ["-S", "DOCKER-USER"] and wewnetrzne[0] in self.reguly:
            return self.reguly[wewnetrzne[0]]
        self.fail(f"nieoczekiwane polecenie {wewnetrzne}")

    def kontekst(self) -> Kontekst:
        return Kontekst(self.u, korzen=self.katalog, wykonawca=self.wykonawca)

    def _obsluz(self) -> None:
        while True:
            try:
                polaczenie, _ = self.gniazdo.accept()
            except OSError:
                return
            with polaczenie:
                zadanie = polaczenie.makefile("rb")
                zadanie.readline()
                while zadanie.readline().strip():
                    pass
                tresc = json.dumps(self.wpisy).encode()
                polaczenie.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: " + str(len(tresc)).encode() + b"\r\n\r\n" + tresc)

    def test_odczyt_przez_gniazdo(self) -> None:
        dane = docker_ports.odczytaj(self.kontekst())
        self.assertTrue(dane["dostepny"])
        self.assertEqual({w["port_hosta"] for w in dane["porty"]}, {443, 8081, 53, 2019})

    def test_reguly_zapory_docker_obnizaja_zasieg_portow_na_wszystkich_adresach(self) -> None:
        dane = docker_ports.odczytaj(self.kontekst())
        self.assertEqual(dane["zapora_docker"], {
            "odczytano": True, "powod": None, "interfejs_publiczny": "enp6s0", "interfejsy": {"ipv4": ["enp6s0"], "ipv6": ["enp6s0"]},
        })
        zasiegi = {(w["port_hosta"], w["protokol"]): (w["zasieg"], w["omija_zapore"]) for w in dane["porty"]}
        self.assertEqual(zasiegi, {(443, "tcp"): ("siec-prywatna", False), (8081, "tcp"): ("siec-prywatna", True),
                                   (53, "udp"): ("siec-prywatna", False), (2019, "tcp"): ("lokalnie", False)})
        self.assertEqual(sorted(self.polecenia), [["ip6tables", "-S", "DOCKER-USER"], ["iptables", "-S", "DOCKER-USER"]])

    def test_brak_regul_ipv6_zostawia_porty_ipv6_otwarte(self) -> None:
        self.reguly["ip6tables"] = (1, "ip6tables: No chain/target/match by that name.")
        dane = docker_ports.odczytaj(self.kontekst())
        self.assertEqual(dane["zapora_docker"]["interfejsy"], {"ipv4": ["enp6s0"], "ipv6": []})
        self.assertTrue(dane["zapora_docker"]["odczytano"])
        self.assertEqual((dane["porty"][0]["port_hosta"], dane["porty"][0]["zasieg"]), (443, "swiat"))

    def test_nieudany_odczyt_regul_nie_obniza_zasiegu_i_podaje_powod(self) -> None:
        self.reguly = {"iptables": (127, "iptables: not found"), "ip6tables": (127, "ip6tables: not found")}
        dane = docker_ports.odczytaj(self.kontekst())
        self.assertFalse(dane["zapora_docker"]["odczytano"])
        self.assertIn("DOCKER-USER", dane["zapora_docker"]["powod"])
        self.assertEqual((dane["porty"][0]["zasieg"], dane["porty"][0]["omija_zapore"]), ("swiat", True))

    def test_reguly_nie_sa_czytane_gdy_zaden_port_nie_wychodzi_poza_serwer(self) -> None:
        self.wpisy = [{"Id": "d" * 64, "Names": ["/nexus-admin-1"], "Labels": {}, "Ports": [{"IP": "127.0.0.1", "PrivatePort": 2019, "PublicPort": 2019, "Type": "tcp"}]}]
        dane = docker_ports.odczytaj(self.kontekst())
        self.assertEqual(self.polecenia, [])
        self.assertFalse(dane["zapora_docker"]["odczytano"])
        self.assertEqual([(w["port_hosta"], w["zasieg"]) for w in dane["porty"]], [(2019, "lokalnie")])


if __name__ == "__main__":
    unittest.main()
