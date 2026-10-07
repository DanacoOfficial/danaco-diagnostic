from unittest import mock

from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .test_serwer import PodstawaSerwera


class TestUprawnienWApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.pliki = mock.Mock()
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

    def test_odczyt_i_podglad_przekazuja_tylko_znane_pola(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"wpisy": [], "konta": ["root"], "grupy": ["root"]}
        status, _, dane = self.json("POST", "/api/pliki/uprawnienia/odczyt", {"serwer": "danaco-server", "sciezki": ["/tmp/x"]}, self.naglowki)
        self.assertEqual((status, dane["konta"]), (200, ["root"]))
        self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-server", "uprawnienia-odczyt", {"sciezki": ["/tmp/x"]}))
        self.usluga.pliki.json.return_value = {"wpisy": {"pliki": 3, "katalogi": 1}}
        tresc = {"serwer": "danaco-nexus", "sciezka": "/tmp/x", "prawa": "750", "rekurencja": True, "obce": "pole"}
        status, _, _ = self.json("POST", "/api/pliki/uprawnienia/podglad", tresc, self.naglowki)
        self.assertEqual(status, 200)
        self.assertEqual(self.usluga.pliki.json.call_args.args[:3], ("danaco-nexus", "uprawnienia-podglad", {"sciezka": "/tmp/x", "prawa": "750", "rekurencja": True}))
        self.assertEqual(self.usluga.pliki.json.call_args.kwargs["czas_s"], 130)

    def test_zmiana_trafia_do_dziennika_ze_stanem_przed_i_po(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"sciezka": "/tmp/x", "bylo": {"wlasciciel": "admin", "prawa": "0644"}, "jest": {"wlasciciel": "admin", "prawa": "0600"},
                                               "zmieniono": {"pliki": 1, "katalogi": 0}, "liczba_bledow": 0}
        status, _, dane = self.json("POST", "/api/pliki/uprawnienia/ustaw", {"serwer": "danaco-nexus", "sciezka": "/tmp/x", "prawa": "600"}, self.naglowki)
        self.assertEqual((status, dane["jest"]["prawa"]), (200, "0600"))
        wpis = next(tekst for _, tekst in self.wpisy if "akcja=pliki-uprawnienia-ustaw" in tekst)
        self.assertIn("wynik=ok", wpis)
        self.assertIn('"bylo":{"prawa":"0644","wlasciciel":"admin"}', wpis)
        self.assertIn('"jest":{"prawa":"0600","wlasciciel":"admin"}', wpis)

    def test_odmowa_jest_w_dzienniku_i_ma_kod_http(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.side_effect = BladAkcji("uprawnienia-systemowe", "/etc: to plik systemowy.")
        status, _, dane = self.json("POST", "/api/pliki/uprawnienia/ustaw", {"serwer": "danaco-nexus", "sciezka": "/etc", "prawa": "777"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (403, "uprawnienia-systemowe"))
        self.assertTrue(any("akcja=pliki-uprawnienia-ustaw" in tekst and "wynik=blad:uprawnienia-systemowe" in tekst for _, tekst in self.wpisy))
