# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import unittest
from unittest import mock

from danaco_diagnostic import updates
from danaco_diagnostic import package_hold as wp
from danaco_diagnostic.actions import Akcje

from .management_helpers import PodstawaZarzadzania


class PodstawaWstrzymania(PodstawaZarzadzania):
    def setUp(self) -> None:
        super().setUp()
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.pakiety = {"zfs-dkms": ("ii ", "2.4.0-1"), "nginx": ("hi ", "1.28.0-1"), "stary": ("rc ", "1.0-1")}
        self.kod_apt_mark = 0
        self.zmienia_stan = True

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[0] == "dpkg-query":
            skrot_i_wersja = self.pakiety.get(argv[-1])
            return (0, f"{skrot_i_wersja[0]}|{skrot_i_wersja[1]}\n") if skrot_i_wersja else (1, "dpkg-query: no packages found matching\n")
        if argv[0] == "apt-mark":
            if self.kod_apt_mark:
                return self.kod_apt_mark, "E: Unable to lock the administration directory\n"
            if self.zmienia_stan:
                skrot, wersja = self.pakiety[argv[-1]]
                self.pakiety[argv[-1]] = (("h" if argv[1] == "hold" else "i") + skrot[1:], wersja)
            return 0, ""
        return None

    def zmiany_apt_mark(self) -> list[list[str]]:
        return [a for a in self.wewnetrzne() if a[0] == "apt-mark"]


class TestWalidacjiPakietu(PodstawaWstrzymania):
    def test_poprawne_nazwy(self) -> None:
        for nazwa in ("nginx", "libc6", "g++-14", "python3.13", "linux-image-7.0.0-38-generic"):
            self.assertEqual(wp.waliduj_cel(wp.WSTRZYMAJ, {"pakiet": nazwa}), {"pakiet": nazwa})

    def test_zle_cele(self) -> None:
        for cel in ({"pakiet": "Nginx"}, {"pakiet": "a"}, {"pakiet": "nginx; id"}, {"pakiet": "-o"}, {"pakiet": "nginx:amd64"}, {"pakiet": 5}, {"pakiet": "nginx", "x": 1}, {}, None, "nginx"):
            with self.subTest(cel=cel):
                self.assertEqual(self.kod_bledu(wp.waliduj_cel, wp.WSTRZYMAJ, cel), "zle-zadanie")

    def test_serwer_odrzuca_zly_cel_przed_przygotowaniem(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, wp.WSTRZYMAJ, {"pakiet": "x y"}), "zle-zadanie")


class TestWstrzymania(PodstawaWstrzymania):
    def test_opis_w_oknie_potwierdzenia(self) -> None:
        opis = self.przygotuj(wp.WSTRZYMAJ, {"pakiet": "zfs-dkms"})
        self.assertEqual(opis["opis"], "Wstrzymać aktualizacje pakietu zfs-dkms na serwerze danaco-nexus?")
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("srednie", "tak"))
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertIn({"etykieta": "Zainstalowana wersja", "wartosc": "2.4.0-1"}, opis["szczegoly"])
        self.assertEqual(self.zmiany_apt_mark(), [])

    def test_wykonanie_wstrzymuje_i_sprawdza_stan(self) -> None:
        wynik = self.wykonaj(self.przygotuj(wp.WSTRZYMAJ, {"pakiet": "zfs-dkms"})["token"])
        self.assertIn("zfs-dkms został wstrzymany", wynik["komunikat"])
        self.assertEqual(self.zmiany_apt_mark(), [["apt-mark", "hold", "zfs-dkms"]])
        self.assertEqual(self.pakiety["zfs-dkms"][0], "hi ")

    def test_wpis_w_dzienniku_akcji(self) -> None:
        self.wykonaj(self.przygotuj(wp.WSTRZYMAJ, {"pakiet": "zfs-dkms"})["token"])
        self.assertTrue(any("akcja=wstrzymaj-pakiet" in tekst and "zdarzenie=wykonanie" in tekst and "wynik=ok" in tekst for _, tekst in self.wpisy))

    def test_pakiet_juz_wstrzymany_albo_niezainstalowany_to_odmowa(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, wp.WSTRZYMAJ, {"pakiet": "nginx"}), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, wp.WSTRZYMAJ, {"pakiet": "nie-ma"}), "cel-zmienil-sie")
        self.assertEqual(self.kod_bledu(self.przygotuj, wp.WSTRZYMAJ, {"pakiet": "stary"}), "cel-zmienil-sie")

    def test_system_nie_zmienia_stanu_to_blad(self) -> None:
        self.zmienia_stan = False
        token = self.przygotuj(wp.WSTRZYMAJ, {"pakiet": "zfs-dkms"})["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")

    def test_blad_apt_mark_ma_komunikat_systemu(self) -> None:
        token = self.przygotuj(wp.WSTRZYMAJ, {"pakiet": "zfs-dkms"})["token"]
        self.kod_apt_mark = 100
        with self.assertRaises(Exception) as blad:
            self.wykonaj(token)
        self.assertIn("Unable to lock", blad.exception.komunikat)

    def test_stan_zmieniony_miedzy_podgladem_a_wykonaniem(self) -> None:
        token = self.przygotuj(wp.WSTRZYMAJ, {"pakiet": "zfs-dkms"})["token"]
        self.pakiety["zfs-dkms"] = ("hi ", "2.4.0-1")
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.assertEqual(self.zmiany_apt_mark(), [])


class TestZdjeciaWstrzymania(PodstawaWstrzymania):
    def test_opis_i_wykonanie(self) -> None:
        opis = self.przygotuj(wp.ZDEJMIJ, {"pakiet": "nginx"})
        self.assertEqual(opis["opis"], "Zdjąć wstrzymanie pakietu nginx na serwerze danaco-nexus?")
        self.assertEqual(opis["ryzyko"], "srednie")
        wynik = self.wykonaj(opis["token"])
        self.assertIn("Wstrzymanie pakietu nginx zostało zdjęte", wynik["komunikat"])
        self.assertEqual(self.zmiany_apt_mark(), [["apt-mark", "unhold", "nginx"]])
        self.assertEqual(self.pakiety["nginx"][0], "ii ")

    def test_pakiet_niewstrzymany_to_odmowa(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, wp.ZDEJMIJ, {"pakiet": "zfs-dkms"}), "cel-niedozwolony")


class TestBlokadyApt(PodstawaWstrzymania):
    def test_trwajaca_instalacja_blokuje_zmiane(self) -> None:
        with mock.patch.object(updates, "zadanie_trwa", return_value=True):
            self.assertEqual(self.kod_bledu(self.przygotuj, wp.WSTRZYMAJ, {"pakiet": "zfs-dkms"}), "cel-niedozwolony")
        self.assertEqual(self.zmiany_apt_mark(), [])

    def test_zajety_apt_blokuje_zmiane(self) -> None:
        with mock.patch.object(updates, "apt_zajety", return_value={"zajety": True, "proces": "apt"}):
            self.assertEqual(self.kod_bledu(self.przygotuj, wp.ZDEJMIJ, {"pakiet": "nginx"}), "cel-niedozwolony")


if __name__ == "__main__":
    unittest.main()
