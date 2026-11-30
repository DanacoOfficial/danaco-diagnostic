# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy API wyników maszyn: przygotowanie archiwum (sesja, dziennik akcji) i jednorazowe pobranie pliku."""

import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic.authentication import BladAkcji
from danaco_diagnostic.vm_results import Wynik

from .base import czekaj_az
from .test_server import PodstawaSerwera


class TestWynikowMaszynWApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.wyniki_maszyn = mock.Mock()
        self.usluga.wyniki_maszyn.przygotuj.return_value = {"token": "tok", "nazwa": "linux-gniazdo-2-wyniki.tar.gz", "rozmiar": 9, "wazny_s": 120, "plikow": 2, "bajtow": 100, "pominiete": []}
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        self.zadanie = {"serwer": "danaco-nexus", "strefa": "linux", "gniazdo": 2, "sciezki": ["wyniki", "raport.txt"]}

    def test_przygotowanie_wymaga_sesji_takze_od_narzedzi_lokalnych(self) -> None:
        for naglowki in ({}, {"Origin": "null"}):
            with self.subTest(naglowki=naglowki):
                status, _, dane = self.json("POST", "/api/maszyny/wyniki", self.zadanie, naglowki)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.wyniki_maszyn.przygotuj.assert_not_called()

    def test_przygotowanie_przekazuje_maszyne_i_sciezki_oraz_zapisuje_wpis_w_dzienniku(self) -> None:
        status, _, dane = self.json("POST", "/api/maszyny/wyniki", self.zadanie, self.naglowki)
        self.assertEqual((status, dane["ok"], dane["token"], dane["nazwa"]), (200, True, "tok", "linux-gniazdo-2-wyniki.tar.gz"))
        self.usluga.wyniki_maszyn.przygotuj.assert_called_once_with("linux", 2, ["wyniki", "raport.txt"], "127.0.0.1")
        wpis = next(tekst for _, tekst in self.wpisy if "akcja=pobierz-wyniki-maszyny" in tekst and "wynik=ok" in tekst)
        self.assertIn("zdarzenie=wykonanie", wpis)
        self.assertIn("gniazdo", wpis)

    def test_odmowa_trafia_do_dziennika_z_kodem(self) -> None:
        self.usluga.wyniki_maszyn.przygotuj.side_effect = BladAkcji("cel-niedozwolony", "Ta maszyna należy do sesji admin-cli.")
        status, _, dane = self.json("POST", "/api/maszyny/wyniki", self.zadanie, self.naglowki)
        self.assertEqual((status, dane["kod"], dane["komunikat"]), (409, "cel-niedozwolony", "Ta maszyna należy do sesji admin-cli."))
        self.assertTrue(any("akcja=pobierz-wyniki-maszyny" in t and "wynik=blad:cel-niedozwolony" in t for _, t in self.wpisy))

    def test_zle_zadania(self) -> None:
        for tresc, kod in (
            ({**self.zadanie, "serwer": "danaco-server"}, "serwer-nieznany"),
            ({**self.zadanie, "strefa": 5}, "zle-zadanie"),
            ({**self.zadanie, "gniazdo": "2"}, "zle-zadanie"),
            ({**self.zadanie, "gniazdo": True}, "zle-zadanie"),
            ({**self.zadanie, "gniazdo": 100}, "zle-zadanie"),
            ({**self.zadanie, "strefa": "Zla Strefa"}, "zle-zadanie"),
            ({**self.zadanie, "strefa": "x" * 5000}, "zle-zadanie"),
            ({"serwer": "danaco-nexus"}, "zle-zadanie"),
        ):
            with self.subTest(tresc=tresc):
                status, _, dane = self.json("POST", "/api/maszyny/wyniki", tresc, self.naglowki)
                self.assertEqual(dane["kod"], kod)
                self.assertGreaterEqual(status, 400)
        self.usluga.wyniki_maszyn.przygotuj.assert_not_called()
        self.assertFalse(any("x" * 100 in tekst for _, tekst in self.wpisy))

    def test_pobranie_pliku_jednorazowym_linkiem_i_usuniecie_go(self) -> None:
        plik = Path(self.katalog) / "wyniki.tar.gz"
        plik.write_bytes(b"\x1f\x8bwyniki")
        self.usluga.wyniki_maszyn.odbierz.return_value = Wynik(plik, "linux-gniazdo-2-wyniki.tar.gz", 8, "127.0.0.1", 0.0)
        status, naglowki, tresc = self.zapytanie("GET", "/api/maszyny/wyniki/plik?t=tok")
        self.assertEqual((status, tresc), (200, b"\x1f\x8bwyniki"))
        self.assertEqual(naglowki["content-type"], "application/gzip")
        self.assertEqual(naglowki["content-length"], "8")
        self.assertEqual(naglowki["content-disposition"], 'attachment; filename="linux-gniazdo-2-wyniki.tar.gz"')
        self.assertEqual(naglowki["x-content-type-options"], "nosniff")
        # Usługa kasuje plik po wysłaniu ostatniego bajtu, więc klient może odczytać odpowiedź chwilę wcześniej.
        czekaj_az(lambda: not plik.exists(), krok_s=0.01)
        self.assertFalse(plik.exists())
        self.usluga.wyniki_maszyn.odbierz.assert_called_once_with("tok", "127.0.0.1")

    def test_niewazny_link(self) -> None:
        self.usluga.wyniki_maszyn.odbierz.side_effect = BladAkcji("token-niewazny", "Link do pobrania wygasł. Pobierz wyniki jeszcze raz.")
        status, _, dane = self.json("GET", "/api/maszyny/wyniki/plik?t=zly")
        self.assertEqual((status, dane["kod"]), (403, "token-niewazny"))
        status, _, dane = self.json("GET", "/api/maszyny/wyniki/plik")
        self.assertEqual((status, dane["kod"]), (403, "token-niewazny"))


if __name__ == "__main__":
    unittest.main()
