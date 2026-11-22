# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import datetime
import http.server
import socket
import ssl
import threading
import types
import unittest
from collections.abc import Callable
from unittest import mock

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from danaco_diagnostic import page_probes
from danaco_diagnostic.page_targets import Cel
from danaco_diagnostic.page_probes import Wynik
from danaco_diagnostic.settings import Strony

from .base import LIMIT_AWARYJNY_S, PrzypadekZKatalogiem

HOST = "strona.test"


def certyfikat(nazwa: str, dni: float) -> tuple[bytes, bytes]:
    """Samopodpisany certyfikat z podanym czasem ważności (ujemny: już wygasły), z rozszerzeniami wymaganymi przez ścisłą weryfikację."""
    klucz = ec.generate_private_key(ec.SECP256R1())
    teraz = datetime.datetime.now(datetime.timezone.utc)
    podmiot = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, nazwa)])
    certyfikat_x509 = (
        x509.CertificateBuilder().subject_name(podmiot).issuer_name(podmiot).public_key(klucz.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(teraz - datetime.timedelta(days=30)).not_valid_after(teraz + datetime.timedelta(days=dni, hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(nazwa)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(True, False, False, False, False, True, False, False, False), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(klucz.public_key()), critical=False)
        .sign(klucz, hashes.SHA256())
    )
    return (
        certyfikat_x509.public_bytes(serialization.Encoding.PEM),
        klucz.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()),
    )


class FalszywyResolwer:
    def __init__(self, a: list[str] | None = None, blad: bool = False) -> None:
        self.a, self.blad = ["127.0.0.1"] if a is None else a, blad

    def rozwiaz(self, nazwa: str, typ: str) -> list:
        if self.blad:
            from danaco_diagnostic.public_dns import BladDns
            raise BladDns("brak odpowiedzi")
        return list(self.a) if typ == "A" else []


class PrzypadekZSerwerami(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.ust = Strony(wlaczone=True, limit_czasu_s=2.0, odstep_poczty_s=0.0)
        # Gniazdo „milczące” trzyma połączenie bez odpowiedzi do końca testu (a nie przez stałe 1,5 s), więc opóźnienia planisty
        # przy obciążonym serwerze nie dają odpowiedzi ani zerwania połączenia przed limitem czasu sondy.
        self.cisza = threading.Event()
        self.addCleanup(self.cisza.set)

    def kontekst_serwera(self, nazwa: str, dni: float) -> tuple[ssl.SSLContext, bytes]:
        pem, klucz = certyfikat(nazwa, dni)
        plik_cert, plik_klucz = self.katalog / f"{nazwa}-{dni}.pem", self.katalog / f"{nazwa}-{dni}.key"
        plik_cert.write_bytes(pem)
        plik_klucz.write_bytes(klucz)
        kontekst = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        kontekst.load_cert_chain(plik_cert, plik_klucz)
        return kontekst, pem

    def zaufaj(self, pem: bytes | None) -> None:
        def kontekst_klienta() -> ssl.SSLContext:
            kontekst = ssl.create_default_context(cadata=pem.decode()) if pem else ssl.create_default_context()
            kontekst.minimum_version = ssl.TLSVersion.TLSv1_2
            return kontekst
        zaslepka = mock.patch.object(page_probes, "_kontekst_tls", kontekst_klienta)
        zaslepka.start()
        self.addCleanup(zaslepka.stop)

    def nasluch(self, obsluga: Callable[[socket.socket], None]) -> int:
        """Gniazdo nasłuchujące w pętli zwrotnej; każde połączenie obsługuje `obsluga` w osobnym wątku. Zwraca port."""
        gniazdo = socket.socket()
        gniazdo.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        gniazdo.bind(("127.0.0.1", 0))
        gniazdo.listen(8)
        self.addCleanup(gniazdo.close)

        def petla() -> None:
            while True:
                try:
                    polaczenie, _ = gniazdo.accept()
                except OSError:
                    return

                def obsluz(p: socket.socket = polaczenie) -> None:
                    try:
                        obsluga(p)
                    except (OSError, ssl.SSLError):
                        pass
                    finally:
                        p.close()
                threading.Thread(target=obsluz, daemon=True).start()
        threading.Thread(target=petla, daemon=True).start()
        return gniazdo.getsockname()[1]


class TestStronyHttps(PrzypadekZSerwerami):
    def serwer_https(self, kontekst: ssl.SSLContext, kod: int = 200, lokalizacja: str | None = None, tresc: bytes = b"") -> tuple[int, list[dict]]:
        zadania: list[dict] = []

        class Obsluga(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                zadania.append({"sciezka": self.path, "naglowki": dict(self.headers)})
                self.send_response(kod)
                if lokalizacja:
                    self.send_header("Location", lokalizacja)
                self.send_header("Content-Length", str(len(tresc)))
                self.end_headers()
                self.wfile.write(tresc)

            def log_message(self, *_: object) -> None:
                return

        serwer = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Obsluga)
        serwer.socket = kontekst.wrap_socket(serwer.socket, server_side=True)
        threading.Thread(target=serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(serwer.server_close)
        self.addCleanup(serwer.shutdown)
        return serwer.server_address[1], zadania

    def cel(self, port: int, **pola) -> Cel:
        return Cel(id=f"https:{HOST}", nazwa=HOST, typ="https", grupa="witryny", rodzaj="witryna", host=HOST, serwer="danaco-nexus", port=port, **pola)

    def test_poprawna_strona_zwraca_kod_czas_i_dni_waznosci_certyfikatu(self) -> None:
        kontekst, pem = self.kontekst_serwera(HOST, 40)
        self.zaufaj(pem)
        port, zadania = self.serwer_https(kontekst)
        wynik = page_probes.sprawdz(self.cel(port), FalszywyResolwer(), self.ust, "diagnostyka.test")
        self.assertIsNone(wynik.blad)
        self.assertEqual(wynik.kod, 200)
        self.assertIn(wynik.certyfikat_dni, (40,))
        self.assertGreaterEqual(wynik.czas_ms, 0)
        self.assertEqual(zadania[0]["naglowki"]["User-Agent"], "danaco-diagnostic")
        self.assertEqual(zadania[0]["naglowki"]["Host"].split(":")[0], HOST)
        self.assertEqual(page_probes.ocen(self.cel(port), wynik, self.ust).stan, "ok")

    def test_przekierowanie_nie_jest_wykonywane_i_lokalizacja_jest_porownywana(self) -> None:
        kontekst, pem = self.kontekst_serwera(HOST, 40)
        self.zaufaj(pem)
        port, _ = self.serwer_https(kontekst, 301, "https://www.strona.test/")
        zgodny = self.cel(port, kody=(301,), przekierowanie="https://www.strona.test/")
        wynik = page_probes.sprawdz(zgodny, FalszywyResolwer(), self.ust, "x.test")
        self.assertEqual((wynik.kod, wynik.lokalizacja), (301, "https://www.strona.test/"))
        self.assertEqual(page_probes.ocen(zgodny, wynik, self.ust).stan, "ok")
        inny = self.cel(port, kody=(301,), przekierowanie="https://inna.test/")
        ocena = page_probes.ocen(inny, wynik, self.ust)
        self.assertEqual(ocena.stan, "uwaga")
        self.assertIn("przekierowuje na https://www.strona.test/", ocena.powod)

    def test_bardzo_dlugi_adres_przekierowania_jest_uciety(self) -> None:
        kontekst, pem = self.kontekst_serwera(HOST, 40)
        self.zaufaj(pem)
        port, _ = self.serwer_https(kontekst, 302, "https://www.strona.test/" + "a" * 5000)
        wynik = page_probes.sprawdz(self.cel(port, kody=(302,)), FalszywyResolwer(), self.ust, "x.test")
        self.assertEqual(len(wynik.lokalizacja or ""), page_probes.MAKS_LOKALIZACJA_ZNAKOW)

    def test_fragment_tresci_jest_wyszukiwany_tylko_gdy_cel_go_wymaga(self) -> None:
        kontekst, pem = self.kontekst_serwera(HOST, 40)
        self.zaufaj(pem)
        port, _ = self.serwer_https(kontekst, 200, None, b"<html>Strona Danaco</html>")
        znaleziony = page_probes.sprawdz(self.cel(port, tresc="Danaco"), FalszywyResolwer(), self.ust, "x.test")
        brakujacy = page_probes.sprawdz(self.cel(port, tresc="Nieobecny"), FalszywyResolwer(), self.ust, "x.test")
        self.assertIs(znaleziony.tresc_znaleziona, True)
        self.assertIs(brakujacy.tresc_znaleziona, False)
        self.assertEqual(page_probes.ocen(self.cel(port, tresc="Nieobecny"), brakujacy, self.ust).stan, "uwaga")
        self.assertIsNone(page_probes.sprawdz(self.cel(port), FalszywyResolwer(), self.ust, "x.test").tresc_znaleziona)

    def test_blad_certyfikatu_wygasly_inna_nazwa_i_niezaufany(self) -> None:
        kontekst, pem = self.kontekst_serwera(HOST, -3)
        self.zaufaj(pem)
        port, _ = self.serwer_https(kontekst)
        self.assertEqual(page_probes.sprawdz(self.cel(port), FalszywyResolwer(), self.ust, "x.test").blad, "tls-wygasl")
        kontekst2, pem2 = self.kontekst_serwera("inna.test", 40)
        self.zaufaj(pem2)
        port2, _ = self.serwer_https(kontekst2)
        self.assertEqual(page_probes.sprawdz(self.cel(port2), FalszywyResolwer(), self.ust, "x.test").blad, "tls-nazwa")
        kontekst3, _ = self.kontekst_serwera(HOST, 40)
        self.zaufaj(None)
        port3, _ = self.serwer_https(kontekst3)
        self.assertEqual(page_probes.sprawdz(self.cel(port3), FalszywyResolwer(), self.ust, "x.test").blad, "tls-zaufanie")

    def test_odmowa_polaczenia_brak_odpowiedzi_i_brak_adresu_w_dns(self) -> None:
        with socket.socket() as wolne:
            wolne.bind(("127.0.0.1", 0))
            port_zamkniety = wolne.getsockname()[1]
        self.assertEqual(page_probes.sprawdz(self.cel(port_zamkniety), FalszywyResolwer(), self.ust, "x.test").blad, "odmowa")
        port_milczacy = self.nasluch(lambda p: self.cisza.wait(LIMIT_AWARYJNY_S))
        ust = Strony(wlaczone=True, limit_czasu_s=0.3)
        self.assertEqual(page_probes.sprawdz(self.cel(port_milczacy), FalszywyResolwer(), ust, "x.test").blad, "limit-czasu")
        self.assertEqual(page_probes.sprawdz(self.cel(1), FalszywyResolwer([]), self.ust, "x.test").blad, "dns-brak")
        self.assertEqual(page_probes.sprawdz(self.cel(1), FalszywyResolwer(blad=True), self.ust, "x.test").blad, "dns-blad")

    def test_zgodnosc_dns_z_adresami_serwera_i_dopuszczonymi_sieciami(self) -> None:
        kontekst, pem = self.kontekst_serwera(HOST, 40)
        self.zaufaj(pem)
        port, _ = self.serwer_https(kontekst)
        zgodny = page_probes.sprawdz(self.cel(port, adresy_oczekiwane=("127.0.0.1",)), FalszywyResolwer(), self.ust, "x.test")
        self.assertIs(zgodny.dns_zgodny, True)
        obcy = page_probes.sprawdz(self.cel(port, adresy_oczekiwane=("203.0.113.10",)), FalszywyResolwer(), self.ust, "x.test")
        self.assertIs(obcy.dns_zgodny, False)
        ocena = page_probes.ocen(self.cel(port, adresy_oczekiwane=("203.0.113.10",)), obcy, self.ust)
        self.assertEqual(ocena.stan, "uwaga")
        self.assertIn("127.0.0.1", ocena.powod)
        przez_siec = Strony(wlaczone=True, limit_czasu_s=2.0, dopuszczone_sieci_dns=("127.0.0.0/8",))
        cloudflare = page_probes.sprawdz(self.cel(port, adresy_oczekiwane=("203.0.113.10",)), FalszywyResolwer(), przez_siec, "x.test")
        self.assertIs(cloudflare.dns_zgodny, True)
        bez_oczekiwan = page_probes.sprawdz(self.cel(port), FalszywyResolwer(), self.ust, "x.test")
        self.assertIsNone(bez_oczekiwan.dns_zgodny)


class TestOceny(unittest.TestCase):
    ust = Strony(wlaczone=True, certyfikat_dni_ostrzezenie=14, wolna_odpowiedz_ms=8000, limit_czasu_s=10)

    def cel(self, **pola) -> Cel:
        return Cel(**{"id": "https:a.test", "nazwa": "a.test", "typ": "https", "grupa": "witryny", "rodzaj": "witryna", "host": "a.test", "serwer": "danaco-nexus", **pola})

    def test_oczekiwany_kod_jest_dobry_a_inny_kod_to_uwaga(self) -> None:
        self.assertEqual(page_probes.ocen(self.cel(), Wynik(kod=200, czas_ms=100, certyfikat_dni=60), self.ust).stan, "ok")
        self.assertEqual(page_probes.ocen(self.cel(kody=(302,)), Wynik(kod=302, czas_ms=100, certyfikat_dni=60), self.ust).stan, "ok")
        ocena = page_probes.ocen(self.cel(), Wynik(kod=404, czas_ms=100), self.ust)
        self.assertEqual((ocena.stan, ocena.powod), ("uwaga", "Strona odpowiada kodem 404, a powinna 200."))

    def test_strona_bez_hasla_zamiast_za_haslem_jest_nazwana_wprost(self) -> None:
        ocena = page_probes.ocen(self.cel(kody=(401,)), Wynik(kod=200, czas_ms=100), self.ust)
        self.assertEqual(ocena.stan, "uwaga")
        self.assertIn("otwiera się bez hasła", ocena.powod)

    def test_blad_serwera_i_bledy_polaczenia_to_awaria_a_dns_sprawdzajacego_to_nieznany_stan(self) -> None:
        self.assertEqual(page_probes.ocen(self.cel(), Wynik(kod=502, czas_ms=100), self.ust).stan, "blad")
        for blad in ("limit-czasu", "odmowa", "tls-wygasl", "tls-nazwa", "tls-zaufanie", "siec", "dns-brak", "polaczenie-zerwane"):
            self.assertEqual(page_probes.ocen(self.cel(), Wynik(blad=blad), self.ust).stan, "blad", blad)
        self.assertEqual(page_probes.ocen(self.cel(), Wynik(blad="dns-blad"), self.ust).stan, "nieznany")
        self.assertIn("10 s", page_probes.ocen(self.cel(), Wynik(blad="limit-czasu"), self.ust).powod)

    def test_certyfikat_bliski_wygasniecia_i_wolna_odpowiedz_to_uwaga(self) -> None:
        ocena = page_probes.ocen(self.cel(), Wynik(kod=200, czas_ms=100, certyfikat_dni=13), self.ust)
        self.assertEqual((ocena.stan, ocena.powod), ("uwaga", "Certyfikat wygasa za 13 dni."))
        self.assertEqual(page_probes.ocen(self.cel(), Wynik(kod=200, czas_ms=100, certyfikat_dni=14), self.ust).stan, "ok")
        wolna = page_probes.ocen(self.cel(), Wynik(kod=200, czas_ms=9500, certyfikat_dni=60), self.ust)
        self.assertEqual((wolna.stan, wolna.powod), ("uwaga", "Odpowiedź trwa bardzo długo (9,5 s)."))

    def test_domena_bez_witryny_podaje_przyczyne_konfiguracji(self) -> None:
        cel = self.cel(rodzaj="domena", uwaga="Domena nie ma witryny w Caddy.", poziom_maks="informacja")
        ocena = page_probes.ocen(cel, Wynik(blad="tls"), self.ust)
        self.assertEqual((ocena.stan, ocena.powody[0]), ("blad", "Domena nie ma witryny w Caddy."))

    def test_port_25_bez_szyfrowania_to_uwaga_a_port_587_to_awaria(self) -> None:
        poczta = {"typ": "poczta", "protokol": "smtp", "rodzaj": "poczta", "grupa": "poczta"}
        self.assertEqual(page_probes.ocen(self.cel(port=25, **poczta), Wynik(blad="starttls-brak"), self.ust).stan, "uwaga")
        self.assertEqual(page_probes.ocen(self.cel(port=587, **poczta), Wynik(blad="starttls-brak"), self.ust).stan, "blad")
        self.assertEqual(page_probes.ocen(self.cel(port=25, **poczta), Wynik(blad="tls-zaufanie"), self.ust).stan, "uwaga")
        self.assertEqual(page_probes.ocen(self.cel(port=993, **poczta), Wynik(blad="tls-zaufanie"), self.ust).stan, "blad")
        self.assertEqual(page_probes.ocen(self.cel(port=25, **poczta), Wynik(blad="ehlo-odrzucone"), self.ust).stan, "nieznany")


class TestPoczty(PrzypadekZSerwerami):
    def cel(self, port: int, protokol: str) -> Cel:
        return Cel(id=f"poczta:{HOST}:{port}", nazwa=HOST, typ="poczta", grupa="poczta", rodzaj="poczta", host=HOST, serwer="danaco-nexus", port=port, protokol=protokol)

    def smtp(self, kontekst: ssl.SSLContext | None, oferuje_starttls: bool = True, odrzuca_ehlo: bool = False) -> Callable[[socket.socket], None]:
        def obsluga(p: socket.socket) -> None:
            plik = p.makefile("rwb", buffering=0)
            plik.write(b"220 mail.test ESMTP gotowy\r\n")
            assert plik.readline().startswith(b"EHLO")
            if odrzuca_ehlo:
                plik.write(b"550 5.5.0 Invalid EHLO domain.\r\n")
                return
            plik.write(b"250-mail.test\r\n" + (b"250-STARTTLS\r\n" if oferuje_starttls else b"") + b"250 8BITMIME\r\n")
            if oferuje_starttls and plik.readline().startswith(b"STARTTLS") and kontekst is not None:
                plik.write(b"220 gotowy do TLS\r\n")
                with kontekst.wrap_socket(p, server_side=True) as szyfrowane:
                    szyfrowane.recv(100)
        return obsluga

    def z_tls(self, kontekst: ssl.SSLContext, banner: bytes) -> Callable[[socket.socket], None]:
        def obsluga(p: socket.socket) -> None:
            with kontekst.wrap_socket(p, server_side=True) as szyfrowane:
                szyfrowane.sendall(banner)
                szyfrowane.recv(100)
        return obsluga

    def test_smtp_ze_starttls_i_waznym_certyfikatem(self) -> None:
        kontekst, pem = self.kontekst_serwera(HOST, 40)
        self.zaufaj(pem)
        port = self.nasluch(self.smtp(kontekst))
        wynik = page_probes.sprawdz(self.cel(port, "smtp"), FalszywyResolwer(), self.ust, "diagnostyka.test")
        self.assertIsNone(wynik.blad)
        self.assertEqual((wynik.certyfikat_dni, wynik.powitanie), (40, "220 mail.test ESMTP gotowy"))
        self.assertEqual(page_probes.ocen(self.cel(port, "smtp"), wynik, self.ust).stan, "ok")

    def test_smtp_bez_starttls_i_z_odrzuconym_ehlo(self) -> None:
        port = self.nasluch(self.smtp(None, oferuje_starttls=False))
        self.assertEqual(page_probes.sprawdz(self.cel(port, "smtp"), FalszywyResolwer(), self.ust, "x.test").blad, "starttls-brak")
        port2 = self.nasluch(self.smtp(None, odrzuca_ehlo=True))
        wynik = page_probes.sprawdz(self.cel(port2, "smtp"), FalszywyResolwer(), self.ust, "bez-kropki")
        self.assertEqual(wynik.blad, "ehlo-odrzucone")
        self.assertEqual(page_probes.ocen(self.cel(port2, "smtp"), wynik, self.ust).stan, "nieznany")

    def test_smtp_z_niezaufanym_certyfikatem_po_starttls(self) -> None:
        kontekst, _ = self.kontekst_serwera(HOST, 40)
        self.zaufaj(None)
        port = self.nasluch(self.smtp(kontekst))
        self.assertEqual(page_probes.sprawdz(self.cel(port, "smtp"), FalszywyResolwer(), self.ust, "x.test").blad, "tls-zaufanie")

    def test_tls_od_polaczenia_imaps_smtps_i_pop3s_z_banerem(self) -> None:
        kontekst, pem = self.kontekst_serwera(HOST, 40)
        self.zaufaj(pem)
        for protokol, baner in (("imaps", b"* OK IMAP gotowy\r\n"), ("smtps", b"220 mail.test ESMTP\r\n"), ("pop3s", b"+OK POP3 gotowy\r\n")):
            port = self.nasluch(self.z_tls(kontekst, baner))
            wynik = page_probes.sprawdz(self.cel(port, protokol), FalszywyResolwer(), self.ust, "x.test")
            self.assertEqual((protokol, wynik.blad, wynik.certyfikat_dni), (protokol, None, 40))

    def test_zly_baner_zamkniety_port_i_milczacy_serwer(self) -> None:
        kontekst, pem = self.kontekst_serwera(HOST, 40)
        self.zaufaj(pem)
        port = self.nasluch(self.z_tls(kontekst, b"HTTP/1.1 400 Bad Request\r\n"))
        self.assertEqual(page_probes.sprawdz(self.cel(port, "imaps"), FalszywyResolwer(), self.ust, "x.test").blad, "powitanie")
        with socket.socket() as wolne:
            wolne.bind(("127.0.0.1", 0))
            zamkniety = wolne.getsockname()[1]
        self.assertEqual(page_probes.sprawdz(self.cel(zamkniety, "imaps"), FalszywyResolwer(), self.ust, "x.test").blad, "odmowa")
        milczacy = self.nasluch(lambda p: self.cisza.wait(LIMIT_AWARYJNY_S))
        ust = Strony(wlaczone=True, limit_czasu_s=0.3, odstep_poczty_s=0.0)
        self.assertEqual(page_probes.sprawdz(self.cel(milczacy, "smtp"), FalszywyResolwer(), ust, "x.test").blad, "limit-czasu")

    def test_sieve_i_czyste_tcp(self) -> None:
        port = self.nasluch(lambda p: (p.sendall(b'"IMPLEMENTATION" "Stalwart"\r\n'), p.recv(100)))
        self.assertIsNone(page_probes.sprawdz(self.cel(port, "sieve"), FalszywyResolwer(), self.ust, "x.test").blad)
        port2 = self.nasluch(lambda p: None)
        self.assertIsNone(page_probes.sprawdz(self.cel(port2, "tcp"), FalszywyResolwer(), self.ust, "x.test").blad)


class TestOgranicznikaPolaczen(unittest.TestCase):
    def test_polaczenia_do_jednego_adresu_sa_rozlozone_w_czasie(self) -> None:
        ogranicznik = page_probes.OgranicznikPolaczen()
        uspienia: list[float] = []
        blokada = threading.Lock()

        def spij(sekundy: float) -> None:
            with blokada:
                uspienia.append(round(sekundy, 3))
        # Zegar i uśpienie podstawione tylko w module sond: odstępy wynikają z terminów wyliczonych przez ogranicznik, a nie z opóźnień
        # planisty (moment zapisu po wybudzeniu wątku przy obciążonym serwerze mógłby się przestawić i zmniejszyć zmierzony odstęp).
        zegar = types.SimpleNamespace(monotonic=lambda: 100.0, sleep=spij)

        def polacz() -> None:
            ogranicznik.poczekaj("203.0.113.1", 0.1)
        with mock.patch.object(page_probes, "time", zegar):
            watki = [threading.Thread(target=polacz) for _ in range(4)]
            for w in watki:
                w.start()
            for w in watki:
                w.join()
        # Pierwsze połączenie idzie od razu, kolejne po 0,1 s od poprzedniego.
        self.assertEqual(sorted(uspienia), [0.1, 0.2, 0.3])
