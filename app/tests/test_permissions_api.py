# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
from unittest import mock

from danaco_diagnostic.permissions_previews import PodgladyUprawnien
from danaco_diagnostic.authentication import BladAkcji

from .test_server import PodstawaSerwera


class TestUprawnienWApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.pliki = mock.Mock()
        self.usluga.podglady_uprawnien = PodgladyUprawnien()
        self.naglowki = {"Origin": "null"}

    def zaloguj_sie(self) -> None:
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def test_wymaga_sesji(self) -> None:
        for operacja, tresc in (("odczyt", {"sciezki": ["/tmp/x"]}), ("podglad", {"sciezka": "/tmp/x", "prawa": "644"}),
                                ("ustaw", {"sciezka": "/tmp/x", "prawa": "644"})):
            with self.subTest(operacja=operacja):
                status, _, dane = self.json("POST", "/api/pliki/uprawnienia/" + operacja, {"serwer": "danaco-nexus", **tresc}, self.naglowki)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.pliki.json.assert_not_called()

    PODGLAD = {"sciezka": "/tmp/x", "rekurencja": True, "wpisy": {"pliki": 3, "katalogi": 1}, "ino": 77, "dev": 5, "uwagi": [], "pominiete": {}}
    TRESC = {"serwer": "danaco-nexus", "sciezka": "/tmp/x", "prawa": "750", "rekurencja": True}

    def podglad(self, tresc=None) -> dict:
        self.usluga.pliki.json.return_value = dict(self.PODGLAD)
        status, _, dane = self.json("POST", "/api/pliki/uprawnienia/podglad", tresc or self.TRESC, self.naglowki)
        self.assertEqual(status, 200)
        return dane

    def test_odczyt_i_podglad_przekazuja_tylko_znane_pola(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"wpisy": [], "konta": ["root"], "grupy": ["root"]}
        status, _, dane = self.json("POST", "/api/pliki/uprawnienia/odczyt", {"serwer": "danaco-server", "sciezki": ["/tmp/x"]}, self.naglowki)
        self.assertEqual((status, dane["konta"]), (200, ["root"]))
        self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-server", "uprawnienia-odczyt", {"sciezki": ["/tmp/x"]}))
        dane = self.podglad({**self.TRESC, "obce": "pole", "podglad_wpisow": 1})
        self.assertEqual(self.usluga.pliki.json.call_args.args[:3], ("danaco-nexus", "uprawnienia-podglad", {"sciezka": "/tmp/x", "prawa": "750", "rekurencja": True}))
        self.assertEqual(self.usluga.pliki.json.call_args.kwargs["czas_s"], 130)
        self.assertEqual((dane["wazny_s"], "." in dane["token_podgladu"]), (300, True))

    def test_zmiana_wymaga_podgladu_i_trafia_do_dziennika_ze_stanem_przed_i_po(self) -> None:
        self.zaloguj_sie()
        token = self.podglad()["token_podgladu"]
        self.usluga.pliki.json.return_value = {"sciezka": "/tmp/x", "bylo": {"wlasciciel": "admin", "prawa": "0644"}, "jest": {"wlasciciel": "admin", "prawa": "0600"},
                                               "zmieniono": {"pliki": 1, "katalogi": 0}, "liczba_bledow": 1, "bledy": [{"sciezka": "/tmp/x/a", "kod": "eperm", "komunikat": "x"}],
                                               "dziennik_cofania": "/logs/uprawnienia-cofanie-1.jsonl", "uwagi": []}
        status, _, dane = self.json("POST", "/api/pliki/uprawnienia/ustaw", {**self.TRESC, "token_podgladu": token}, self.naglowki)
        self.assertEqual((status, dane["jest"]["prawa"]), (200, "0600"))
        zdalne = self.usluga.pliki.json.call_args.args[2]
        self.assertEqual((zdalne["oczekiwany_ino"], zdalne["oczekiwany_dev"], zdalne["podglad_wpisow"]), (77, 5, 4))
        self.assertRegex(zdalne["id_operacji"], r"^[0-9a-f]{16}$")
        wpisy = [tekst for _, tekst in self.wpisy if "akcja=pliki-uprawnienia-ustaw" in tekst]
        self.assertIn("zdarzenie=start", wpisy[0])
        self.assertIn(zdalne["id_operacji"], wpisy[0])
        self.assertIn("wynik=czesciowo", wpisy[1])
        self.assertIn('"bylo":{"prawa":"0644","wlasciciel":"admin"}', wpisy[1])
        self.assertIn('"bledy":[{"kod":"eperm","sciezka":"/tmp/x/a"}]', wpisy[1])
        self.assertIn("uprawnienia-cofanie-1.jsonl", wpisy[1])

    def test_zmiana_bez_tokenu_z_innymi_parametrami_albo_drugi_raz_jest_odrzucona(self) -> None:
        self.zaloguj_sie()
        token = self.podglad()["token_podgladu"]
        self.usluga.pliki.json.reset_mock()
        for tresc in ({**self.TRESC}, {**self.TRESC, "prawa": "777", "token_podgladu": token}, {**self.TRESC, "token_podgladu": token}):
            status, _, dane = self.json("POST", "/api/pliki/uprawnienia/ustaw", tresc, self.naglowki)
            self.assertEqual((status, dane["kod"]), (409, "podglad-niewazny"))
        self.usluga.pliki.json.assert_not_called()
        self.assertTrue(any("wynik=blad:podglad-niewazny" in tekst for _, tekst in self.wpisy))

    def test_odmowa_serwera_docelowego_jest_w_dzienniku_i_ma_kod_http(self) -> None:
        self.zaloguj_sie()
        token = self.podglad()["token_podgladu"]
        self.usluga.pliki.json.side_effect = BladAkcji("uprawnienia-dowiazanie", "/etc/odnosnik: to dowiązanie.")
        status, _, dane = self.json("POST", "/api/pliki/uprawnienia/ustaw", {**self.TRESC, "token_podgladu": token}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (403, "uprawnienia-dowiazanie"))
        self.assertTrue(any("akcja=pliki-uprawnienia-ustaw" in tekst and "wynik=blad:uprawnienia-dowiazanie" in tekst and "uprawnienia-cofanie-" in tekst for _, tekst in self.wpisy))
