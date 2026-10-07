import os
import unittest
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import sprawdzenie
from danaco_diagnostic.kontekst import Kontekst

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne, zapisz_klucz


class TestSamokontroli(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, nasluch=["127.0.0.1", "10.77.0.2"])
        for nazwa in ("app", "logs", "dane"):
            (self.u.wyjscie / nazwa).mkdir(parents=True)

    def wyniki(self) -> list[tuple[str, str]]:
        with mock.patch.object(sprawdzenie, "_nasluch", return_value=[]):
            return sprawdzenie.sprawdz_instalacje(self.u)

    def test_brakujacy_katalog_nie_dostaje_oceny_praw(self) -> None:
        teksty = [t for _, t in self.wyniki()]
        self.assertIn(("BŁĄD", f"Brak katalogu {self.u.wyjscie / 'diagnostic-config'}."), self.wyniki())
        self.assertFalse(any("diagnostic-config/" in t for t in teksty), teksty)
        self.assertTrue(any(t.startswith("W app/ są pliki") or t.startswith("Pliki w app/") for t in teksty))

    def test_klucz_cudzego_wlasciciela_i_klucz_ze_zlymi_prawami(self) -> None:
        zapisz_klucz(self.katalog)
        if os.geteuid() != 0:
            self.assertIn(("BŁĄD", f"Klucz serwerów musi należeć do roota (należy do użytkownika o numerze {os.geteuid()})."), self.wyniki())
        with mock.patch.object(type(self.u.klucz_serwerow), "stat", return_value=SimpleNamespace(st_uid=0, st_mode=0o100644)):
            self.assertIn(("BŁĄD", "Klucz serwerów musi mieć prawa 0600 (ma 644)."), sprawdzenie._klucz(self.u))

    def test_brak_klucza_przy_sasiedzie_to_blad(self) -> None:
        u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}])
        self.assertEqual(sprawdzenie._klucz(u)[0][0], "BŁĄD")
        self.assertEqual(sprawdzenie._klucz(self.u)[0][0], "UWAGA")

    def test_skrypt_pomiaru_musi_byc_czytelny_dla_bramy(self) -> None:
        plik = self.u.katalog_aplikacji / "pomiar" / "o.js"
        self.assertEqual(sprawdzenie._skrypt_pomiaru(self.u)[0], "BŁĄD")
        plik.parent.mkdir()
        plik.write_text("(function () {}());\n", encoding="utf-8")
        plik.chmod(0o640)
        self.assertEqual(sprawdzenie._skrypt_pomiaru(self.u)[0], "BŁĄD")
        plik.chmod(0o644)
        self.assertEqual(sprawdzenie._skrypt_pomiaru(self.u)[0], "OK")
        self.assertIn(sprawdzenie._skrypt_pomiaru(self.u), self.wyniki())


class TestNasluchu(PrzypadekZKatalogiem):
    def nasluch(self, wyjscie_ss: str) -> list[tuple[str, str]]:
        u = ustawienia_probne(self.katalog, port=8960, nasluch=["127.0.0.1", "10.77.0.2"])
        return sprawdzenie._nasluch(Kontekst(u, wykonawca=lambda argv, czas_s: (0, wyjscie_ss)), u)

    def test_nasluch_tylko_na_adresach_z_ustawien(self) -> None:
        wynik = self.nasluch("LISTEN 0 32 127.0.0.1:8960 0.0.0.0:*\nLISTEN 0 32 10.77.0.2:8960 0.0.0.0:*\nLISTEN 0 4096 0.0.0.0:22 0.0.0.0:*\n")
        self.assertEqual(wynik, [("OK", "Nasłuch tylko na 10.77.0.2, 127.0.0.1:8960.")])

    def test_nasluch_na_adresie_publicznym_to_blad(self) -> None:
        wynik = self.nasluch("LISTEN 0 32 127.0.0.1:8960 0.0.0.0:*\nLISTEN 0 32 0.0.0.0:8960 0.0.0.0:*\n")
        self.assertEqual(wynik[0][0], "BŁĄD")
        self.assertIn("0.0.0.0", wynik[0][1])

    def test_brak_nasluchu_i_brak_jednego_adresu(self) -> None:
        self.assertEqual(self.nasluch("")[0][0], "BŁĄD")
        wynik = self.nasluch("LISTEN 0 32 127.0.0.1:8960 0.0.0.0:*\n")
        self.assertEqual([p for p, _ in wynik], ["OK", "UWAGA"])


if __name__ == "__main__":
    unittest.main()
