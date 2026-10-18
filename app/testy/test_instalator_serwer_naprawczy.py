"""Opcja `--serwer-akcji` instalatora w trybie próbnym (`--korzen`): serwer naprawczy (w ustawieniach `serwer_akcji`) zadany z zewnątrz
trafia tylko do nowo tworzonych ustawień; pola nowej wersji w sekcji asystenta trafiają do istniejących ustawień. Instalator kopiuje
program `rsync`, bez niego testy są pominięte."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from .podstawa import PrzypadekZKatalogiem
from .test_instalator_uklad import BRAK_RSYNC, szkielet_serwera

APLIKACJA = Path(__file__).resolve().parents[1]
KATALOG_KONFIGURACJI = APLIKACJA.parent / "diagnostic-config"


@unittest.skipUnless(shutil.which("rsync"), BRAK_RSYNC)
class TestOpcjiSerwerAkcjiInstalatora(PrzypadekZKatalogiem):
    def zainstaluj(self, *dodatkowe: str, serwer: str = "nowy-serwer") -> dict:
        korzen = self.katalog / "korzen"
        szkielet_serwera(korzen)
        wynik = subprocess.run(
            [str(APLIKACJA / "danaco-diagnostic-zainstaluj"), "--korzen", str(korzen), "--serwer", serwer, "--wyjscie", str(korzen / "wyjscie"),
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

    def test_nowe_pola_sekcji_asystenta_trafiaja_do_istniejacych_ustawien(self) -> None:
        """Żywe ustawienia sprzed wydania mają sekcję `asystent.mowa` bez `mowa_serwer`; samo uzupełnienie najwyższego poziomu go nie dodawało."""
        self.zainstaluj(serwer="danaco-server")
        zywe = next((self.katalog / "korzen").rglob("secrets/danaco-diagnostic/ustawienia.json"))
        dane = json.loads(zywe.read_text(encoding="utf-8"))
        wartosc_startowa = json.loads((KATALOG_KONFIGURACJI / "ustawienia-danaco-server.json").read_text(encoding="utf-8"))["asystent"]["mowa"]["mowa_serwer"]
        self.assertEqual(dane["asystent"]["mowa"]["mowa_serwer"], wartosc_startowa)
        del dane["asystent"]["mowa"]["mowa_serwer"]
        dane["asystent"]["mowa"]["ffmpeg_serwer"] = "inny-serwer"
        zywe.write_text(json.dumps(dane), encoding="utf-8")
        po_wydaniu = self.zainstaluj(serwer="danaco-server")["asystent"]["mowa"]
        self.assertEqual((po_wydaniu["mowa_serwer"], po_wydaniu["ffmpeg_serwer"]), (wartosc_startowa, "inny-serwer"))

    def test_niepoprawna_nazwa_serwera_naprawczego_jest_odrzucona(self) -> None:
        wynik = subprocess.run(
            [str(APLIKACJA / "danaco-diagnostic-zainstaluj"), "--korzen", str(self.katalog / "korzen"), "--serwer-akcji", "Zly Serwer"],
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertNotEqual(wynik.returncode, 0)
        self.assertIn("Niepoprawna nazwa serwera naprawczego", wynik.stderr)


if __name__ == "__main__":
    unittest.main()
