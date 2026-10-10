import json
import socket
import threading
import unittest

from danaco_diagnostic import porty_dockera
from danaco_diagnostic.kontekst import Kontekst

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne

WPISY_DOCKERA = [
    {"Id": "a" * 64, "Names": ["/nexus-caddy-1"], "Labels": {"com.docker.compose.project": "nexus"}, "Ports": [
        {"IP": "0.0.0.0", "PrivatePort": 443, "PublicPort": 443, "Type": "tcp"}, {"IP": "::", "PrivatePort": 443, "PublicPort": 443, "Type": "tcp"},
        {"IP": "127.0.0.1", "PrivatePort": 2019, "PublicPort": 2019, "Type": "tcp"}]},
    {"Id": "b" * 64, "Names": ["/nexus-postgres-1"], "Labels": {}, "Ports": [{"PrivatePort": 5432, "Type": "tcp"}]},
    {"Id": "c" * 64, "Names": ["/nexus-vpn-1"], "Labels": {}, "Ports": [{"IP": "10.77.0.2", "PrivatePort": 8080, "PublicPort": 8081, "Type": "tcp"}, {"IP": "93.184.216.34", "PrivatePort": 53, "PublicPort": 53, "Type": "udp"}]},
]


class TestPortowDockera(unittest.TestCase):
    def test_zasiegi_adresow(self) -> None:
        self.assertEqual([porty_dockera.zasieg_adresu(a) for a in ("0.0.0.0", "::", "", "127.0.0.1", "::1", "10.77.0.2", "93.184.216.34", "zly")],
                         ["swiat", "swiat", "swiat", "lokalnie", "lokalnie", "siec-prywatna", "adres", "adres"])

    def test_wiersze_porow_ipv4_i_ipv6_lacza_sie_i_sa_posortowane_od_najszerszego_zasiegu(self) -> None:
        wiersze = porty_dockera.porty_kontenerow(WPISY_DOCKERA)
        self.assertEqual([(w["kontener"], w["port_hosta"], w["zasieg"], w["omija_zapore"]) for w in wiersze], [
            ("nexus-caddy-1", 443, "swiat", True), ("nexus-vpn-1", 8081, "siec-prywatna", True), ("nexus-vpn-1", 53, "adres", True), ("nexus-caddy-1", 2019, "lokalnie", False)])
        self.assertEqual(wiersze[0]["adresy"], ["0.0.0.0", "::"])
        self.assertEqual(wiersze[0]["projekt"], "nexus")

    def test_porty_wewnetrzne_bez_publikacji_sa_pomijane(self) -> None:
        self.assertEqual(porty_dockera.porty_kontenerow([WPISY_DOCKERA[1]]), [])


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
                tresc = json.dumps(WPISY_DOCKERA).encode()
                polaczenie.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: " + str(len(tresc)).encode() + b"\r\n\r\n" + tresc)

    def test_odczyt_przez_gniazdo(self) -> None:
        dane = porty_dockera.odczytaj(Kontekst(self.u, korzen=self.katalog))
        self.assertTrue(dane["dostepny"])
        self.assertEqual(dane["porty"][0]["port_hosta"], 443)

    def test_brak_gniazda(self) -> None:
        dane = porty_dockera.odczytaj(Kontekst(self.u, korzen=self.katalog / "nie-ma"))
        self.assertEqual((dane["dostepny"], dane["powod"], dane["porty"]), (False, porty_dockera.POWOD_BRAKU_DOCKERA, []))


if __name__ == "__main__":
    unittest.main()
