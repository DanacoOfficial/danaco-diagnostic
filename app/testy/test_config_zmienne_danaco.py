"""Edytor zmiennych Danaco: odczyt rejestru i zamrożenia, kontrola typów, budowa zmiany, ścieżki zakresu i krok zastosowania."""

import json
import unittest
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import config_akcje, config_zakres, config_zasoby, config_zmienne_danaco as zd
from danaco_diagnostic.uwierzytelnianie import BladAkcji

REJESTR = {"opis": "rejestr", "format": 1, "zmienne": {
    "DANACO_CODE_CLI_GATEWAY_PORT": {"wartosc": None, "domyslna": 18480, "typ": "liczba", "program": "danaco-code-cli-gateway", "opis": "port", "skutek": "restart"},
    "DANACO_CODE_CLI_HISTORY_LIMIT": {"wartosc": 300, "domyslna": 200, "typ": "liczba", "program": "danaco-code-cli", "opis": "historia", "skutek": "od razu"},
    "DANACO_CODE_CLI_GATEWAY_EXCLUDING_STATUS_CODES": {"wartosc": None, "domyslna": [401, 403, 429], "typ": "lista", "program": "danaco-code-cli-gateway", "opis": "kody", "skutek": ""},
    "DANACO_CODE_CLI_PRODUCT_NAME": {"wartosc": None, "domyslna": "Danaco Code CLI", "typ": "tekst", "program": "danaco-code-cli-launcher", "opis": "nazwa", "skutek": ""},
    "DANACO_CODE_CLI_SESSION_GATEWAY_CONNECT_TIMEOUT_SECONDS": {"wartosc": None, "domyslna": 1.0, "typ": "liczba", "program": "danaco-code-cli-session-namespace", "opis": "t", "skutek": ""},
}}
ZASADY = {"opis": "zasady", "DANACO_CODE_CLI_VERSION_FREEZE": "2.1.301"}


class ZmienneDanaco(unittest.TestCase):
    def setUp(self) -> None:
        pliki = {zd.PLIK_ZMIENNYCH: json.dumps(REJESTR), zd.PLIK_ZASAD: json.dumps(ZASADY)}
        self.latki = [mock.patch.object(config_zakres, "czytaj_tekst", side_effect=lambda u, s: pliki.get(s)),
                      mock.patch.object(config_zakres, "wersja_plikow", return_value="baza1")]
        for latka in self.latki:
            latka.start()

    def tearDown(self) -> None:
        for latka in self.latki:
            latka.stop()

    def test_odczyt_ma_zamrozenie_na_poczatku_i_wartosci_efektywne(self) -> None:
        odczyt = zd.odczytaj(None)
        self.assertEqual(odczyt["baza"], "baza1")
        self.assertEqual(odczyt["zmienne"][0]["nazwa"], zd.ZAMROZENIE)
        self.assertEqual(odczyt["zmienne"][0]["wartosc"], "2.1.301")
        wpisy = {w["nazwa"]: w for w in odczyt["zmienne"]}
        self.assertEqual(wpisy["DANACO_CODE_CLI_GATEWAY_PORT"]["efektywna"], 18480)
        self.assertFalse(wpisy["DANACO_CODE_CLI_GATEWAY_PORT"]["jawna"])
        self.assertTrue(wpisy["DANACO_CODE_CLI_GATEWAY_PORT"]["posrednik"])
        self.assertEqual(wpisy["DANACO_CODE_CLI_HISTORY_LIMIT"]["efektywna"], 300)

    def test_kontrola_typow(self) -> None:
        s = zd.sprawdz_wartosc
        self.assertEqual(s("DANACO_CODE_CLI_X", "liczba", 10, 12.0), 12)
        self.assertEqual(s("DANACO_CODE_CLI_X", "liczba", 1.0, 0.5), 0.5)
        self.assertEqual(s("DANACO_CODE_CLI_X", "lista", [1, 2], [401]), [401])
        self.assertEqual(s("DANACO_CODE_CLI_X", "lista", ["a"], [" b "]), ["b"])
        self.assertEqual(s(zd.ZAMROZENIE, "wersja", None, " 2.1.302 "), "2.1.302")
        self.assertIsNone(s("DANACO_CODE_CLI_X", "liczba", 10, None))
        for typ, domyslna, wartosc in (("liczba", 10, 1.5), ("liczba", 10, -1), ("liczba", 10, True), ("liczba", 10, "5"), ("lista", [1], ["a"]),
                                       ("lista", ["a"], [""]), ("tekst", "a", ""), ("tekst", "a", "x\ny"), ("wersja", None, "najnowsza")):
            with self.subTest(typ=typ, wartosc=wartosc), self.assertRaises(BladAkcji):
                s("DANACO_CODE_CLI_X", typ, domyslna, wartosc)
        with self.assertRaises(BladAkcji):
            s("DANACO_CODE_CLI_GATEWAY_PORT", "liczba", 18480, 70000)

    def test_zmiana_dotyka_tylko_zmienionych_plikow_i_pola_wartosc(self) -> None:
        zm = zd.zbuduj_zmiane(None, None, {"rodzaj": zd.RODZAJ, "baza": "baza1", "zmienne": {"DANACO_CODE_CLI_HISTORY_LIMIT": None, "DANACO_CODE_CLI_PRODUCT_NAME": "Danaco CLI"}})
        self.assertEqual(list(zm.pliki), [zd.PLIK_ZMIENNYCH])
        nowe = json.loads(zm.pliki[zd.PLIK_ZMIENNYCH])
        self.assertIsNone(nowe["zmienne"]["DANACO_CODE_CLI_HISTORY_LIMIT"]["wartosc"])
        self.assertEqual(nowe["zmienne"]["DANACO_CODE_CLI_HISTORY_LIMIT"]["domyslna"], 200)
        self.assertEqual(nowe["zmienne"]["DANACO_CODE_CLI_PRODUCT_NAME"]["wartosc"], "Danaco CLI")
        self.assertEqual(len(zm.roznice), 2)
        self.assertEqual(zm.serwery, list(config_zakres.SERWERY))

    def test_zamrozenie_zmienia_zasady_wydan(self) -> None:
        zm = zd.zbuduj_zmiane(None, None, {"rodzaj": zd.RODZAJ, "zmienne": {zd.ZAMROZENIE: None}})
        self.assertEqual(list(zm.pliki), [zd.PLIK_ZASAD])
        self.assertIsNone(json.loads(zm.pliki[zd.PLIK_ZASAD])[zd.ZAMROZENIE])
        self.assertEqual(json.loads(zm.pliki[zd.PLIK_ZASAD])["opis"], "zasady")

    def test_zmienna_posrednika_podnosi_uwagi_o_ponownym_uruchomieniu(self) -> None:
        zm = zd.zbuduj_zmiane(None, None, {"rodzaj": zd.RODZAJ, "zmienne": {"DANACO_CODE_CLI_GATEWAY_EXCLUDING_STATUS_CODES": [401, 403]}})
        self.assertTrue(any("Pośrednik kont modelu" in u for u in zm.uwagi))

    def test_odmowy(self) -> None:
        with self.assertRaises(BladAkcji):
            zd.zbuduj_zmiane(None, None, {"rodzaj": zd.RODZAJ, "baza": "inna", "zmienne": {}})
        with self.assertRaises(BladAkcji):
            zd.zbuduj_zmiane(None, None, {"rodzaj": zd.RODZAJ, "zmienne": {"DANACO_CODE_CLI_NOWA": 1}})
        with self.assertRaises(BladAkcji):
            zd.zbuduj_zmiane(None, None, {"rodzaj": zd.RODZAJ, "zmienne": {"DANACO_CODE_CLI_HISTORY_LIMIT": 300}, "inne": 1})
        bez = zd.zbuduj_zmiane(None, None, {"rodzaj": zd.RODZAJ, "zmienne": {"DANACO_CODE_CLI_HISTORY_LIMIT": 300}})
        self.assertEqual(bez.pliki, {})


