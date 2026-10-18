"""Kontrakt tras API: tablica `Obsluga._trasy()` z `serwer.py` (metoda, ścieżka, wymaganie sesji, źródło strony, limit treści, dostęp konta
próbnego, trasy tylko dla sąsiadów) równa się zamrożonemu `kontrakt/trasy-api.json`.

Tablicę odczytuje ekstraktor `narzedzia/kontrakt/trasy_api.py` (analiza AST, bez importu programu). Nowa trasa, zmiana wymagań albo limitu wymaga
zmiany pliku kontraktu w tym samym commicie. W fali 2 (W11) test przełącza się na `http.rejestr_tras.TRASY`."""

import importlib.util
import json
import unittest
from pathlib import Path

from danaco_diagnostic import serwer

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[3]
PLIK_EKSTRAKTORA = KORZEN_REPOZYTORIUM / "narzedzia" / "kontrakt" / "trasy_api.py"
PLIK_KONTRAKTU = Path(__file__).resolve().parent / "kontrakt" / "trasy-api.json"
KLUCZE = ("metoda", "sciezka", "obsluga", "sesja", "zrodlo_strony", "tresc", "maks_tresci_b", "dowody", "tylko_z_sasiada")
SESJE = {"BRAK", "WYMAGANA", "WYMAGANA_BEZ_PRZEDLUZENIA", "ZALOGOWANY_OPCJONALNIE", "ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA"}
TRESCI = {"json", "surowa", "strumien", "brak"}


def wczytaj_ekstraktor():
    specyfikacja = importlib.util.spec_from_file_location("trasy_api", PLIK_EKSTRAKTORA)
    modul = importlib.util.module_from_spec(specyfikacja)
    specyfikacja.loader.exec_module(modul)
    return modul


class TestTrasApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.ekstraktor = wczytaj_ekstraktor()
        cls.kontrakt = json.loads(PLIK_KONTRAKTU.read_text(encoding="utf-8"))
        cls.z_kodu = cls.ekstraktor.wyodrebnij_trasy(Path(serwer.__file__))

    def test_kontrakt_rowna_sie_tablicy_tras_programu(self) -> None:
        kontrakt = {(w["metoda"], w["sciezka"]): w for w in self.kontrakt}
        z_kodu = {(w["metoda"], w["sciezka"]): w for w in self.z_kodu}
        self.assertEqual(sorted(z_kodu), sorted(kontrakt), "Lista tras różni się od kontrakt/trasy-api.json.")
        for para, wpis in z_kodu.items():
            with self.subTest(trasa=para):
                self.assertEqual(wpis, kontrakt[para])
        self.assertEqual(self.ekstraktor.tekst_kontraktu(self.z_kodu), PLIK_KONTRAKTU.read_text(encoding="utf-8"), "Plik kontraktu ma inny układ niż wynik ekstraktora.")

    def test_wpisy_maja_znane_klucze_i_wartosci(self) -> None:
        for wpis in self.kontrakt:
            with self.subTest(trasa=(wpis["metoda"], wpis["sciezka"])):
                self.assertEqual(tuple(wpis), KLUCZE)
                self.assertIn(wpis["metoda"], ("GET", "POST"))
                self.assertTrue(wpis["sciezka"].startswith("/"))
                self.assertIn(wpis["sesja"], SESJE)
                self.assertIn(wpis["tresc"], TRESCI)
                self.assertIsInstance(wpis["zrodlo_strony"], bool)
                self.assertIsInstance(wpis["dowody"], bool)
                self.assertIsInstance(wpis["tylko_z_sasiada"], bool)
                if wpis["tresc"] in ("json", "surowa"):
                    self.assertIsInstance(wpis["maks_tresci_b"], int)
                else:
                    self.assertIsNone(wpis["maks_tresci_b"])

    def test_trasy_sa_posortowane_i_bez_powtorzen(self) -> None:
        pary = [(w["sciezka"], w["metoda"]) for w in self.kontrakt]
        self.assertEqual(pary, sorted(set(pary)))

    def test_kazda_trasa_post_ze_strony_sprawdza_zrodlo_albo_jest_dla_sasiadow(self) -> None:
        """Żądania POST ze strony przechodzą kontrolę nagłówka Origin; wyjątkiem są polecenia sąsiadów (podpis HMAC) i trasy Danaco Too,
        które chroni wymagana sesja (nagłówek Authorization, którego obca strona nie ustawi)."""
        bez_zrodla = sorted(w["sciezka"] for w in self.kontrakt if w["metoda"] == "POST" and not w["zrodlo_strony"] and not w["tylko_z_sasiada"])
        self.assertEqual(bez_zrodla, ["/api/danaco-too/akcja", "/api/danaco-too/rozmowa"])
        for wpis in self.kontrakt:
            if wpis["sciezka"] in bez_zrodla:
                self.assertEqual(wpis["sesja"], "WYMAGANA", wpis["sciezka"])

    def test_konto_probne_zgodne_z_programem(self) -> None:
        for wpis in self.kontrakt:
            with self.subTest(trasa=(wpis["metoda"], wpis["sciezka"])):
                self.assertEqual(wpis["dowody"], serwer.trasa_dla_dowodow(wpis["metoda"], wpis["sciezka"]))

    def test_trasy_bez_sesji_to_logowanie_pliki_jawne_i_linki_jednorazowe(self) -> None:
        bez_sesji = sorted(w["sciezka"] for w in self.kontrakt if w["sesja"] == "BRAK" and not w["tylko_z_sasiada"])
        oczekiwane = sorted([
            "/", "/api/zdrowie", "/api/sesja/zaloguj", "/api/sesja/klucz", "/api/sesja/kod", "/api/sesja/kod/wyslij", "/api/sesja/reset",
            "/api/sesja/reset/bilet", "/api/sesja/reset/kod", "/api/sesja/wyloguj", "/api/pliki/plik", "/api/poczta/zalacznik/plik",
            "/api/maszyny/wyniki/plik", "/edytor.js", "/edytor-licencje.txt", "/terminal.js", "/terminal-licencje.txt",
            *serwer.PLIKI_APLIKACJI,
        ])
        self.assertEqual(bez_sesji, oczekiwane)

    def test_sprawdzenie_z_wiersza_polecen_zgadza_sie_z_kontraktem(self) -> None:
        self.assertEqual(self.ekstraktor.main(["--sprawdz"]), 0)


if __name__ == "__main__":
    unittest.main()
