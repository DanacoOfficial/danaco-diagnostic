"""Dane próbne widoków Danaco Config i repozytorium konfiguracji: zamiana zmiennych wartości na stałe (skróty rewizji, czasy zatwierdzeń, ścieżki katalogu testu)
oraz kształt odpowiedzi liczonych prawdziwym kodem zaplecza."""

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from . import dane_config as d

TERAZ = datetime(2026, 10, 8, 10, 0, 0, tzinfo=timezone.utc).timestamp()
SKROT_A = "a" * 39 + "1"
SKROT_B = "b" * 39 + "2"


class TestNormalizacji(unittest.TestCase):
    def test_skroty_rewizji_i_ich_prefiksy_zamieniane_spojnie(self) -> None:
        dane = {"wpisy": [{"rewizja": SKROT_A, "commit": SKROT_A[:7], "temat": f"Cofnięcie rewizji {SKROT_A[:8]}: x"}, {"rewizja": SKROT_B, "commit": SKROT_B[:7]}]}
        wynik = d.normalizuj(json.loads(json.dumps(dane)), TERAZ, [])
        pierwszy, drugi = wynik["wpisy"]
        self.assertNotEqual(pierwszy["rewizja"], SKROT_A)
        self.assertEqual(pierwszy["commit"], pierwszy["rewizja"][:7])
        self.assertTrue(pierwszy["temat"].startswith(f"Cofnięcie rewizji {pierwszy['rewizja'][:8]}"))
        self.assertEqual(drugi["commit"], drugi["rewizja"][:7])
        self.assertNotEqual(pierwszy["rewizja"], drugi["rewizja"])

    def test_wynik_nie_zalezy_od_skrotow_wejsciowych(self) -> None:
        a = d.normalizuj({"r": [{"rewizja": SKROT_A, "czas": "2026-10-10T22:15:27Z"}]}, TERAZ, [])
        b = d.normalizuj({"r": [{"rewizja": "c" * 39 + "3", "czas": "2026-10-11T01:00:00Z"}]}, TERAZ, [])
        self.assertEqual(a, b)

    def test_czas_zatwierdzenia_z_numeru_rewizji_a_inne_czasy_bez_zmian(self) -> None:
        dane = {"historia": [{"rewizja": SKROT_A, "czas": "2026-10-10T22:15:27Z"}, {"rewizja": SKROT_B, "czas": "2026-10-10T23:00:00Z"}], "automat": {"czas": "2026-10-08T09:00:00Z"}}
        wynik = d.normalizuj(dane, TERAZ, [])
        self.assertEqual([w["czas"] for w in wynik["historia"]], ["2026-10-08T05:00:00Z", "2026-10-08T00:00:00Z"])
        self.assertEqual(wynik["automat"]["czas"], "2026-10-08T09:00:00Z")

    def test_sciezki_katalogu_testu_identyfikatory_i_sumy(self) -> None:
        dane = {"sciezka": "/tmp/xyz/danaco-config/a", "propozycja": "0123456789abcdef0123456789abcdef", "suma": "f" * 64, "wersja": "1790000000123-5-6-7"}
        wynik = d.normalizuj(dane, TERAZ, ["/tmp/xyz"])
        self.assertEqual(wynik["sciezka"], "/srv/proba/danaco-config/a")
        self.assertNotEqual(wynik["propozycja"], dane["propozycja"])
        self.assertEqual(len(wynik["propozycja"]), 32)
        self.assertEqual(len(wynik["suma"]), 64)
        self.assertEqual(wynik["wersja"], "1760000000000-1-1-1")

    def test_znaczniki_wersji_plikow_zamieniane_stale_w_kolejnosci_wystapien(self) -> None:
        a = d.normalizuj({"baza": "0123456789abcdef01234567", "inne": {"baza": "fedcba9876543210fedcba98"}, "ponownie": "0123456789abcdef01234567"}, TERAZ, [])
        b = d.normalizuj({"baza": "aaaaaaaaaaaaaaaaaaaaaaaa", "inne": {"baza": "bbbbbbbbbbbbbbbbbbbbbbbb"}, "ponownie": "aaaaaaaaaaaaaaaaaaaaaaaa"}, TERAZ, [])
        self.assertEqual(a, b)
        self.assertEqual(a["baza"], a["ponownie"])
        self.assertNotEqual(a["baza"], a["inne"]["baza"])
        self.assertEqual(len(a["baza"]), 24)

    def test_wiersze_index_latek_gita_zamieniane_stale_a_pusty_plik_zostaje(self) -> None:
        latka = "diff --git a/x b/x\nnew file mode 100644\nindex 0000000..abc1234\n--- /dev/null\n+++ b/x\n@@ -0,0 +1 @@\n+a\n"
        zmiana = "diff --git a/y b/y\nindex abc1234..def5678 100644\n--- a/y\n+++ b/y\n"
        a = d.normalizuj({"latki": [latka, zmiana]}, TERAZ, [])
        b = d.normalizuj({"latki": [latka.replace("abc1234", "1a2b3c4"), zmiana.replace("abc1234", "1a2b3c4").replace("def5678", "5e6f7a8")]}, TERAZ, [])
        self.assertEqual(a, b)
        self.assertIn("index 0000000..1000000\n", a["latki"][0])
        self.assertIn("index 1000000..1000001 100644", a["latki"][1])

    def test_krotki_skrot_w_tekscie_zamieniany_tylko_w_znanych_kontekstach(self) -> None:
        wynik = d.normalizuj({"komunikat": "Zapisano (zatwierdzenie dea8e49) i złożono", "slowo": "facade effaced 1234567"}, TERAZ, [])
        self.assertNotIn("dea8e49", wynik["komunikat"])
        self.assertEqual(wynik["slowo"], "facade effaced 1234567")

    def test_czasy_trwania_narzedzi_ujednolicone_ale_limity_calkowite_zostaja(self) -> None:
        wynik = d.normalizuj({"wdrozenie": {"czas_s": 0.27}, "limity": {"czas_s": 900}}, TERAZ, [])
        self.assertEqual(wynik["wdrozenie"]["czas_s"], 0.1)
        self.assertEqual(wynik["limity"]["czas_s"], 900)


