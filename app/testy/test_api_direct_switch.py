import json
import unittest

from danaco_diagnostic import akcje_zarzadzania
from danaco_diagnostic import api_direct_switch as ads
from danaco_diagnostic.akcje import Akcje

from .pomoce_zarzadzania import PodstawaZarzadzania


class PodstawaPrzelacznika(PodstawaZarzadzania):
    def setUp(self) -> None:
        super().setUp()
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.direct = False
        self.firewall = True
        self.consistent = True
        self.helper_code = 0

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[:1] != [ads.HELPER[0]]:
            return None
        if argv[1] == "status":
            return 0, json.dumps({"direct_requested": self.direct, "firewall_active": self.firewall, "consistent": self.consistent}) + "\n"
        if self.helper_code:
            return self.helper_code, "danaco-api-direct-switch: wymagany root\n"
        self.direct = argv[1] == "on"
        self.firewall = not self.direct
        return 0, json.dumps({"direct_requested": self.direct}) + "\n"

    def wywolania_pomocnika(self) -> list[list[str]]:
        return [a for a in self.wewnetrzne() if a[:1] == [ads.HELPER[0]] and a[1] != "status"]


class TestPrzelacznika(PodstawaPrzelacznika):
    def test_cel_pusty_i_rejestracja_akcji(self) -> None:
        self.assertEqual(ads.waliduj_cel(ads.ON, {}), {})
        self.assertEqual(self.kod_bledu(ads.waliduj_cel, ads.ON, {"x": 1}), "zle-zadanie")
        for akcja in ads.AKCJE:
            self.assertIn(akcja, akcje_zarzadzania.AKCJE)
            self.assertIn(akcja, akcje_zarzadzania.TYLKO_LOKALNIE)
            self.assertTrue(akcje_zarzadzania.wymaga_hasla(self.u, akcja, {}))

    def test_opis_wlaczenia_ostrzega_i_ma_wysokie_ryzyko(self) -> None:
        opis = self.przygotuj(ads.ON, {})
        self.assertEqual(opis["opis"], "Włączyć połączenie bezpośrednie z silnikiem na serwerze danaco-nexus?")
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("wysokie", "tak"))
        self.assertTrue(any("z pominięciem bramy" in tekst for tekst in opis["ostrzezenia"]))
        self.assertIn({"etykieta": "Stan teraz", "wartosc": "tylko przez bramę API"}, opis["szczegoly"])
        self.assertEqual(self.wywolania_pomocnika(), [])

    def test_wlaczenie_wola_pomocnika_i_sprawdza_stan(self) -> None:
        wynik = self.wykonaj(self.przygotuj(ads.ON, {})["token"])
        self.assertIn("Połączenie bezpośrednie z silnikiem jest włączone", wynik["komunikat"])
        self.assertEqual(self.wywolania_pomocnika(), [[ads.HELPER[0], "on"]])
        self.assertTrue(wynik["szczegoly"]["direct_requested"])
        self.assertFalse(wynik["szczegoly"]["firewall_active"])

    def test_wylaczenie_przywraca_tylko_brame(self) -> None:
        self.direct, self.firewall = True, False
        opis = self.przygotuj(ads.OFF, {})
        self.assertEqual(opis["ryzyko"], "srednie")
        wynik = self.wykonaj(opis["token"])
        self.assertIn("wszystko znów idzie wyłącznie przez bramę API", wynik["komunikat"])
        self.assertEqual(self.wywolania_pomocnika(), [[ads.HELPER[0], "off"]])
        self.assertTrue(self.firewall)

    def test_stan_juz_taki_jak_zadany_to_odmowa(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, ads.OFF, {}), "cel-niedozwolony")
        self.direct = True
        self.assertEqual(self.kod_bledu(self.przygotuj, ads.ON, {}), "cel-niedozwolony")

    def test_blad_pomocnika_ma_komunikat_systemu(self) -> None:
        token = self.przygotuj(ads.ON, {})["token"]
        self.helper_code = 2
        with self.assertRaises(Exception) as blad:
            self.wykonaj(token)
        self.assertIn("wymagany root", blad.exception.komunikat)

    def test_niezgodny_stan_po_zmianie_to_blad(self) -> None:
        token = self.przygotuj(ads.ON, {})["token"]
        self.consistent = False
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")

    def test_nieczytelny_stan_to_blad_odczytu(self) -> None:
        self.symuluj = lambda argv: (0, "to nie jest json\n") if argv[:1] == [ads.HELPER[0]] else None
        self.assertEqual(self.kod_bledu(self.przygotuj, ads.ON, {}), "blad-wykonania")

    def test_wpis_w_dzienniku_akcji(self) -> None:
        self.wykonaj(self.przygotuj(ads.ON, {})["token"])
        self.assertTrue(any("akcja=api-direct-on" in tekst and "zdarzenie=wykonanie" in tekst and "wynik=ok" in tekst for _, tekst in self.wpisy))


if __name__ == "__main__":
    unittest.main()
