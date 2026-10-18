import socket
import struct
import threading
import unittest
from collections.abc import Callable

from danaco_diagnostic.dns_publiczny import TYP_A, TYP_AAAA, TYP_MX, BladDns, RekordMx, Resolwer, _odczytaj_nazwe, _zakoduj_nazwe

from .podstawa import FalszywyZegar


def _odpowiedz(zapytanie: bytes, rekordy: list[tuple[int, bytes]], kod: int = 0, ucieta: bool = False) -> bytes:
    """Odpowiedź z kopią pytania i rekordami zapisanymi ze wskaźnikiem kompresji na nazwę z pytania."""
    identyfikator = zapytanie[:2]
    flagi = 0x8180 | kod | (0x0200 if ucieta else 0)
    naglowek = identyfikator + struct.pack(">HHHHH", flagi, 1, len(rekordy), 0, 0)
    wynik = naglowek + zapytanie[12:]
    for typ, dane in rekordy:
        wynik += b"\xc0\x0c" + struct.pack(">HHIH", typ, 1, 60, len(dane)) + dane
    return wynik


class SerwerDns:
    """Serwer DNS na UDP (i TCP) w pętli zwrotnej, odpowiadający według funkcji `odpowiedz(zapytanie_udp, przez_tcp)`."""

    def __init__(self, odpowiedz: Callable[[bytes, bool], bytes | None]) -> None:
        self.odpowiedz = odpowiedz
        self.zapytania = 0
        # Port UDP wybiera system, a ten sam numer TCP może być już zajęty (inne procesy na serwerze), więc losowanie się powtarza.
        for _ in range(50):
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp.bind(("127.0.0.1", 0))
            self.port = self.udp.getsockname()[1]
            self.tcp = socket.socket()
            self.tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                self.tcp.bind(("127.0.0.1", self.port))
                break
            except OSError:
                self.tcp.close()
                self.udp.close()
        else:
            raise OSError("Nie udało się zająć wspólnego numeru portu UDP i TCP.")
        self.tcp.listen(2)
        self.zatrzymano = False
        self.watki = [threading.Thread(target=self._udp, daemon=True), threading.Thread(target=self._tcp, daemon=True)]
        for w in self.watki:
            w.start()

    def _udp(self) -> None:
        while not self.zatrzymano:
            try:
                dane, adres = self.udp.recvfrom(512)
            except OSError:
                return
            self.zapytania += 1
            wynik = self.odpowiedz(dane, False)
            if wynik is not None:
                self.udp.sendto(wynik, adres)

    def _tcp(self) -> None:
        while not self.zatrzymano:
            try:
                polaczenie, _ = self.tcp.accept()
            except OSError:
                return
            with polaczenie:
                dlugosc = struct.unpack(">H", polaczenie.recv(2))[0]
                dane = polaczenie.recv(dlugosc)
                wynik = self.odpowiedz(dane, True)
                if wynik is not None:
                    polaczenie.sendall(struct.pack(">H", len(wynik)) + wynik)

    def zatrzymaj(self) -> None:
        self.zatrzymano = True
        self.udp.close()
        self.tcp.close()


def _typ_pytania(zapytanie: bytes) -> int:
    _, pozycja = _odczytaj_nazwe(zapytanie, 12)
    return struct.unpack(">H", zapytanie[pozycja:pozycja + 2])[0]