class ZakresIAkcje(unittest.TestCase):
    def test_sciezki_zakresu(self) -> None:
        self.assertIn(zd.RODZAJ, config_zakres.RODZAJE)
        for sciezka in (zd.PLIK_ZMIENNYCH, zd.PLIK_ZASAD):
            config_zakres.sprawdz_sciezke(zd.RODZAJ, sciezka)
        with self.assertRaises(BladAkcji):
            config_zakres.sprawdz_sciezke(zd.RODZAJ, "danaco-code-cli-config/code-cli/inny.json")
        self.assertEqual(config_zasoby.ETYKIETY_RODZAJOW[zd.RODZAJ], "Zmienne Danaco")

    def test_akcja_zastosowania(self) -> None:
        self.assertIn(config_akcje.ZASTOSUJ_ZMIENNE, config_akcje.AKCJE)
        self.assertEqual(config_akcje.waliduj_cel(config_akcje.ZASTOSUJ_ZMIENNE, {"serwer": "danaco-nexus"}), {"serwer": "danaco-nexus"})
        with self.assertRaises(BladAkcji):
            config_akcje.waliduj_cel(config_akcje.ZASTOSUJ_ZMIENNE, {"serwer": "danaco-web"})
        u = SimpleNamespace(serwer="danaco-server")
        with self.assertRaises(BladAkcji):
            config_akcje.wykonaj(None, u, config_akcje.ZASTOSUJ_ZMIENNE, {"serwer": "danaco-nexus"})

    def test_kroki_po_zapisie_na_obu_serwerach(self) -> None:
        u = SimpleNamespace(serwer="danaco-server", sasiad=lambda s: object())
        kroki = config_zasoby._nastepne(u, zd.RODZAJ, [], ["danaco-server", "danaco-nexus"], zd.IDENTYFIKATOR, True)
        self.assertEqual([k["serwer"] for k in kroki], ["danaco-server", "danaco-nexus"])
        self.assertTrue(all(k["akcja"] == "zastosuj-zmienne-danaco" for k in kroki))
        self.assertEqual([k["serwer"] for k in config_zasoby._nastepne(u, zd.RODZAJ, [], ["danaco-server", "danaco-nexus"], zd.IDENTYFIKATOR, False)], ["danaco-server"])

    def test_zastosowanie_uruchamia_posrednika_tylko_gdy_rejestr_nowszy(self) -> None:
        plik = mock.Mock()
        plik.stat.return_value = SimpleNamespace(st_mtime=1000.0)
        korzen = mock.MagicMock()
        korzen.__truediv__.return_value = plik
        u = SimpleNamespace(serwer="danaco-server", serwer_wydaje_polecenia=True, danaco_config=SimpleNamespace(korzen=korzen))
        with mock.patch.object(zd, "blokada_zapisu"), mock.patch.object(zd, "uruchom_poza_sandbox") as uruchom:
            uruchom.return_value = (0, "@2000\n")
            self.assertEqual(zd.zastosuj(None, u)["szczegoly"]["posrednik"], "aktualny")
            uruchom.return_value = None
            uruchom.side_effect = [(0, "@500\n"), (0, ""), (0, "active\n")]
            self.assertEqual(zd.zastosuj(None, u)["szczegoly"]["posrednik"], "uruchomiony ponownie")
            self.assertEqual(uruchom.call_args_list[-2].args[1], ["systemctl", "try-restart", zd.USLUGA_POSREDNIKA])


if __name__ == "__main__":
    unittest.main()
