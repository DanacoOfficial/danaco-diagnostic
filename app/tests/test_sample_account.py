# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Konto próbne panelu (decyzja Danaco Official 28, Q-B11): sesja roli „dowody” — tylko odczyt, 24 h, tylko usługa bez gniazda Caddy i adresu publicznego."""
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Konto próbne panelu (decyzja Danaco Official): sesja roli „dowody” — tylko odczyt, 24 h, tylko usługa bez gniazda Caddy i adresu publicznego."""

from danaco_diagnostic import server
from danaco_diagnostic.authentication import BEZCZYNNOSC_SESJI_S, ROLA_DOWODY, ROLA_WLASCICIEL, WAZNOSC_KONTA_PROBNEGO_S, BladAkcji

from .test_server import PodstawaSerwera
from .test_authentication import PodstawaUwierzytelniania


class KontoProbneUwierzytelnianie(PodstawaUwierzytelniania):
    def test_odmowa_na_usludze_z_adresem_publicznym_albo_gniazdem_caddy(self) -> None:
        for ustawienia in ({"adres_publiczny": "https://diagnostyka.example.pl"}, {"gniazdo_caddy": str(self.katalog / "caddy.sock")}):
            with self.subTest(ustawienia=ustawienia), self.assertRaises(BladAkcji) as kontekst:
                self.uwierzytelnianie(**ustawienia).wydaj_konto_probne()
            self.assertEqual(kontekst.exception.kod, "brak-dostepu")

    def test_rola_dowody_wazna_24_h_bez_przedluzania(self) -> None:
        uw = self.uwierzytelnianie()
        klucz = uw.wydaj_konto_probne()
        self.assertEqual(uw.rola_sesji(klucz), ROLA_DOWODY)
        self.zegar.przesun(WAZNOSC_KONTA_PROBNEGO_S - 60)
        uw.sprawdz_sesje(klucz, "127.0.0.1", aktywnosc=True)
        self.zegar.przesun(120)
        self.assertIsNone(uw.rola_sesji(klucz))
        with self.assertRaises(BladAkcji):
            uw.sprawdz_sesje(klucz, "127.0.0.1", aktywnosc=True)

    def test_inny_adres_nie_uzyje_klucza(self) -> None:
        uw = self.uwierzytelnianie()
        klucz = uw.wydaj_konto_probne()
        with self.assertRaises(BladAkcji):
            uw.sprawdz_sesje(klucz, "203.0.113.5", aktywnosc=False)

    def test_nie_przechodzi_przez_restart_uslugi(self) -> None:
        uw = self.uwierzytelnianie()
        uw.wydaj_konto_probne()
        self.assertEqual(uw.zapisz_sesje(self.katalog / "sesje.json"), 0)
        self.assertFalse((self.katalog / "sesje.json").exists())


class KontoProbneSerwer(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.zbiorczy = b'{"serwery":{}}'
        self.klucz = self.uw.wydaj_konto_probne()
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.klucz}

    def test_odczyt_stanu_i_strony(self) -> None:
        self.assertEqual(self.zapytanie("GET", "/api/stan", naglowki=self.naglowki)[:1], (200,))
        self.assertTrue(server.trasa_dla_dowodow("GET", "/api/orders/list"))
        self.assertTrue(server.trasa_dla_dowodow("GET", "/api/danaco-config/hooki"))
        self.assertTrue(server.trasa_dla_dowodow("POST", "/api/akcje/przygotuj"))

    def test_zmiany_pliki_terminal_i_asystent_daja_403(self) -> None:
        for metoda, sciezka, tresc in (
            ("POST", "/api/akcje/wykonaj", {"token": "x"}), ("POST", "/api/pliki/lista", {"serwer": "danaco-nexus", "sciezka": "/etc"}),
            ("GET", "/api/pliki/plik", None), ("POST", "/api/terminal/otworz", {"serwer": "danaco-nexus"}), ("POST", "/api/profil/haslo", {"nowe": "x"}),
            ("POST", "/api/asystent/zapytanie", {"tekst": "x"}), ("GET", "/api/asystent/rozmowa", None), ("POST", "/api/zarzadzanie/odczyt", {}),
            ("POST", "/api/danaco-config/hooki/trial", {}), ("POST", "/api/serwery/dodaj", {}),
        ):
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json(metoda, sciezka, tresc, self.naglowki)
                self.assertEqual((status, dane["kod"]), (403, "brak-dostepu"))
        self.assertTrue(all("konto próbne: odmowa" in t for _, t in self.wpisy if "konto próbne" in t))
        self.assertFalse(any(self.klucz in t for _, t in self.wpisy), "klucz konta próbnego nie może trafić do dziennika")

    def test_sesja_wlasciciela_bez_zmian(self) -> None:
        sesja = self.zaloguj()
        self.assertEqual(self.uw.rola_sesji(sesja), ROLA_WLASCICIEL)
        status, _, dane = self.json("POST", "/api/pliki/lista", {"serwer": "danaco-nexus", "sciezka": "/nie-ma"}, {"Origin": "null", "Authorization": "Bearer " + sesja})
        self.assertNotEqual(dane.get("kod"), "brak-dostepu")
        self.assertEqual(BEZCZYNNOSC_SESJI_S, 3600)
