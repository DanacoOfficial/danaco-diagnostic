# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import datetime as dt
import socket
import ssl
import threading
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import caddy_sites as wc
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.context import Kontekst

from .base import PrzypadekZKatalogiem, ustawienia_probne
from .management_helpers import PodstawaZarzadzania

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
except ImportError:
    x509 = None

SIERPIEN = dt.datetime(2026, 8, 1, tzinfo=dt.timezone.utc)
TERAZ = dt.datetime(2026, 10, 7, 12, 0, 0, tzinfo=dt.timezone.utc)

CADDYFILE = """# Caddy
{
\temail a@example.pl
}

http://127.0.0.1:8079 {
\trespond /zdrowie "ok" 200
}

import __KORZEN__/etc/caddy/witryny/*.caddy
"""
WITRYNY = """(wspolne) {
\theader X-Test 1
}

app.example.pl, www.example.pl {
\treverse_proxy 127.0.0.1:8100 {
\t\theader_up Host {host}
\t}
}

http://stara.example.pl {
\tredir https://app.example.pl{uri}
}

*.wildcard.example.pl {
\trespond "ok"
}

pliki.example.pl:8443 {
\tfile_server
}

:80 {
\troot * /srv/domyslna
\tfile_server
}

10.0.0.5 {
\trespond "adres IP"
}
"""


def certyfikat(host: str, wazny_do: dt.datetime, wystawca: str = "Probny Urząd") -> tuple[bytes, Any]:
    klucz = ec.generate_private_key(ec.SECP256R1())
    nazwa = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, wystawca)])
    cert = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])).issuer_name(nazwa).public_key(klucz.public_key())
            .serial_number(7).not_valid_before(SIERPIEN).not_valid_after(wazny_do).add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
            .sign(klucz, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.DER), (cert, klucz)


@unittest.skipIf(x509 is None, "brak biblioteki cryptography do budowy certyfikatów próbnych")
class TestOdczytuCertyfikatu(unittest.TestCase):
    def test_utctime_i_generalizedtime(self) -> None:
        for do, opis in ((dt.datetime(2026, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc), "UTCTime"), (dt.datetime(2060, 1, 2, 3, 4, 5, tzinfo=dt.timezone.utc), "GeneralizedTime")):
            with self.subTest(opis):
                der, _ = certyfikat("app.example.pl", do)
                dane = wc.odczytaj_certyfikat_der(der)
                self.assertEqual((dane["wazny_od"], dane["wazny_do"], dane["wystawca"]), (SIERPIEN.timestamp(), do.timestamp(), "Probny Urząd"))

    def test_wystawca_z_organizacji_gdy_brak_nazwy_pospolitej(self) -> None:
        klucz = ec.generate_private_key(ec.SECP256R1())
        wystawca = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Organizacja")])
        cert = (x509.CertificateBuilder().subject_name(wystawca).issuer_name(wystawca).public_key(klucz.public_key()).serial_number(1)
                .not_valid_before(SIERPIEN).not_valid_after(TERAZ).sign(klucz, hashes.SHA256()))
        self.assertEqual(wc.odczytaj_certyfikat_der(cert.public_bytes(serialization.Encoding.DER))["wystawca"], "Organizacja")

    def test_uszkodzone_dane(self) -> None:
        for dane in (b"", b"\x30\x03\x01\x01\x01", b"nie certyfikat"):
            with self.subTest(dane=dane), self.assertRaises((IndexError, ValueError)):
                wc.odczytaj_certyfikat_der(dane)


