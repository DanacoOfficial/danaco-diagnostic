"""Kontrakt tras API: rejestr tras programu (`http.rejestr_tras.TRASY`: metoda, ścieżka, wymaganie sesji, źródło strony, rodzaj i limit treści, dostęp
konta próbnego, trasy tylko dla sąsiadów) równa się zamrożonemu `kontrakt/trasy-api.json`.

Rejestr odczytuje `narzedzia/kontrakt/trasy_api.py`, a kluczowe pola porównuje też test niżej bezpośrednio z obiektami `Trasa`, więc błąd w narzędziu
nie ukryje różnicy. Nowa trasa, zmiana wymagań albo limitu wymaga zmiany pliku kontraktu w tym samym commicie (`python3 narzedzia/kontrakt/trasy_api.py --zapisz`)."""

import importlib.util
import json
import unittest
from pathlib import Path

from danaco_diagnostic.http import trasy
from danaco_diagnostic.http.rejestr_tras import trasa_dla_dowodow
from danaco_diagnostic.interfejs.aplikacja import PLIKI as PLIKI_APLIKACJI

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[3]
PLIK_NARZEDZIA = KORZEN_REPOZYTORIUM / "narzedzia" / "kontrakt" / "trasy_api.py"
PLIK_KONTRAKTU = Path(__file__).resolve().parent / "kontrakt" / "trasy-api.json"
KLUCZE = ("metoda", "sciezka", "obsluga", "sesja", "zrodlo_strony", "tresc", "maks_tresci_b", "dowody", "tylko_z_sasiada")
SESJE = {"BRAK", "WYMAGANA", "WYMAGANA_BEZ_PRZEDLUZENIA", "ZALOGOWANY_OPCJONALNIE", "ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA"}
TRESCI = {"json", "surowa", "strumien", "brak"}


def wczytaj_narzedzie():
    specyfikacja = importlib.util.spec_from_file_location("trasy_api", PLIK_NARZEDZIA)
    modul = importlib.util.module_from_spec(specyfikacja)
    specyfikacja.loader.exec_module(modul)
    return modul


class TestTrasApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.narzedzie = wczytaj_narzedzie()
        cls.kontrakt = json.loads(PLIK_KONTRAKTU.read_text(encoding="utf-8"))
        cls.z_rejestru = cls.narzedzie.trasy_z_rejestru()

    def test_kontrakt_rowna_sie_rejestrowi_tras_programu(self) -> None:
        kontrakt = {(w["metoda"], w["sciezka"]): w for w in self.kontrakt}
        z_rejestru = {(w["metoda"], w["sciezka"]): w for w in self.z_rejestru}
        self.assertEqual(sorted(z_rejestru), sorted(kontrakt), "Lista tras różni się od kontrakt/trasy-api.json.")
        for para, wpis in z_rejestru.items():
            with self.subTest(trasa=para):
                self.assertEqual(wpis, kontrakt[para])
        self.assertEqual(self.narzedzie.tekst_kontraktu(self.z_rejestru), PLIK_KONTRAKTU.read_text(encoding="utf-8"), "Plik kontraktu ma inny układ niż wynik narzędzia.")

    def test_pola_deklaracji_tras_rowne_kontraktowi_bez_posrednictwa_narzedzia(self) -> None:
        """Metoda, ścieżka, sesja, źródło strony, rodzaj i limit treści, konto próbne i trasy dla sąsiadów wprost z obiektów `Trasa`."""
        kontrakt = {(w["metoda"], w["sciezka"]): w for w in self.kontrakt}
        self.assertEqual(len(trasy.TRASY), len(kontrakt))
        for trasa in trasy.TRASY:
            with self.subTest(trasa=(trasa.metoda, trasa.sciezka)):
                wpis = kontrakt[(trasa.metoda, trasa.sciezka)]
                self.assertEqual(
                    (trasa.sesja.value, trasa.zrodlo_strony, trasa.tresc.value, trasa.maks_tresci_b, trasa.dowody, trasa.tylko_z_sasiada),
                    (wpis["sesja"], wpis["zrodlo_strony"], wpis["tresc"], wpis["maks_tresci_b"], wpis["dowody"], wpis["tylko_z_sasiada"]),
                )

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

    def test_konto_probne_zgodne_z_rejestrem(self) -> None:
        for wpis in self.kontrakt:
            with self.subTest(trasa=(wpis["metoda"], wpis["sciezka"])):
                self.assertEqual(wpis["dowody"], trasa_dla_dowodow(wpis["metoda"], wpis["sciezka"]))

    def test_trasy_bez_sesji_to_logowanie_pliki_jawne_i_linki_jednorazowe(self) -> None:
        bez_sesji = sorted(w["sciezka"] for w in self.kontrakt if w["sesja"] == "BRAK" and not w["tylko_z_sasiada"])
        oczekiwane = sorted([
            "/", "/api/zdrowie", "/api/sesja/zaloguj", "/api/sesja/klucz", "/api/sesja/kod", "/api/sesja/kod/wyslij", "/api/sesja/reset",
            "/api/sesja/reset/bilet", "/api/sesja/reset/kod", "/api/sesja/wyloguj", "/api/pliki/plik", "/api/poczta/zalacznik/plik",
            "/api/maszyny/wyniki/plik", "/edytor.js", "/edytor-licencje.txt", "/terminal.js", "/terminal-licencje.txt",
            *PLIKI_APLIKACJI,
        ])
        self.assertEqual(bez_sesji, oczekiwane)

    def test_sprawdzenie_z_wiersza_polecen_zgadza_sie_z_kontraktem(self) -> None:
        self.assertEqual(self.narzedzie.main(["--sprawdz"]), 0)


if __name__ == "__main__":
    unittest.main()
