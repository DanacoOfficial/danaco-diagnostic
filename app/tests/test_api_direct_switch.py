# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import time
import unittest

from danaco_diagnostic import management_actions
from danaco_diagnostic import api_direct_switch as ads
from danaco_diagnostic.actions import Akcje

from .management_helpers import PodstawaZarzadzania


class PodstawaPrzelacznika(PodstawaZarzadzania):
    def setUp(self) -> None:
        super().setUp()
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.direct = False
        self.firewall = True
        self.consistent = True
        self.helper_code = 0
        self.request_code = 0
        self.request_id = "0123456789abcdef0123456789abcdef"
        self.signed: list[str] = []

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[:1] != [ads.HELPER[0]]:
            return None
        if argv[1] == "status":
            return 0, json.dumps({"direct_requested": self.direct, "firewall_active": self.firewall, "consistent": self.consistent}) + "\n"
        if argv[1] == "request-create":
            if self.request_code:
                return self.request_code, "danaco-api-direct-switch: hasło nieświeże\n"
            self.signed.append(argv[2])
            return 0, self.request_id + "\n"
        if self.helper_code:
            return self.helper_code, "danaco-api-direct-switch: wymagany root\n"
        if argv[2:] != ["--request", self.request_id] or argv[1] not in self.signed:
            return 1, "danaco-api-direct-switch: brak podpisanego żądania\n"
        self.direct = argv[1] == "on"
        self.firewall = not self.direct
        return 0, json.dumps({"direct_requested": self.direct}) + "\n"

    def wywolania_pomocnika(self) -> list[list[str]]:
        return [a for a in self.wewnetrzne() if a[:1] == [ads.HELPER[0]] and a[1] not in ("status", "request-create")]

    def wywolania_zadan(self) -> list[list[str]]:
        return [a for a in self.wewnetrzne() if a[:1] == [ads.HELPER[0]] and a[1] == "request-create"]


class TestPrzelacznika(PodstawaPrzelacznika):
    def test_cel_pusty_i_rejestracja_akcji(self) -> None:
        self.assertEqual(ads.waliduj_cel(ads.ON, {}), {})
        self.assertEqual(self.kod_bledu(ads.waliduj_cel, ads.ON, {"x": 1}), "zle-zadanie")
        for akcja in ads.AKCJE:
            self.assertIn(akcja, management_actions.AKCJE)
            self.assertIn(akcja, management_actions.TYLKO_LOKALNIE)
            self.assertTrue(management_actions.wymaga_hasla(self.u, akcja, {}))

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
        self.assertEqual(self.wywolania_pomocnika(), [[ads.HELPER[0], "on", "--request", self.request_id]])
        self.assertTrue(wynik["szczegoly"]["direct_requested"])
        self.assertFalse(wynik["szczegoly"]["firewall_active"])

    def test_wylaczenie_przywraca_tylko_brame(self) -> None:
        self.direct, self.firewall = True, False
        opis = self.przygotuj(ads.OFF, {})
        self.assertEqual(opis["ryzyko"], "srednie")
        wynik = self.wykonaj(opis["token"])
        self.assertIn("wszystko znów idzie wyłącznie przez bramę API", wynik["komunikat"])
        self.assertEqual(self.wywolania_pomocnika(), [[ads.HELPER[0], "off", "--request", self.request_id]])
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

    def test_zadanie_niesie_czas_weryfikacji_hasla(self) -> None:
        przed = int(time.time())
        self.wykonaj(self.przygotuj(ads.ON, {})["token"])
        zadania = self.wywolania_zadan()
        self.assertEqual(len(zadania), 1)
        self.assertEqual(zadania[0][:4], [ads.HELPER[0], "request-create", "on", "--password-verified-at"])
        self.assertTrue(przed <= int(zadania[0][4]) <= int(time.time()))

    def test_bez_weryfikacji_hasla_nie_ma_zadania(self) -> None:
        with self.assertRaises(Exception) as blad:
            ads.create_request(self.kontekst(), "on")
        self.assertEqual(blad.exception.kod, "haslo-wymagane")
        self.assertEqual(self.wywolania_zadan(), [])

    def test_odmowa_podpisu_konczy_przed_zmiana_stanu(self) -> None:
        token = self.przygotuj(ads.ON, {})["token"]
        self.request_code = 3
        with self.assertRaises(Exception) as blad:
            self.wykonaj(token)
        self.assertEqual(blad.exception.kod, "blad-wykonania")
        self.assertIn("hasło nieświeże", blad.exception.komunikat)
        self.assertEqual(self.wywolania_pomocnika(), [])
        self.assertFalse(self.direct)

    def test_niepoprawny_identyfikator_zadania_to_blad(self) -> None:
        token = self.przygotuj(ads.ON, {})["token"]
        self.request_id = "../../etc/passwd"
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")
        self.assertEqual(self.wywolania_pomocnika(), [])

    def test_wpis_w_dzienniku_akcji(self) -> None:
        self.wykonaj(self.przygotuj(ads.ON, {})["token"])
        self.assertTrue(any("akcja=api-direct-on" in tekst and "zdarzenie=wykonanie" in tekst and "wynik=ok" in tekst for _, tekst in self.wpisy))


if __name__ == "__main__":
    unittest.main()