class TestResolwera(unittest.TestCase):
    def serwer(self, odpowiedz: Callable[[bytes, bool], bytes | None]) -> SerwerDns:
        serwer = SerwerDns(odpowiedz)
        self.addCleanup(serwer.zatrzymaj)
        return serwer

    def test_rekordy_a_aaaa_i_mx_ze_wskaznikiem_kompresji(self) -> None:
        mx = struct.pack(">H", 10) + _zakoduj_nazwe("mail.przyklad.pl")

        def odpowiedz(zapytanie: bytes, _: bool) -> bytes:
            typ = _typ_pytania(zapytanie)
            dane = {TYP_A: [(TYP_A, bytes([5, 39, 69, 152]))], TYP_AAAA: [(TYP_AAAA, bytes(15) + b"\x01")], TYP_MX: [(TYP_MX, mx)]}[typ]
            return _odpowiedz(zapytanie, dane)
        serwer = self.serwer(odpowiedz)
        resolwer = Resolwer(("127.0.0.1",), port=serwer.port)
        self.assertEqual(resolwer.rozwiaz("przyklad.pl", "A"), ["5.39.69.152"])
        self.assertEqual(resolwer.rozwiaz("przyklad.pl", "AAAA"), ["::1"])
        self.assertEqual(resolwer.rozwiaz("przyklad.pl", "MX"), [RekordMx(10, "mail.przyklad.pl")])

    def test_brak_nazwy_to_pusta_lista_a_blad_resolwera_to_wyjatek(self) -> None:
        serwer = self.serwer(lambda zapytanie, _: _odpowiedz(zapytanie, [], kod=3))
        self.assertEqual(Resolwer(("127.0.0.1",), port=serwer.port).rozwiaz("nie-ma.pl", "A"), [])
        awaria = self.serwer(lambda zapytanie, _: _odpowiedz(zapytanie, [], kod=2))
        with self.assertRaises(BladDns):
            Resolwer(("127.0.0.1",), port=awaria.port).rozwiaz("przyklad.pl", "A")

    def test_ucieta_odpowiedz_udp_jest_powtorzona_przez_tcp(self) -> None:
        def odpowiedz(zapytanie: bytes, tcp: bool) -> bytes:
            if not tcp:
                return _odpowiedz(zapytanie, [], ucieta=True)
            return _odpowiedz(zapytanie, [(TYP_A, bytes([1, 2, 3, 4]))])
        serwer = self.serwer(odpowiedz)
        self.assertEqual(Resolwer(("127.0.0.1",), port=serwer.port).rozwiaz("przyklad.pl", "A"), ["1.2.3.4"])

    def test_odpowiedz_zostaje_w_pamieci_podrecznej_a_brak_odpowiedzi_to_wyjatek(self) -> None:
        milczacy = self.serwer(lambda zapytanie, _: None)
        dzialajacy = self.serwer(lambda zapytanie, _: _odpowiedz(zapytanie, [(TYP_A, bytes([9, 9, 9, 9]))]))
        zegar = FalszywyZegar(0.0)
        resolwer = Resolwer(("127.0.0.1",), czas_s=0.3, zegar=zegar, port=dzialajacy.port)
        self.assertEqual(resolwer.rozwiaz("przyklad.pl", "A"), ["9.9.9.9"])
        self.assertEqual(resolwer.rozwiaz("przyklad.pl", "A"), ["9.9.9.9"])
        self.assertEqual(dzialajacy.zapytania, 1)
        zegar.przesun(120)
        resolwer.rozwiaz("przyklad.pl", "A")
        self.assertEqual(dzialajacy.zapytania, 2)
        with self.assertRaises(BladDns):
            Resolwer(("127.0.0.1",), czas_s=0.2, port=milczacy.port).rozwiaz("przyklad.pl", "A")

    def test_stare_wpisy_pamieci_podrecznej_sa_usuwane_przy_zapisie_nowego(self) -> None:
        """Pamięć podręczna nie rośnie o każdą nową parę (nazwa, typ): wpisy starsze niż ważność znikają (A01-39)."""
        serwer = self.serwer(lambda zapytanie, _: _odpowiedz(zapytanie, [(TYP_A, bytes([9, 9, 9, 9]))]))
        zegar = FalszywyZegar(0.0)
        resolwer = Resolwer(("127.0.0.1",), zegar=zegar, port=serwer.port)
        for nazwa in ("a.przyklad.pl", "b.przyklad.pl", "c.przyklad.pl"):
            resolwer.rozwiaz(nazwa, "A")
        self.assertEqual(len(resolwer._podreczna), 3)
        zegar.przesun(120)
        resolwer.rozwiaz("d.przyklad.pl", "A")
        self.assertEqual(list(resolwer._podreczna), [("d.przyklad.pl", "A")])

    def test_odpowiedz_podrobiona_z_innego_adresu_nie_wyprzedza_prawdziwej(self) -> None:
        """Odpowiedź UDP jest przyjmowana tylko od resolwera, któremu wysłano pytanie (A01-39)."""
        prawdziwy = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        podszywacz = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(prawdziwy.close)
        self.addCleanup(podszywacz.close)
        prawdziwy.bind(("127.0.0.1", 0))
        prawdziwy.settimeout(5)
        try:
            podszywacz.bind(("127.0.0.2", 0))
        except OSError:
            self.skipTest("Brak drugiego adresu pętli zwrotnej (127.0.0.2) do podrobienia nadawcy.")

        def obsluz() -> None:
            zapytanie, klient = prawdziwy.recvfrom(512)
            podszywacz.sendto(_odpowiedz(zapytanie, [(TYP_A, bytes([6, 6, 6, 6]))]), klient)
            prawdziwy.sendto(_odpowiedz(zapytanie, [(TYP_A, bytes([1, 1, 1, 1]))]), klient)
        watek = threading.Thread(target=obsluz, daemon=True)
        watek.start()
        self.assertEqual(Resolwer(("127.0.0.1",), czas_s=2.0, port=prawdziwy.getsockname()[1]).rozwiaz("przyklad.pl", "A"), ["1.1.1.1"])
        watek.join(5)

    def test_nazwa_z_petla_wskaznikow_nie_zawiesza_odczytu(self) -> None:
        with self.assertRaises(BladDns):
            _odczytaj_nazwe(b"\x00" * 12 + b"\xc0\x0c", 12)
