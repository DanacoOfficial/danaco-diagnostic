"""Edytor zmiennych Danaco: odczyt rejestru i zasad wydań, kontrola typów (przełącznik, zakres, wartości dozwolone, kalendarz), budowa zmiany, ścieżki zakresu,
krok zastosowania (apply-variables) uruchamiany sam po zapisie na obu serwerach i alarmy zastosowania."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import config_akcje, config_zakres, config_zasoby, config_zmienne_danaco as zd
from danaco_diagnostic.kontekst import unix_z_iso
from danaco_diagnostic.uwierzytelnianie import BladAkcji

PROXY = "restart:danaco-code-cli-gateway.service"
REJESTR = {"opis": "rejestr", "format": 1, "zmienne": {
    "DANACO_CODE_CLI_GATEWAY_PORT": {"wartosc": None, "domyslna": 18480, "typ": "liczba", "program": "danaco-code-cli-gateway", "opis": "port", "skutek": "restart",
                                     "wykonanie": PROXY, "zakladka": "Code CLI / Proxy kont modelu", "zakres": [1024, 65535]},
    "DANACO_CODE_CLI_HISTORY_LIMIT": {"wartosc": 300, "domyslna": 200, "typ": "liczba", "program": "danaco-code-cli", "opis": "historia", "skutek": "od razu", "wykonanie": "brak"},
    "DANACO_CODE_CLI_GATEWAY_EXCLUDING_STATUS_CODES": {"wartosc": None, "domyslna": [401, 403, 429], "typ": "lista", "program": "danaco-code-cli-gateway", "opis": "kody", "skutek": "",
                                                       "wykonanie": PROXY},
    "DANACO_CODE_CLI_PRODUCT_NAME": {"wartosc": None, "domyslna": "Danaco Code CLI", "typ": "tekst", "program": "danaco-code-cli-launcher", "opis": "nazwa", "skutek": ""},
    "DANACO_CODE_CLI_SESSION_GATEWAY_CONNECT_TIMEOUT_SECONDS": {"wartosc": None, "domyslna": 1.0, "typ": "liczba", "program": "danaco-code-cli-session-namespace", "opis": "t", "skutek": ""},
    "DANACO_CODE_CLI_AUTO_UPDATE_ENABLED": {"wartosc": None, "domyslna": True, "typ": "przelacznik", "program": "danaco-code-cli apply-variables", "opis": "automat",
                                            "skutek": "od razu", "wykonanie": "apply", "zakladka": "Code CLI / Wersje"},
    "DANACO_CODE_CLI_AUTO_UPDATE_SCHEDULE": {"wartosc": None, "domyslna": "*-*-* 03:30:00 UTC", "typ": "tekst", "program": "danaco-code-cli apply-variables", "opis": "harmonogram",
                                             "skutek": "od razu", "wykonanie": "apply", "zakladka": "Code CLI / Wersje", "sprawdzenie": "systemd-analyze calendar"},
}}
ZASADY = {"opis": "zasady", "DANACO_CODE_CLI_STAGING_GRACE_MINUTES": 0, "DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST": True,
          "DANACO_CODE_CLI_ROLLBACK_POINT": "poprzednia-produkcja", "DANACO_CODE_CLI_VERSION_FREEZE": "2.1.301",
          "opisy_zmiennych": {n: {**o, "wykonanie": "brak", "zakladka": "Code CLI / Wersje"} for n, o in zd.OPISY_ZASAD.items()}}


class ZmienneDanaco(unittest.TestCase):
    def setUp(self) -> None:
        self.pliki = {zd.PLIK_ZMIENNYCH: json.dumps(REJESTR), zd.PLIK_ZASAD: json.dumps(ZASADY)}
        self.latki = [mock.patch.object(config_zakres, "czytaj_tekst", side_effect=lambda u, s: self.pliki.get(s)),
                      mock.patch.object(config_zakres, "wersja_plikow", return_value="baza1")]
        for latka in self.latki:
            latka.start()
            self.addCleanup(latka.stop)

    def wpisy(self) -> dict:
        return {w["nazwa"]: w for w in zd.odczytaj(None)["zmienne"]}

    def zmiana(self, zmienne: dict, k=None):
        return zd.zbuduj_zmiane(k, None, {"rodzaj": zd.RODZAJ, "baza": "baza1", "zmienne": zmienne})

    def test_odczyt_zasady_na_poczatku_i_wartosci_efektywne(self) -> None:
        odczyt = zd.odczytaj(None)
        self.assertEqual(odczyt["baza"], "baza1")
        self.assertEqual([w["nazwa"] for w in odczyt["zmienne"][:4]], list(zd.OPISY_ZASAD))
        self.assertTrue(all(w["plik"] == zd.PLIK_ZASAD for w in odczyt["zmienne"][:4]))
        wpisy = self.wpisy()
        self.assertEqual(wpisy[zd.ZAMROZENIE]["wartosc"], "2.1.301")
        self.assertEqual(wpisy["DANACO_CODE_CLI_ROLLBACK_POINT"]["wartosci"], ["poprzednia-produkcja", "brak"])
        self.assertEqual(wpisy["DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST"]["typ"], "przelacznik")
        self.assertEqual(wpisy["DANACO_CODE_CLI_GATEWAY_PORT"]["efektywna"], 18480)
        self.assertFalse(wpisy["DANACO_CODE_CLI_GATEWAY_PORT"]["jawna"])
        self.assertEqual(wpisy["DANACO_CODE_CLI_GATEWAY_PORT"]["restart"], "danaco-code-cli-gateway.service")
        self.assertEqual(wpisy["DANACO_CODE_CLI_GATEWAY_PORT"]["zakres"], [1024, 65535])
        self.assertIsNone(wpisy["DANACO_CODE_CLI_HISTORY_LIMIT"]["restart"])
        self.assertEqual(wpisy["DANACO_CODE_CLI_HISTORY_LIMIT"]["efektywna"], 300)
        self.assertEqual(wpisy["DANACO_CODE_CLI_AUTO_UPDATE_SCHEDULE"]["sprawdzenie"], "systemd-analyze calendar")
        # Zmienne bez zakładki (dopisane przez inne zmiany) dostają ją z nazwy i programu.
        self.assertEqual(wpisy["DANACO_CODE_CLI_SESSION_GATEWAY_CONNECT_TIMEOUT_SECONDS"]["zakladka"], "Code CLI / Limity czasu")
        self.assertEqual(wpisy["DANACO_CODE_CLI_PRODUCT_NAME"]["zakladka"], "Code CLI / Sesje")
        self.assertEqual(odczyt["zakladki"][0], "Code CLI / Wersje")

    def test_dawne_klucze_zasad_daja_wartosc_a_zapis_je_usuwa(self) -> None:
        self.pliki[zd.PLIK_ZASAD] = json.dumps({"opis": "dawne", "karencja_przedsionka_min": 5, "produkcja_po_zaliczonym_tescie": True,
                                                "punkt_przywracania": "poprzednia-produkcja", zd.ZAMROZENIE: None})
        wpisy = self.wpisy()
        self.assertEqual(wpisy["DANACO_CODE_CLI_STAGING_GRACE_MINUTES"]["wartosc"], 5)
        zm = self.zmiana({"DANACO_CODE_CLI_ROLLBACK_POINT": "brak"})
        zasady = json.loads(zm.pliki[zd.PLIK_ZASAD])
        self.assertEqual((zasady["DANACO_CODE_CLI_ROLLBACK_POINT"], zasady["DANACO_CODE_CLI_STAGING_GRACE_MINUTES"]), ("brak", 5))
        for dawny in zd.DAWNE_KLUCZE_ZASAD:
            self.assertNotIn(dawny, zasady)

    def test_kontrola_typow(self) -> None:
        s = zd.sprawdz_wartosc
        self.assertEqual(s("DANACO_CODE_CLI_X", "liczba", 10, 12.0), 12)
        self.assertEqual(s("DANACO_CODE_CLI_X", "liczba", 1.0, 0.5), 0.5)
        self.assertEqual(s("DANACO_CODE_CLI_X", "lista", [1, 2], [401]), [401])
        self.assertEqual(s("DANACO_CODE_CLI_X", "lista", ["a"], [" b "]), ["b"])
        self.assertEqual(s(zd.ZAMROZENIE, "wersja", None, " 2.1.302 "), "2.1.302")
        self.assertIs(s("DANACO_CODE_CLI_X", "przelacznik", True, False), False)
        self.assertEqual(s("DANACO_CODE_CLI_X", "liczba", 10, 30, [10, 30]), 30)
        self.assertEqual(s("DANACO_CODE_CLI_X", "tekst", "a", "brak", None, ["a", "brak"]), "brak")
        self.assertIsNone(s("DANACO_CODE_CLI_X", "liczba", 10, None))
        for typ, domyslna, wartosc in (("liczba", 10, 1.5), ("liczba", 10, -1), ("liczba", 10, True), ("liczba", 10, "5"), ("lista", [1], ["a"]),
                                       ("lista", ["a"], [""]), ("tekst", "a", ""), ("tekst", "a", "x\ny"), ("wersja", None, "najnowsza"),
                                       ("przelacznik", True, "true"), ("przelacznik", True, 1)):
            with self.subTest(typ=typ, wartosc=wartosc), self.assertRaises(BladAkcji):
                s("DANACO_CODE_CLI_X", typ, domyslna, wartosc)
        with self.assertRaises(BladAkcji):
            s("DANACO_CODE_CLI_GATEWAY_PORT", "liczba", 18480, 70000)
        with self.assertRaisesRegex(BladAkcji, "od 10 do 30"):
            s("DANACO_CODE_CLI_X", "liczba", 10, 31, [10, 30])
        with self.assertRaisesRegex(BladAkcji, "jedną z wartości"):
            s("DANACO_CODE_CLI_X", "tekst", "a", "inna", None, ["a", "brak"])

    def test_zakres_i_wartosci_z_rejestru_przy_zmianie(self) -> None:
        with self.assertRaises(BladAkcji):
            self.zmiana({"DANACO_CODE_CLI_GATEWAY_PORT": 80})
        with self.assertRaises(BladAkcji):
            self.zmiana({"DANACO_CODE_CLI_ROLLBACK_POINT": "inna"})

    def test_zmiana_dotyka_tylko_zmienionych_plikow_i_pola_wartosc(self) -> None:
        zm = self.zmiana({"DANACO_CODE_CLI_HISTORY_LIMIT": None, "DANACO_CODE_CLI_PRODUCT_NAME": "Danaco CLI"})
        self.assertEqual(list(zm.pliki), [zd.PLIK_ZMIENNYCH])
        nowe = json.loads(zm.pliki[zd.PLIK_ZMIENNYCH])
        self.assertIsNone(nowe["zmienne"]["DANACO_CODE_CLI_HISTORY_LIMIT"]["wartosc"])
        self.assertEqual(nowe["zmienne"]["DANACO_CODE_CLI_HISTORY_LIMIT"]["domyslna"], 200)
        self.assertEqual(nowe["zmienne"]["DANACO_CODE_CLI_PRODUCT_NAME"]["wartosc"], "Danaco CLI")
        self.assertEqual(len(zm.roznice), 2)
        self.assertEqual(zm.serwery, list(config_zakres.SERWERY))

    def test_przelacznik_w_rejestrze(self) -> None:
        zm = self.zmiana({"DANACO_CODE_CLI_AUTO_UPDATE_ENABLED": False})
        self.assertIs(json.loads(zm.pliki[zd.PLIK_ZMIENNYCH])["zmienne"]["DANACO_CODE_CLI_AUTO_UPDATE_ENABLED"]["wartosc"], False)
        self.assertTrue(any("apply-variables" in u for u in zm.uwagi))
        self.assertIn("apply-variables", zm.ryzyko["powod"])

    def test_zasady_wydan_jako_zmienne(self) -> None:
        zm = self.zmiana({zd.ZAMROZENIE: None, "DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST": False})
        self.assertEqual(list(zm.pliki), [zd.PLIK_ZASAD])
        zasady = json.loads(zm.pliki[zd.PLIK_ZASAD])
        self.assertIsNone(zasady[zd.ZAMROZENIE])
        self.assertIs(zasady["DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST"], False)
        self.assertEqual(zasady["opis"], "zasady")
        self.assertIn("opisy_zmiennych", zasady)
        # „Domyślna” w zasadach wydań to zapis wartości domyślnej (plik nie ma null poza zamrożeniem).
        self.pliki[zd.PLIK_ZASAD] = json.dumps({**ZASADY, "DANACO_CODE_CLI_STAGING_GRACE_MINUTES": 15})
        zm = self.zmiana({"DANACO_CODE_CLI_STAGING_GRACE_MINUTES": None})
        self.assertEqual(json.loads(zm.pliki[zd.PLIK_ZASAD])["DANACO_CODE_CLI_STAGING_GRACE_MINUTES"], 0)

    def test_harmonogram_sprawdza_systemd_analyze(self) -> None:
        k = SimpleNamespace(uruchom=mock.Mock(return_value=(1, "Failed to parse calendar specification\n")))
        with self.assertRaisesRegex(BladAkcji, "nie jest poprawnym kalendarzem"):
            self.zmiana({"DANACO_CODE_CLI_AUTO_UPDATE_SCHEDULE": "co godzinę"}, k)
        self.assertEqual(k.uruchom.call_args.args[0], ["systemd-analyze", "calendar", "co godzinę"])
        k.uruchom.return_value = (0, "Normalized form: Mon *-*-* 05:00:00 UTC\n")
        zm = self.zmiana({"DANACO_CODE_CLI_AUTO_UPDATE_SCHEDULE": "Mon *-*-* 05:00:00 UTC"}, k)
        self.assertEqual(json.loads(zm.pliki[zd.PLIK_ZMIENNYCH])["zmienne"]["DANACO_CODE_CLI_AUTO_UPDATE_SCHEDULE"]["wartosc"], "Mon *-*-* 05:00:00 UTC")

    def test_zmienna_z_ponownym_uruchomieniem_wedlug_pola_wykonanie(self) -> None:
        zm = self.zmiana({"DANACO_CODE_CLI_GATEWAY_EXCLUDING_STATUS_CODES": [401, 403]})
        self.assertTrue(any("danaco-code-cli-gateway.service" in u for u in zm.uwagi))
        self.assertIn("danaco-code-cli-gateway.service", zm.ryzyko["powod"])
        zm = self.zmiana({"DANACO_CODE_CLI_PRODUCT_NAME": "Inna"})
        self.assertFalse(any("danaco-code-cli-gateway.service" in u for u in zm.uwagi))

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
        # Drugi serwer bez połączenia panelu: odmowa z opisem (krok przekazywany przez ten serwer).
        u = SimpleNamespace(serwer="danaco-server")
        with self.assertRaisesRegex(BladAkcji, "nie ma połączenia"):
            config_akcje.wykonaj(None, u, config_akcje.ZASTOSUJ_ZMIENNE, {"serwer": "danaco-nexus"})

    def test_kroki_po_zapisie_na_obu_serwerach(self) -> None:
        u = SimpleNamespace(serwer="danaco-server", sasiad=lambda s: object())
        kroki = config_zasoby._nastepne(u, zd.RODZAJ, [], ["danaco-server", "danaco-nexus"], zd.IDENTYFIKATOR, True)
        self.assertEqual([k["serwer"] for k in kroki], ["danaco-server", "danaco-nexus"])
        self.assertTrue(all(k["akcja"] == "zastosuj-zmienne-danaco" and k["przez"] == "danaco-server" for k in kroki))
        self.assertEqual([k["serwer"] for k in config_zasoby._nastepne(u, zd.RODZAJ, [], ["danaco-server", "danaco-nexus"], zd.IDENTYFIKATOR, False)], ["danaco-server"])

    def test_po_zapisie_krok_rusza_sam_i_zostawia_ponowienie_tylko_nieudanych(self) -> None:
        wynik = {"komunikat": "Zapisano zmianę.", "szczegoly": {"opublikowano": True, "nastepne": [
            {"akcja": "zastosuj-zmienne-danaco", "serwer": "danaco-server"}, {"akcja": "zastosuj-zmienne-danaco", "serwer": "danaco-nexus"}]}}
        wyniki = [{"serwer": "danaco-server", "stan": "ok", "komunikat": "Zastosowano", "wiersze": ["danaco-server: systemctl disable --now x"]},
                  {"serwer": "danaco-nexus", "stan": "blad", "komunikat": "brak połączenia", "wiersze": []}]
        with mock.patch.object(zd, "zastosuj_na_serwerach", return_value=wyniki) as zastosuj:
            wynik = config_zasoby._po_zapisie(None, None, zd.RODZAJ, wynik)
        zastosuj.assert_called_once_with(None, None, True)
        self.assertEqual([n["serwer"] for n in wynik["szczegoly"]["nastepne"]], ["danaco-nexus"])
        self.assertIn("danaco-nexus", wynik["komunikat"])
        self.assertEqual(wynik["wiersze"][:2], ["danaco-server: zastosowano — Zastosowano", "danaco-nexus: NIE zastosowano — brak połączenia"])
        self.assertIn("danaco-server: systemctl disable --now x", wynik["wiersze"])
        inny = {"komunikat": "x", "szczegoly": {}}
        self.assertIs(config_zasoby._po_zapisie(None, None, "limits", inny), inny)


class Zastosowanie(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.katalog = Path(katalog.name)
        (self.katalog / "magazyn").mkdir()
        self.u = SimpleNamespace(serwer="danaco-server", serwer_wydaje_polecenia=True, katalog_danych_config=self.katalog / "dane",
                                 danaco_config=SimpleNamespace(program="/usr/local/sbin/danaco-code-cli", magazyn=self.katalog / "magazyn"),
                                 sasiad=lambda s: object())
        latka = mock.patch.object(zd, "blokada_zapisu")
        latka.start()
        self.addCleanup(latka.stop)

    @staticmethod
    def wyjscie(**pola) -> str:
        return json.dumps({"format": 1, "wynik": "ok", "commit": "abc123456789", "zmiany": [], "bledy": [], **pola})

    def test_zastosowanie_uruchamia_apply_variables(self) -> None:
        with mock.patch.object(zd, "uruchom_poza_sandbox", return_value=(0, self.wyjscie(zmiany=["systemctl try-restart danaco-code-cli-gateway.service"]))) as uruchom:
            wynik = zd.zastosuj(None, self.u)
        self.assertEqual(uruchom.call_args.args[1], ["/usr/local/sbin/danaco-code-cli", "--server", "danaco-server", "apply-variables", "--json"])
        self.assertIn("zmiany: 1", wynik["komunikat"])
        self.assertEqual(wynik["wiersze"], ["danaco-server: systemctl try-restart danaco-code-cli-gateway.service"])
        self.assertEqual(zd.ostatnie_zastosowanie(self.u)["panel"][0]["stan"], "ok")

    def test_blad_apply_variables_to_odmowa_i_alarm(self) -> None:
        wyjscie = "ostrzeżenie na stderr\n" + self.wyjscie(wynik="blad", bledy=["automat wersji: systemctl disable --now: odmowa"])
        with mock.patch.object(zd, "uruchom_poza_sandbox", return_value=(1, wyjscie)):
            with self.assertRaises(BladAkcji) as blad:
                zd.zastosuj(None, self.u)
        self.assertIn("odmowa", blad.exception.komunikat)
        self.assertEqual(blad.exception.dodatkowe["wiersze"], ["danaco-server: BŁĄD: automat wersji: systemctl disable --now: odmowa"])
        alarmy = zd.naruszenia(self.u)
        self.assertEqual([a["klucz"] for a in alarmy], ["zmienne:zastosowanie:danaco-server"])
        self.assertEqual(alarmy[0]["poziom"], "krytyczny")
        # Stan apply-variables w magazynie (także z jednostki po zmianie gałęzi) daje alarm sam; udane późniejsze zastosowanie go zdejmuje.
        (self.katalog / "magazyn" / zd.PLIK_STANU_CODE_CLI).write_text(json.dumps({"wynik": "blad", "zastosowano": "2099-01-01T00:00:00Z", "bledy": ["x"]}))
        self.assertEqual([a["klucz"] for a in zd.naruszenia(self.u)], ["zmienne:apply-variables"])
        (self.katalog / "magazyn" / zd.PLIK_STANU_CODE_CLI).write_text(json.dumps({"wynik": "ok", "zastosowano": "2099-01-01T00:00:00Z", "bledy": []}))
        self.assertEqual(zd.naruszenia(self.u), [])

    def test_czas_zastosowania_porownywany_po_sekundach_a_nie_tekstowo(self) -> None:
        """A05-21: `zastosowano` z apply-variables (ISO 8601 ze strefą) i `czas` wpisu panelu (UTC z `Z`) porównuje się po sekundach — tekstowo czas
        o 13:30+02:00 wyglądałby na późniejszy niż 12:00Z, choć jest wcześniejszy."""
        with mock.patch.object(zd, "uruchom_poza_sandbox", return_value=(1, self.wyjscie(wynik="blad", bledy=["odmowa"]))), self.assertRaises(BladAkcji):
            zd.zastosuj(None, self.u)
        sekundy = unix_z_iso(zd.ostatnie_zastosowanie(self.u)["panel"][0]["czas"])
        strefa = timezone(timedelta(hours=2))
        wczesniej = datetime.fromtimestamp(sekundy - 1800, tz=strefa).isoformat()
        pozniej = datetime.fromtimestamp(sekundy + 1800, tz=strefa).isoformat()
        self.assertGreater(wczesniej, zd.ostatnie_zastosowanie(self.u)["panel"][0]["czas"])  # tekstowo „późniejszy”, w sekundach wcześniejszy
        (self.katalog / "magazyn" / zd.PLIK_STANU_CODE_CLI).write_text(json.dumps({"wynik": "ok", "zastosowano": wczesniej, "bledy": []}))
        self.assertEqual([a["klucz"] for a in zd.naruszenia(self.u)], ["zmienne:zastosowanie:danaco-server"])
        (self.katalog / "magazyn" / zd.PLIK_STANU_CODE_CLI).write_text(json.dumps({"wynik": "ok", "zastosowano": pozniej, "bledy": []}))
        self.assertEqual(zd.naruszenia(self.u), [])
        self.assertEqual((zd._sekundy(None), zd._sekundy("nie czas")), (0.0, 0.0))

    def test_brak_wyniku_polecenia(self) -> None:
        with mock.patch.object(zd, "uruchom_poza_sandbox", return_value=(2, "danaco-code-cli: error: argument polecenie: invalid choice: 'apply-variables'\n")):
            with self.assertRaisesRegex(BladAkcji, "bez wyniku"):
                zd.zastosuj(None, self.u)

    def test_na_obu_serwerach_drugi_kanalem_panelu(self) -> None:
        sasiad = mock.Mock(return_value={"ok": True, "komunikat": "Zastosowano na nexus", "wiersze": ["danaco-nexus: zmiana"]})
        k = SimpleNamespace(polecenie_sasiada=sasiad)
        with mock.patch.object(zd, "uruchom_poza_sandbox", return_value=(0, self.wyjscie())):
            wyniki = zd.zastosuj_na_serwerach(k, self.u, True)
        self.assertEqual([(w["serwer"], w["stan"]) for w in wyniki], [("danaco-server", "ok"), ("danaco-nexus", "ok")])
        self.assertEqual(sasiad.call_args.args[:2], ("danaco-nexus", {"akcja": "zastosuj-zmienne-danaco", "cel": {"serwer": "danaco-nexus"}, "tryb": "wykonaj"}))
        self.assertEqual(wyniki[1]["wiersze"], ["danaco-nexus: zmiana"])
        with mock.patch.object(zd, "uruchom_poza_sandbox", return_value=(0, self.wyjscie())):
            wyniki = zd.zastosuj_na_serwerach(k, self.u, False)
        self.assertEqual(wyniki[1]["stan"], "pominiety")

    def test_brak_polaczenia_z_drugim_serwerem_to_alarm_az_do_udanego_ponowienia(self) -> None:
        k = SimpleNamespace(polecenie_sasiada=mock.Mock(side_effect=BladAkcji("serwer-niedostepny", "Serwer danaco-nexus nie odpowiedział")))
        wpis = zd.zastosuj_na_serwerze(k, self.u, "danaco-nexus")
        self.assertEqual(wpis["stan"], "blad")
        self.assertEqual([a["klucz"] for a in zd.naruszenia(self.u)], ["zmienne:zastosowanie:danaco-nexus"])
        k.polecenie_sasiada = mock.Mock(return_value={"ok": True, "komunikat": "ok"})
        with mock.patch.object(config_akcje.config_zmienne_danaco, "zastosuj_na_serwerze", wraps=zd.zastosuj_na_serwerze):
            wynik = config_akcje.wykonaj(k, self.u, config_akcje.ZASTOSUJ_ZMIENNE, {"serwer": "danaco-nexus"})
        self.assertEqual(wynik["szczegoly"], {"serwer": "danaco-nexus"})
        self.assertEqual(zd.naruszenia(self.u), [])
        # Odmowę wykonania zgłasza alarmem sam drugi serwer; tu jej nie powtarza.
        k.polecenie_sasiada = mock.Mock(return_value={"ok": False, "komunikat": "pobranie konfiguracji: rozjechane klony"})
        self.assertEqual(zd.zastosuj_na_serwerze(k, self.u, "danaco-nexus")["stan"], "blad")
        self.assertEqual(zd.naruszenia(self.u), [])


if __name__ == "__main__":
    unittest.main()