@unittest.skipIf(x509 is None, "brak biblioteki cryptography do budowy certyfikatów próbnych")
class TestPolaczeniaTls(PrzypadekZKatalogiem):
    def uruchom_serwer(self, host: str, wazny_do: dt.datetime) -> None:
        der, (cert, klucz) = certyfikat(host, wazny_do)
        (self.katalog / "c.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        (self.katalog / "k.pem").write_bytes(klucz.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        kontekst = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        kontekst.load_cert_chain(self.katalog / "c.pem", self.katalog / "k.pem")
        gniazdo = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(gniazdo.close)
        threading.Thread(target=self._obsluz, args=(gniazdo, kontekst), daemon=True).start()
        zalozenie = mock.patch.object(wc, "ADRES_CADDY", ("127.0.0.1", gniazdo.getsockname()[1]))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    @staticmethod
    def _obsluz(gniazdo: socket.socket, kontekst: ssl.SSLContext) -> None:
        while True:
            try:
                polaczenie, _ = gniazdo.accept()
            except OSError:
                return
            try:
                with kontekst.wrap_socket(polaczenie, server_side=True):
                    pass
            except (ssl.SSLError, OSError):
                continue

    def test_waznosc_w_dniach_i_stan(self) -> None:
        self.uruchom_serwer("app.example.pl", dt.datetime(2026, 10, 30, 12, 0, 0, tzinfo=dt.timezone.utc))
        wynik = wc.sprawdz_certyfikat("app.example.pl", TERAZ.timestamp(), 14)
        self.assertEqual((wynik["stan"], wynik["dni"], wynik["wazny_do"], wynik["wystawca"]), ("ok", 23, "2026-10-30T12:00:00Z", "Probny Urząd"))
        self.assertEqual(wc.sprawdz_certyfikat("app.example.pl", dt.datetime(2026, 10, 20, 12, tzinfo=dt.timezone.utc).timestamp(), 14)["stan"], "uwaga")
        wygasly = wc.sprawdz_certyfikat("app.example.pl", dt.datetime(2026, 11, 3, 12, tzinfo=dt.timezone.utc).timestamp(), 14)
        self.assertEqual((wygasly["stan"], wygasly["dni"]), ("krytyczne", -4))

    def test_caddy_nie_odpowiada(self) -> None:
        with mock.patch.object(wc, "ADRES_CADDY", ("127.0.0.1", 1)):
            wynik = wc.sprawdz_certyfikat("app.example.pl", TERAZ.timestamp(), 14)
        self.assertEqual((wynik["stan"], wynik["dni"]), ("blad", None))
        self.assertIn("Caddy nie podał certyfikatu", wynik["komunikat"])


def zapisz_konfiguracje(korzen: Any) -> list[str]:
    """Zapisuje Caddyfile i plik witryn w katalogu próbnym; zwraca ścieżki plików głównych dla ustawienia `pliki_caddy`."""
    for sciezka, tresc in (("etc/caddy/Caddyfile", CADDYFILE.replace("__KORZEN__", str(korzen))), ("etc/caddy/witryny/aplikacja.caddy", WITRYNY)):
        plik = korzen / sciezka
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text(tresc, encoding="utf-8")
    return [str(korzen / "etc/caddy/Caddyfile")]


class PodstawaWitryn(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.korzen = self.katalog / "korzen"
        self.pliki_caddy = zapisz_konfiguracje(self.korzen)
        self.certyfikaty: dict[str, dict[str, Any]] = {}

    def kontekst_witryn(self, pliki: list[str] | None = None, **pola: Any) -> Kontekst:
        return Kontekst(ustawienia_probne(self.katalog, strony={"pliki_caddy": pliki if pliki is not None else self.pliki_caddy}), korzen=self.korzen, teraz=TERAZ, **pola)

    def mock_certyfikatu(self, host: str, teraz: float, prog_dni: int) -> dict[str, Any]:
        return self.certyfikaty.get(host) or {"host": host, "stan": "ok", "komunikat": None, "wazny_do": "2027-01-01T00:00:00Z", "dni": 85, "wystawca": "Probny Urząd"}


class TestListyWitryn(PodstawaWitryn):
    def test_adresy_cele_i_hosty_z_tls(self) -> None:
        witryny = {tuple(w["adresy"]): w for w in wc.wczytaj_witryny(self.kontekst_witryn().ustawienia)}
        self.assertEqual(witryny[("app.example.pl", "www.example.pl")]["hosty_tls"], ["app.example.pl", "www.example.pl"])
        self.assertEqual((witryny[("app.example.pl", "www.example.pl")]["rodzaj"], witryny[("app.example.pl", "www.example.pl")]["cel"]), ("proxy", "127.0.0.1:8100"))
        self.assertEqual(witryny[("app.example.pl", "www.example.pl")]["plik"], "aplikacja.caddy")
        for adres in (("http://127.0.0.1:8079",), ("http://stara.example.pl",), ("*.wildcard.example.pl",), ("pliki.example.pl:8443",), (":80",), ("10.0.0.5",)):
            with self.subTest(adres=adres):
                self.assertEqual(witryny[adres]["hosty_tls"], [])
        self.assertEqual((witryny[("http://stara.example.pl",)]["rodzaj"], witryny[(":80",)]["rodzaj"], witryny[("http://127.0.0.1:8079",)]["rodzaj"]), ("przekierowanie", "pliki", "odpowiedz"))

    def test_pelna_sciezka_pliku_i_katalog_plikow_witryny(self) -> None:
        witryny = {tuple(w["adresy"]): w for w in wc.wczytaj_witryny(self.kontekst_witryn().ustawienia)}
        aplikacja = witryny[("app.example.pl", "www.example.pl")]
        self.assertTrue(aplikacja["sciezka_pliku"].startswith("/") and aplikacja["sciezka_pliku"].endswith("/aplikacja.caddy"), aplikacja["sciezka_pliku"])
        self.assertEqual((aplikacja["katalog"], witryny[(":80",)]["katalog"], witryny[("pliki.example.pl:8443",)]["katalog"]), (None, "/srv/domyslna", None))

    def test_pomija_globalne_dyrektywy_i_snippety(self) -> None:
        adresy = [a for w in wc.wczytaj_witryny(self.kontekst_witryn().ustawienia) for a in w["adresy"]]
        self.assertNotIn("import", adresy)
        self.assertNotIn("(wspolne)", adresy)
        self.assertNotIn("{", adresy)

    def test_odczyt_dolacza_certyfikaty_do_witryn(self) -> None:
        self.certyfikaty["www.example.pl"] = {"host": "www.example.pl", "stan": "uwaga", "komunikat": None, "wazny_do": "2026-10-10T00:00:00Z", "dni": 2, "wystawca": "Inny"}
        with mock.patch.object(wc, "sprawdz_certyfikat", self.mock_certyfikatu):
            dane = wc.odczytaj(self.kontekst_witryn())
        wpis = next(w for w in dane["witryny"] if "app.example.pl" in w["adresy"])
        self.assertEqual([(c["host"], c["stan"], c["dni"]) for c in wpis["certyfikaty"]], [("app.example.pl", "ok", 85), ("www.example.pl", "uwaga", 2)])
        self.assertNotIn("hosty_tls", wpis)

    def test_domeny_i_adres_strony_do_przejsc(self) -> None:
        witryny = {tuple(w["adresy"]): w for w in wc.wczytaj_witryny(self.kontekst_witryn().ustawienia)}
        oczekiwane = {
            ("app.example.pl", "www.example.pl"): (["app.example.pl", "www.example.pl"], "https://app.example.pl/"),
            ("http://stara.example.pl",): (["stara.example.pl"], "http://stara.example.pl/"),
            ("pliki.example.pl:8443",): (["pliki.example.pl"], "https://pliki.example.pl:8443/"),
            ("http://127.0.0.1:8079",): ([], None), ("*.wildcard.example.pl",): ([], None), (":80",): ([], None), ("10.0.0.5",): ([], None),
        }
        for adresy, (domeny, adres) in oczekiwane.items():
            with self.subTest(adresy=adresy):
                self.assertEqual((witryny[adresy]["domeny"], witryny[adresy]["adres_strony"]), (domeny, adres))

    def test_domena_z_adresu_odrzuca_symbole_i_nazwy_lokalne(self) -> None:
        for adres in ("{$DOMENA}", "localhost", "serwer.local", "[::1]:443", "(fragment)", "@dopasowanie", "https://", "a.example.pl:port"):
            with self.subTest(adres=adres):
                self.assertIsNone(wc._domena_i_adres(adres))
        self.assertEqual(wc._domena_i_adres("HTTPS://App.Example.PL:443/api"), ("app.example.pl", "https://app.example.pl/"))
        self.assertEqual(wc._domena_i_adres("http://a.example.pl:80"), ("a.example.pl", "http://a.example.pl/"))

    def test_brak_plikow_konfiguracji(self) -> None:
        self.assertEqual(wc.odczytaj(self.kontekst_witryn([str(self.katalog / "pusty" / "Caddyfile")]))["witryny"], [])


def sekcja_stron(host: str, dni: int, do: str, droga: str = "zewnatrz", serwer: str = "danaco-nexus") -> dict[str, Any]:
    return {"dostepne": True, "cele": [{"id": f"{serwer}|{host}", "host": host, "serwer": serwer}],
            "wyniki": [{"id": f"{serwer}|{host}", "droga": droga, "certyfikat_dni": dni, "certyfikat_do": do}]}


class TestCertyfikatowZWynikowStron(PodstawaWitryn):
    def test_certyfikat_z_wynikow_stron_bez_polaczenia_z_caddy(self) -> None:
        stron = sekcja_stron("app.example.pl", 5, "2026-10-12T12:00:00Z")
        with mock.patch.object(wc, "sprawdz_certyfikat", self.mock_certyfikatu):
            dane = wc.odczytaj(self.kontekst_witryn(sekcja_stron=lambda: stron))
        wpis = next(w for w in dane["witryny"] if "app.example.pl" in w["adresy"])
        pierwszy, drugi = wpis["certyfikaty"]
        self.assertEqual((pierwszy["host"], pierwszy["stan"], pierwszy["dni"], pierwszy["wazny_do"]), ("app.example.pl", "uwaga", 5, "2026-10-12T12:00:00Z"))
        self.assertEqual((drugi["host"], drugi["dni"]), ("www.example.pl", 85))

    def test_wynik_z_zewnatrz_ma_pierwszenstwo_przed_lokalnym(self) -> None:
        stron = sekcja_stron("app.example.pl", 40, "2026-11-16T12:00:00Z", "lokalnie")
        stron["wyniki"].append({"id": "danaco-nexus|app.example.pl", "droga": "zewnatrz", "certyfikat_dni": 3, "certyfikat_do": "2026-10-10T12:00:00Z"})
        wynik = wc.sprawdz_certyfikaty(self.kontekst_witryn(sekcja_stron=lambda: stron), ["app.example.pl"])
        self.assertEqual(wynik["app.example.pl"]["dni"], 3)

    def test_cele_drugiego_serwera_sa_pomijane(self) -> None:
        stron = sekcja_stron("app.example.pl", 5, "2026-10-12T12:00:00Z", serwer="danaco-server")
        with mock.patch.object(wc, "sprawdz_certyfikat", self.mock_certyfikatu):
            wynik = wc.sprawdz_certyfikaty(self.kontekst_witryn(sekcja_stron=lambda: stron), ["app.example.pl"])
        self.assertEqual(wynik["app.example.pl"]["dni"], 85)

    def test_niedostepna_sekcja_stron_to_odczyt_z_caddy(self) -> None:
        for sekcja in ({"dostepne": False, "powod": "x"}, None, "zepsute"):
            with self.subTest(sekcja=sekcja), mock.patch.object(wc, "sprawdz_certyfikat", self.mock_certyfikatu):
                wynik = wc.sprawdz_certyfikaty(self.kontekst_witryn(sekcja_stron=lambda s=sekcja: s), ["app.example.pl"])
                self.assertEqual(wynik["app.example.pl"]["dni"], 85)

    def test_blad_sekcji_stron_nie_przerywa_odczytu(self) -> None:
        def zepsuta() -> dict[str, Any]:
            raise RuntimeError("zepsute")
        with mock.patch.object(wc, "sprawdz_certyfikat", self.mock_certyfikatu):
            self.assertEqual(wc.sprawdz_certyfikaty(self.kontekst_witryn(sekcja_stron=zepsuta), ["app.example.pl"])["app.example.pl"]["dni"], 85)

    def test_prog_ostrzezenia_z_ustawien_stron_trafia_do_odpowiedzi(self) -> None:
        with mock.patch.object(wc, "sprawdz_certyfikat", self.mock_certyfikatu):
            self.assertEqual(wc.odczytaj(self.kontekst_witryn())["prog_dni"], 14)

    def test_witryny_nie_zglaszaja_wlasnych_alarmow(self) -> None:
        from danaco_diagnostic import alerts
        stan = {"witryny": {"dostepne": True, "wygasajace": [{"host": "a.example.pl", "dni": -3}]}}
        self.assertEqual([a for a in alerts.zbierz(self.kontekst_witryn(), stan) if a["obszar"] == "witryny"], [])


UNIT_CADDY = {"Id": "danaco-caddy.service", "LoadState": "loaded", "ActiveState": "active", "SubState": "running", "User": "caddy",
              "ExecStart": "{ path=/usr/bin/caddy ; argv[]=/usr/bin/caddy run --config /etc/caddy/Caddyfile ; ignore_errors=no ; start_time=[n/a] }"}


class PodstawaCaddy(PodstawaZarzadzania):
    """Mock systemd i `caddy validate` dla przeładowania i sprawdzenia ustawień Caddy."""

    def setUp(self) -> None:
        super().setUp()
        self.pliki_caddy = zapisz_konfiguracje(self.korzen)
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), strony={"pliki_caddy": self.pliki_caddy})
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.jednostki: dict[str, dict[str, str]] = {"danaco-caddy.service": dict(UNIT_CADDY), "caddy.service": {"Id": "caddy.service", "LoadState": "not-found"}}
        self.walidacja = (0, "Valid configuration\n")
        self.przeladowanie = 0

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[:2] == ["systemctl", "show"]:
            nazwy = argv[argv.index("-p") + 2:]
            return 0, "\n\n".join("\n".join(f"{k}={v}" for k, v in self.jednostki[n].items()) for n in nazwy) + "\n"
        if argv[:2] == ["systemctl", "reload"]:
            self.polecenia_przeladowania = argv
            return self.przeladowanie, ""
        if "validate" in argv:
            return self.walidacja
        return None


