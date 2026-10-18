"""Przycinanie żywych ustawień przed cofnięciem wydania: pola nieznane starszej wersji znikają także z obiektów zagnieżdżonych."""

import json
import subprocess
import sys
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from tempfile import TemporaryDirectory

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]


def _wydanie():
    loader = SourceFileLoader("danaco_diagnostic_wydanie", str(KATALOG_APLIKACJI / "danaco-diagnostic-wydanie"))
    modul = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(modul)
    return modul


class TestWyboruPlikuUstawien(unittest.TestCase):
    def test_powloka_narzedzia_wydan_zna_obie_nazwy_pliku_w_obu_katalogach_sekretow(self) -> None:
        """Ta sama reguła co `ustawienia.sciezka_ustawien()` i `plik_ustawien` instalatora (A10-01, D-11): najpierw `ustawienia.json`."""
        wybor = _wydanie().WYBOR_USTAWIEN
        for fragment in ("/etc/danaco/secrets/danaco-diagnostic", "/etc/danaco/danaco-diagnostic", "ustawienia.json settings.json"):
            self.assertIn(fragment, wybor)
        with TemporaryDirectory() as katalog:
            sekrety = Path(katalog) / "etc" / "danaco" / "secrets" / "danaco-diagnostic"
            sekrety.mkdir(parents=True)
            (sekrety / "settings.json").write_text("{}", encoding="utf-8")
            # Powłoka z katalogami sekretów przepiętymi pod katalog tymczasowy; kod Pythona wypisuje wybraną ścieżkę.
            skrypt = wybor.replace("/etc/danaco", f"{katalog}/etc/danaco")
            wynik = subprocess.run(["sh", "-c", skrypt, "import sys; print(sys.argv[1])"], check=True, capture_output=True, text=True)
            self.assertEqual(wynik.stdout.strip(), str(sekrety / "settings.json"))
            (sekrety / "ustawienia.json").write_text("{}", encoding="utf-8")
            wynik = subprocess.run(["sh", "-c", skrypt, "import sys; print(sys.argv[1])"], check=True, capture_output=True, text=True)
            self.assertEqual(wynik.stdout.strip(), str(sekrety / "ustawienia.json"))


class TestPrzycinaniaUstawien(unittest.TestCase):
    def przytnij(self, ustawienia: dict, znane: dict) -> tuple[dict, str]:
        with TemporaryDirectory() as katalog:
            plik = Path(katalog) / "ustawienia.json"
            plik.write_text(json.dumps(ustawienia), encoding="utf-8")
            wynik = subprocess.run([sys.executable, "-I", "-c", _wydanie().PRZYCINANIE, str(plik), json.dumps(znane)], check=True, capture_output=True, text=True)
            return json.loads(plik.read_text(encoding="utf-8")), wynik.stdout.strip()

    def test_usuwa_nieznane_pola_z_najwyzszego_poziomu_i_zagniezdzonych_obiektow(self) -> None:
        znane = {"": ["serwer", "odwiedziny", "asystent"], "odwiedziny": ["wlaczone", "search_console"], "search_console": ["klucz"], "asystent": ["wlaczony", "mowa"], "mowa": ["glos"]}
        zywe = {
            "serwer": "a", "nowe": 1,
            "odwiedziny": {"wlaczone": True, "aliasy": {"x": "y"}, "search_console": {"klucz": "k", "inne": 2}},
            "asystent": {"wlaczony": True, "mowa": {"glos": "g", "nowy": 1}, "zupelnie": 3},
        }
        wynik, usuniete = self.przytnij(zywe, znane)
        self.assertEqual(wynik, {"serwer": "a", "odwiedziny": {"wlaczone": True, "search_console": {"klucz": "k"}}, "asystent": {"wlaczony": True, "mowa": {"glos": "g"}}})
        self.assertEqual(usuniete, "asystent.mowa.nowy,asystent.zupelnie,nowe,odwiedziny.aliasy,odwiedziny.search_console.inne")

    def test_obiekty_bez_listy_znanych_pol_zostaja_a_plik_bez_obcych_pol_nie_jest_zapisywany(self) -> None:
        zywe = {"serwer": "a", "progi": {"cpu": [1, 2], "cokolwiek": 3}}
        wynik, usuniete = self.przytnij(zywe, {"": ["serwer", "progi"]})
        self.assertEqual((wynik, usuniete), (zywe, ""))

    def test_znane_pola_z_kodu_obejmuja_zagniezdzone_obiekty_tej_wersji(self) -> None:
        wynik = subprocess.run([sys.executable, "-I", "-c", _wydanie().ZNANE_POLA, str(KATALOG_APLIKACJI)], check=True, capture_output=True, text=True)
        znane = json.loads(wynik.stdout)
        self.assertIn("aliasy", znane["odwiedziny"])
        self.assertIn("search_console", znane["odwiedziny"])
        self.assertIn("klucz", znane["search_console"])
        self.assertIn("grupy", znane["strony"])
        self.assertIn("mowa", znane["asystent"])
        self.assertIn("odwiedziny", znane[""])
        self.assertIn("katalog_logow", znane[""])
        self.assertIn("mowa_serwer", znane["mowa"])

    def test_cofniecie_do_wersji_sprzed_ukladu_danaco_services_usuwa_dziennik_akcji_i_serwer_mowy(self) -> None:
        """Poprzednia wersja nie zna `katalog_logow` ani `asystent.mowa.mowa_serwer` i odrzuciłaby takie ustawienia przy starcie usługi."""
        znane_dawne = {"": ["serwer", "wyjscie", "asystent"], "asystent": ["wlaczony", "mowa"], "mowa": ["glos", "ffmpeg_serwer"]}
        zywe = {"serwer": "danaco-server", "wyjscie": "/danaco-server/danaco-services/danaco-diagnostic",
                "katalog_logow": "/danaco-server/danaco-services/logs/danaco-diagnostic/production",
                "asystent": {"wlaczony": True, "mowa": {"glos": "g", "ffmpeg_serwer": "danaco-nexus", "mowa_serwer": "danaco-nexus"}}}
        wynik, usuniete = self.przytnij(zywe, znane_dawne)
        self.assertEqual(usuniete, "asystent.mowa.mowa_serwer,katalog_logow")
        self.assertNotIn("katalog_logow", wynik)
        self.assertEqual(wynik["asystent"]["mowa"], {"glos": "g", "ffmpeg_serwer": "danaco-nexus"})
        self.assertEqual(wynik["wyjscie"], "/danaco-server/danaco-services/danaco-diagnostic")


if __name__ == "__main__":
    unittest.main()