class TestDanychKonfiguracji(unittest.TestCase):
    def test_odpowiedzi_repozytorium_maja_komplet_przypadkow_zapisu(self) -> None:
        dane = d.dane_konfiguracji(None, TERAZ)
        self.assertEqual(dane["stan"]["galaz"], "main")
        self.assertEqual(dane["stan"]["liczba_zmian"], 3)
        self.assertEqual({k: dane["zapisy"][k].get("status", "blad") for k in dane["zapisy"]}, {
            "zapisano": "zapisano", "wymaga_potwierdzenia": "wymaga-potwierdzenia", "zapisano_po_potwierdzeniu": "zapisano", "testy_nieudane": "testy-nieudane",
            "walidacja_nieudana": "blad", "cofnieto": "cofnieto",
        })
        self.assertEqual(dane["zapisy"]["walidacja_nieudana"]["blad"]["status"], 422)
        self.assertTrue(dane["pliki_tresc"][dane["stale"]["dokumentacja"]]["robocza"]["niezatwierdzony"])
        self.assertIn("danaco-server-config/rules/zwykly.conf", dane["pliki"]["pliki"])
        self.assertTrue(all(w["rewizja"].isalnum() and len(w["rewizja"]) == 40 for w in dane["historie"][""]["wpisy"]))
        self.assertIn(f"{dane['stale']['ustawienia']}|HEAD|robocza|3", dane["roznice"])
        self.assertIn("/srv/proba/", dane["stan"]["korzen"])

    def test_dwa_zbudowania_daja_te_same_dane(self) -> None:
        self.assertEqual(json.dumps(d.dane_konfiguracji(None, TERAZ), sort_keys=True), json.dumps(d.dane_konfiguracji(None, TERAZ), sort_keys=True))


class TestDanychZasobow(unittest.TestCase):
    """A09-12: odczyty edytorów zasobów (instrukcje, narzędzia Danaco, polityka, podagenci, zmienne, szablony, publikacja, historia, hooki) liczone prawdziwym kodem
    zaplecza trafiają do `danaco-config.json` pod kluczem `zasoby`, skąd bierze je serwer próbny API przeglądarkowych scenariuszy."""

    @classmethod
    def setUpClass(cls) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a").mkdir()
            cls.dane = d.dane_danaco_config(Path(tmp) / "a", TERAZ)

    def test_komplet_odczytow_zasobow_i_podglad_zmiany(self) -> None:
        zasoby = self.dane["zasoby"]
        self.assertEqual(sorted(zasoby), sorted(["stale", "instrukcja", "bloki", "blok", "mcp", "programy", "polityka-serwera", "podagenci", "zmienne-danaco", "szablony",
                                                "publikacja", "historia-zasobow", "zmiana-zasobu", "hooki", "hooki-zainstalowane", "podglad-zasobu"]))
        miejsce = zasoby["stale"]["miejsce"]
        self.assertEqual(zasoby["instrukcja"][miejsce]["bloki"][0]["sciezka"], "danaco-system-prompt-config/common/zasady-wspolne.md")
        self.assertEqual(zasoby["mcp"][miejsce]["mcp"], ["mcp__danaco-lex__szukaj"])
        self.assertEqual([x["nazwa"] for x in zasoby["programy"]["dziedziny"]], ["diagnostyka", "kod"])
        self.assertEqual(sorted(zasoby["polityka-serwera"]), ["danaco-nexus", "danaco-server"])
        self.assertEqual(zasoby["szablony"]["szablony"][0]["nazwa"], "asystent-aplikacji")
        self.assertIn("zasady-wspolne.md", zasoby["blok"])

    def test_historia_zasobow_ma_zmiane_podagentow_z_roznicami_a_podglad_dotyczy_biezacej_bazy(self) -> None:
        zasoby = self.dane["zasoby"]
        zmiana = zasoby["historia-zasobow"]["zmiany"][0]
        self.assertEqual((zmiana["zakres"], zmiana["autor"], zmiana["z_panelu"]), ("podagenci/agenci", "wlasciciel", True))
        self.assertTrue(len(zmiana["pelny"]) == 40 and zmiana["pelny"] in zasoby["zmiana-zasobu"])
        self.assertIn("diff --git", zasoby["zmiana-zasobu"][zmiana["pelny"]]["roznice"])
        podglad = zasoby["podglad-zasobu"][0]
        self.assertEqual(podglad["zadanie"]["baza"], zasoby["podagenci"]["baza"])
        self.assertEqual(podglad["odpowiedz"]["rodzaj"], "podagenci")

    def test_dwa_zbudowania_daja_te_same_zasoby(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "b").mkdir()
            drugie = d.dane_danaco_config(Path(tmp) / "b", TERAZ)
        self.assertEqual(json.dumps(self.dane["zasoby"], sort_keys=True), json.dumps(drugie["zasoby"], sort_keys=True))


if __name__ == "__main__":
    unittest.main()
