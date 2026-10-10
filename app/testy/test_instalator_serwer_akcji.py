"""Opcja `--serwer-akcji` instalatora w trybie próbnym (`--korzen`): serwer naprawczy zadany z zewnątrz trafia tylko do nowo tworzonych ustawień."""

import json
import subprocess
import unittest
from pathlib import Path

from .podstawa import PrzypadekZKatalogiem

APLIKACJA = Path(__file__).resolve().parents[1]
KATALOG_KONFIGURACJI = APLIKACJA.parent / "diagnostic-config"


class TestOpcjiSerwerAkcjiInstalatora(PrzypadekZKatalogiem):
    def zainstaluj(self, *dodatkowe: str) -> dict:
        korzen = self.katalog / "korzen"
        wynik = subprocess.run(
            [str(APLIKACJA / "danaco-diagnostic-zainstaluj"), "--korzen", str(korzen), "--serwer", "nowy-serwer", "--wyjscie", str(korzen / "wyjscie"),
             "--wersja", "probna", *dodatkowe],
            capture_output=True, text=True, timeout=120, check=False,
        )
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)
        zywe = next(korzen.rglob("secrets/danaco-diagnostic/ustawienia.json"))
        return json.loads(zywe.read_text(encoding="utf-8"))

    def test_nowy_serwer_dostaje_serwer_naprawczy_wskazany_przez_wolajacego(self) -> None:
        self.assertEqual(self.zainstaluj("--serwer-akcji", "danaco-lex")["serwer_akcji"], "danaco-lex")

    def test_istniejace_ustawienia_zachowuja_swojego_serwera_naprawczego(self) -> None:
        self.zainstaluj("--serwer-akcji", "danaco-lex")
        self.assertEqual(self.zainstaluj("--serwer-akcji", "danaco-web")["serwer_akcji"], "danaco-lex")

    def test_bez_wskazania_obowiazuje_wartosc_z_pliku_startowego(self) -> None:
        wartosc_startowa = json.loads((KATALOG_KONFIGURACJI / "ustawienia-nowy-serwer.json").read_text(encoding="utf-8"))["serwer_akcji"]
        self.assertEqual(self.zainstaluj()["serwer_akcji"], wartosc_startowa)

    def test_niepoprawna_nazwa_serwera_naprawczego_jest_odrzucona(self) -> None:
        wynik = subprocess.run(
            [str(APLIKACJA / "danaco-diagnostic-zainstaluj"), "--korzen", str(self.katalog / "korzen"), "--serwer-akcji", "Zly Serwer"],
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertNotEqual(wynik.returncode, 0)
        self.assertIn("Niepoprawna nazwa serwera naprawczego", wynik.stderr)


if __name__ == "__main__":
    unittest.main()