class TestPrzeladowania(PodstawaCaddy):

    def test_opis_pokazuje_poprawna_walidacje_i_niskie_ryzyko(self) -> None:
        opis = self.przygotuj(wc.PRZELADUJ)
        self.assertEqual(opis["opis"], "Przeładować ustawienia Caddy na serwerze danaco-nexus?")
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("niskie", "czesciowo"))
        szczegoly = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual((szczegoly["Usługa"], szczegoly["Konto Caddy"], szczegoly["Sprawdzenie ustawień"]), ("danaco-caddy.service", "caddy", "poprawne"))
        self.assertEqual(int(szczegoly["Witryny w plikach"]), 7)

    def test_walidacja_idzie_na_koncie_uslugi_caddy(self) -> None:
        self.przygotuj(wc.PRZELADUJ)
        walidacja = next(a for a in self.polecenia if "validate" in a)
        self.assertEqual(walidacja[4:10], ["setpriv", "--reuid", "caddy", "--regid", "caddy", "--init-groups"])
        self.assertEqual(walidacja[-3:], ["validate", "--config", "/etc/caddy/Caddyfile"])

    def test_przeladowanie_po_walidacji(self) -> None:
        wynik = self.wykonaj(self.przygotuj(wc.PRZELADUJ)["token"])
        self.assertEqual(wynik["komunikat"], "Caddy przeładował ustawienia i działa (danaco-caddy.service).")
        self.assertEqual(self.polecenia_przeladowania, ["systemctl", "reload", "danaco-caddy.service"])
        validate = [i for i, a in enumerate(self.polecenia) if "validate" in a]
        przeladuj = [i for i, a in enumerate(self.polecenia) if a[:2] == ["systemctl", "reload"]]
        self.assertTrue(validate and przeladuj and max(validate) < przeladuj[0])

    def test_bledne_ustawienia_blokuja_przeladowanie(self) -> None:
        self.walidacja = (1, "Error: adapting config using caddyfile: line 7: unrecognized directive: reverse_prxy\n")
        with self.assertRaises(Exception) as kontekst:
            self.przygotuj(wc.PRZELADUJ)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("przeładowanie zostało wstrzymane", kontekst.exception.komunikat)
        self.assertIn("unrecognized directive", kontekst.exception.komunikat)
        self.assertFalse(hasattr(self, "polecenia_przeladowania"))

    def test_ustawienia_zepsute_miedzy_przygotowaniem_a_wykonaniem(self) -> None:
        token = self.przygotuj(wc.PRZELADUJ)["token"]
        self.walidacja = (1, "Error: zepsute\n")
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.assertFalse(hasattr(self, "polecenia_przeladowania"))

    def test_usluga_zatrzymana_albo_nieobecna(self) -> None:
        self.jednostki["danaco-caddy.service"]["ActiveState"] = "inactive"
        self.assertEqual(self.kod_bledu(self.przygotuj, wc.PRZELADUJ), "cel-niedozwolony")
        self.jednostki["danaco-caddy.service"]["LoadState"] = "not-found"
        self.assertEqual(self.kod_bledu(self.przygotuj, wc.PRZELADUJ), "cel-niedozwolony")

    def test_unit_bez_pliku_ustawien_w_poleceniu(self) -> None:
        self.jednostki["danaco-caddy.service"]["ExecStart"] = "{ path=/usr/bin/caddy ; argv[]=/usr/bin/caddy run ; ignore_errors=no }"
        self.assertEqual(self.kod_bledu(self.przygotuj, wc.PRZELADUJ), "cel-niedozwolony")

    def test_program_nierozpoznany_jako_caddy_to_odmowa_nie_poprawne_ustawienia(self) -> None:
        self.jednostki["danaco-caddy.service"]["ExecStart"] = "{ path=/usr/local/bin/serwer-https ; argv[]=/usr/local/bin/serwer-https run --config /etc/caddy/Caddyfile ; ignore_errors=no }"
        self.assertEqual(self.kod_bledu(self.przygotuj, wc.PRZELADUJ), "cel-niedozwolony")
        self.assertFalse(any("validate" in a for a in self.polecenia))
        self.assertFalse(hasattr(self, "polecenia_przeladowania"))

    def test_blad_przeladowania(self) -> None:
        token = self.przygotuj(wc.PRZELADUJ)["token"]
        self.przeladowanie = 1
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")

    def test_zle_parametry(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, wc.PRZELADUJ, {"x": 1}), "zle-zadanie")

    def test_bledne_ustawienia_przy_przeladowaniu_z_plikiem_i_wierszem(self) -> None:
        self.walidacja = (1, '{"level":"info","msg":"using config from file"}\nError: adapting config using caddyfile: /etc/caddy/witryny/a.caddy:4: unrecognized directive: reverse_prxy\n')
        with self.assertRaises(Exception) as kontekst:
            self.przygotuj(wc.PRZELADUJ)
        self.assertIn("Plik /etc/caddy/witryny/a.caddy, wiersz 4: nieznana dyrektywa „reverse_prxy”.", kontekst.exception.komunikat)
        self.assertNotIn("using config from file", kontekst.exception.komunikat)


