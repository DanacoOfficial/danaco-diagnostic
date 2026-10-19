"""Etapy wersji Code CLI (`etapy_code_cli`): czyste funkcje nazw etapów, odczyt pod nową i dawną nazwą, dowiązania programów magazynu, nazwy pliku stanu
automatu i wartości pola `wersja` miejsca (jedno miejsce nazw dla rejestru, katalogu opcji i tekstów)."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from danaco_diagnostic import config_katalog, config_rejestr, etapy_code_cli as e


class NazwyEtapow(unittest.TestCase):
    def test_kanoniczny_zna_nowe_i_dawne_nazwy(self) -> None:
        self.assertEqual([e.kanoniczny(n) for n in ("staging", "przedsionek", "production", "produkcja")], [e.STAGING, e.STAGING, e.PRODUKCJA, e.PRODUKCJA])
        self.assertIsNone(e.kanoniczny("inny"))
        self.assertIsNone(e.kanoniczny(None))

    def test_odczyt_nowa_nazwa_ma_pierwszenstwo(self) -> None:
        self.assertEqual(e.odczyt({"staging": "2.1.300", "przedsionek": "2.1.299"}, e.STAGING), "2.1.300")
        self.assertEqual(e.odczyt({"przedsionek": "2.1.299"}, e.STAGING), "2.1.299")
        self.assertEqual(e.odczyt({"produkcja": "2.1.296"}, e.PRODUKCJA), "2.1.296")
        self.assertIsNone(e.odczyt({"staging": None}, e.STAGING))
        self.assertIsNone(e.odczyt(None, e.STAGING))
        self.assertIsNone(e.odczyt({"staging": "x"}, "nieznany"))

    def test_nazwy_programow_i_wzor(self) -> None:
        self.assertEqual(e.NAZWY_PROGRAMOW, ("claude-staging", "claude-przedsionek", "claude-production", "claude-produkcja"))
        self.assertTrue(e.WZOR_PROGRAMU_ETAPU.fullmatch("claude-przedsionek"))
        self.assertIsNone(e.WZOR_PROGRAMU_ETAPU.fullmatch("claude-beta"))

    def test_dowiazania_programow_tylko_istniejace(self) -> None:
        with TemporaryDirectory() as katalog:
            magazyn = Path(katalog)
            (magazyn / "bin").mkdir()
            (magazyn / "bin" / "claude-przedsionek").symlink_to("../wersje/2.1.299/claude")
            (magazyn / "bin" / "claude-produkcja").symlink_to("../wersje/2.1.296/claude")
            (magazyn / "bin" / "claude-beta").symlink_to("../wersje/2.1.300/claude")
            (magazyn / "bin" / "claude-staging").write_text("", encoding="utf-8")  # zwykły plik, nie dowiązanie
            self.assertEqual(e.dowiazania_programow(magazyn), [("claude-przedsionek", magazyn / "bin" / "claude-przedsionek"), ("claude-produkcja", magazyn / "bin" / "claude-produkcja")])
        self.assertEqual(e.dowiazania_programow(Path("/nie/ma/takiego/magazynu")), [])


class PlikStanuIPoleWersji(unittest.TestCase):
    def test_pliki_stanu_automatu_nowa_nazwa_pierwsza(self) -> None:
        self.assertEqual(e.PLIKI_STANU_AUTOMATU, ("autoupdate-state.json", "stan-automatu.json"))
        self.assertEqual(e.PLIK_STANU_AUTOMATU, "stan-automatu.json")
        self.assertIs(config_rejestr.PLIKI_STANU_AUTOMATU, e.PLIKI_STANU_AUTOMATU)

    def test_stan_automatu_czyta_oba_pliki_z_pierwszenstwem_nowego(self) -> None:
        with TemporaryDirectory() as katalog:
            magazyn = Path(katalog)
            u = SimpleNamespace(danaco_config=SimpleNamespace(magazyn=magazyn))
            self.assertIsNone(config_rejestr.stan_automatu(u))
            (magazyn / "stan-automatu.json").write_text(json.dumps({"przedsionek": "2.1.299"}), encoding="utf-8")
            self.assertEqual(config_rejestr.stan_automatu(u), {"przedsionek": "2.1.299"})
            (magazyn / "autoupdate-state.json").write_text(json.dumps({"staging": "2.1.300"}), encoding="utf-8")
            self.assertEqual(config_rejestr.stan_automatu(u), {"staging": "2.1.300"})

    def test_pole_wersja_katalogu_uzywa_wartosci_i_etykiet_etapow(self) -> None:
        self.assertEqual(e.WARTOSCI_POLA_WERSJI, ("produkcja", "przedsionek"))
        self.assertEqual(e.ETYKIETY_ETAPOW, {"przedsionek": "staging", "produkcja": "produkcja"})
        pole = next(p for p in config_katalog.SCHEMAT if p["pole"] == "wersja")
        self.assertEqual((pole["wartosci"], pole["etykiety"]), (e.WARTOSCI_POLA_WERSJI, e.ETYKIETY_ETAPOW))
        opis = next(p for p in config_katalog.opis_pol({}, Path("/nie/ma")) if p["pole"] == "wersja")
        self.assertEqual(opis["opcje"], [{"wartosc": "produkcja", "etykieta": "produkcja"}, {"wartosc": "przedsionek", "etykieta": "staging"}])


if __name__ == "__main__":
    unittest.main()