class TestSprawdzeniaUstawienCaddy(PodstawaCaddy):
    """Odczyt `caddy-sprawdzenie`: to samo `caddy validate` co przed przeładowaniem, bez przeładowania."""

    def sprawdz(self, parametry: Any = None) -> dict[str, Any]:
        return wc.sprawdz_ustawienia(Kontekst(self.u, wykonawca=self.wykonawca, teraz=TERAZ), parametry)

    def test_poprawne_ustawienia(self) -> None:
        wynik = self.sprawdz({})
        self.assertEqual(wynik, {"poprawne": True, "plik_ustawien": "/etc/caddy/Caddyfile", "blad": None, "jednostka": "danaco-caddy.service", "dziala": True, "sprawdzono": "2026-10-07T12:00:00Z"})
        walidacja = next(a for a in self.polecenia if "validate" in a)
        self.assertEqual(walidacja[4:10], ["setpriv", "--reuid", "caddy", "--regid", "caddy", "--init-groups"])
        self.assertFalse(hasattr(self, "polecenia_przeladowania"))

    def test_blad_z_plikiem_wierszem_i_tekstem_caddy(self) -> None:
        self.walidacja = (1, "Error: adapting config using caddyfile: Caddyfile:2: unrecognized directive: reverse_proxyy\n")
        wynik = self.sprawdz()
        self.assertFalse(wynik["poprawne"])
        self.assertEqual({k: wynik["blad"][k] for k in ("plik", "wiersz", "opis", "tekst_caddy")},
                         {"plik": "/etc/caddy/Caddyfile", "wiersz": 2, "opis": "nieznana dyrektywa „reverse_proxyy”", "tekst_caddy": "Caddyfile:2: unrecognized directive: reverse_proxyy"})

    def test_zatrzymana_usluga_tez_jest_sprawdzana(self) -> None:
        self.jednostki["danaco-caddy.service"]["ActiveState"] = "inactive"
        wynik = self.sprawdz()
        self.assertEqual((wynik["poprawne"], wynik["dziala"]), (True, False))

    def test_bez_caddy_albo_bez_pliku_ustawien_odmowa(self) -> None:
        self.jednostki["danaco-caddy.service"]["ExecStart"] = "{ path=/usr/bin/caddy ; argv[]=/usr/bin/caddy run ; ignore_errors=no }"
        self.assertEqual(self.kod_bledu(self.sprawdz), "cel-niedozwolony")
        self.jednostki["danaco-caddy.service"]["LoadState"] = "not-found"
        self.assertEqual(self.kod_bledu(self.sprawdz), "cel-niedozwolony")

    def test_odczyt_nie_przyjmuje_parametrow(self) -> None:
        self.assertEqual(self.kod_bledu(self.sprawdz, {"plik": "/etc/passwd"}), "zle-zadanie")


if __name__ == "__main__":
    unittest.main()
