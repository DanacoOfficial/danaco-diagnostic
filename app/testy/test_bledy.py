"""Hierarchia wyjątków programu (`rdzen/bledy.py`): `BladAkcji` zdefiniowany raz, wyjątki domen i `BladPliku` jako jego podklasy z tym samym
`kodem` i `komunikatem`, dawne miejsca importu wskazujące tę samą klasę.

Podstawy hierarchii (`BladProgramu`, `BladZrodla`, `BladPolecenia`, `BladLimituCzasu`, `BladUstawien`) sprawdza `jednostkowe/rdzen/test_kontekst.py`."""

import ast
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import costs, eksplorator, orders, releases, uwierzytelnianie
from danaco_diagnostic.domeny.asystent import miejsce, usluga
from danaco_diagnostic.domeny.wlasciciel import uwierzytelnianie as uwierzytelnianie_domeny
from danaco_diagnostic.rdzen import bledy
from danaco_diagnostic.rdzen.bledy import BladAkcji, BladPliku, BladProgramu
from danaco_diagnostic.wspolne import sciezki

KORZEN_PAKIETU = Path(__file__).resolve().parents[1] / "danaco_diagnostic"
# Druga, niezwiązana klasa o tej samej nazwie: błąd treści pliku kontrolowanego zewnętrznie (`ValueError`), nie odmowa akcji.
INNY_BLAD_PLIKU = "zbieracze/kontrole_zewnetrzne.py"


def definicje_klasy(nazwa: str) -> list[str]:
    """Ścieżki plików pakietu (względem `danaco_diagnostic`), w których jest definicja `class <nazwa>`."""
    wynik = []
    for plik in sorted(KORZEN_PAKIETU.rglob("*.py")):
        if "__pycache__" in plik.parts:
            continue
        drzewo = ast.parse(plik.read_text(encoding="utf-8"))
        if any(isinstance(w, ast.ClassDef) and w.name == nazwa for w in ast.walk(drzewo)):
            wynik.append(plik.relative_to(KORZEN_PAKIETU).as_posix())
    return wynik


class TestBleduAkcji(unittest.TestCase):
    def test_kod_komunikat_i_dodatkowe_w_dotychczasowej_kolejnosci_argumentow(self) -> None:
        blad = BladAkcji("zle-zadanie", "Czas wyciszenia jest niepoprawny.", pole="na", ile=3)
        self.assertEqual((blad.kod, blad.komunikat, blad.dodatkowe), ("zle-zadanie", "Czas wyciszenia jest niepoprawny.", {"pole": "na", "ile": 3}))
        self.assertEqual(str(blad), "Czas wyciszenia jest niepoprawny.")
        self.assertEqual(blad.args, ("Czas wyciszenia jest niepoprawny.",))
        self.assertEqual(BladAkcji("blad-wykonania", "x").dodatkowe, {})

    def test_jest_podklasa_bledu_programu_i_nie_bledu_zrodla(self) -> None:
        self.assertTrue(issubclass(BladAkcji, BladProgramu))
        self.assertFalse(issubclass(BladAkcji, bledy.BladZrodla))
        self.assertFalse(issubclass(bledy.BladZrodla, BladAkcji))

    def test_definicja_jest_jedna_a_stare_miejsca_wskazuja_te_sama_klase(self) -> None:
        self.assertEqual(definicje_klasy("BladAkcji"), ["rdzen/bledy.py"])
        self.assertIs(uwierzytelnianie.BladAkcji, BladAkcji)
        self.assertIs(uwierzytelnianie_domeny.BladAkcji, BladAkcji)


class TestBleduPliku(unittest.TestCase):
    def test_blad_pliku_to_odmowa_akcji_z_kodem_i_komunikatem(self) -> None:
        self.assertTrue(issubclass(BladPliku, BladAkcji))
        blad = BladPliku("dowiazanie", "To dowiązanie symboliczne.")
        self.assertEqual((blad.kod, blad.komunikat, str(blad), blad.dodatkowe), ("dowiazanie", "To dowiązanie symboliczne.", "To dowiązanie symboliczne.", {}))
        try:
            raise blad
        except BladAkcji as zlapany:
            self.assertIs(zlapany, blad)

    def test_prawdziwa_odmowa_modulu_sciezek_ma_kod_odpowiedzi_api(self) -> None:
        with self.assertRaises(BladPliku) as plik:
            sciezki.sciezka("wzgledna/sciezka")
        self.assertEqual((plik.exception.kod, plik.exception.komunikat), ("sciezka-niepoprawna", "Niepoprawna ścieżka."))

    def test_blad_pliku_ma_jedna_definicje_w_rdzeniu_a_stare_miejsca_wskazuja_te_sama_klase(self) -> None:
        self.assertIs(sciezki.BladPliku, BladPliku)
        self.assertIs(eksplorator.BladPliku, BladPliku)
        self.assertEqual([sciezka for sciezka in definicje_klasy("BladPliku") if sciezka != INNY_BLAD_PLIKU], ["rdzen/bledy.py"])


class TestWyjatkowDomen(unittest.TestCase):
    def test_wyjatki_domen_i_pliku_sa_odmowami_akcji_z_kodem_i_komunikatem(self) -> None:
        for klasa in (costs.BladKosztow, orders.BladZlecen, releases.BladWydania, sciezki.BladPliku):
            with self.subTest(klasa=klasa.__name__):
                self.assertTrue(issubclass(klasa, BladAkcji))
                blad = klasa("nie-znaleziono", "Nie ma takiego wpisu.")
                self.assertEqual((blad.kod, blad.komunikat, str(blad), blad.dodatkowe), ("nie-znaleziono", "Nie ma takiego wpisu.", "Nie ma takiego wpisu.", {}))

    def test_jeden_except_bladu_akcji_lapie_wszystkie_wyjatki_domen(self) -> None:
        for blad in (costs.BladKosztow("zle-zadanie", "a"), orders.BladZlecen("nie-znaleziono", "b"), releases.BladWydania("cel-niedozwolony", "c"),
                     sciezki.BladPliku("dowiazanie", "d"), miejsce.BladMiejsca("e", "f")):
            with self.subTest(blad=type(blad).__name__):
                try:
                    raise blad
                except BladAkcji as zlapany:
                    self.assertIs(zlapany, blad)

    def test_prawdziwe_odmowy_modulow_maja_kody_odpowiedzi_api(self) -> None:
        with tempfile.TemporaryDirectory() as katalog, self.assertRaises(costs.BladKosztow) as koszty:
            costs.zuzycie(Path(katalog), "zla-grupa", None, None, 0.0)
        self.assertEqual(koszty.exception.kod, "zle-zadanie")
        with self.assertRaises(orders.BladZlecen) as zlecenia:
            orders.rozbierz_id_agenta("bez-sesji")
        self.assertEqual(zlecenia.exception.kod, "zle-zadanie")
        with self.assertRaises(releases.BladWydania) as wydania:
            releases.podglad(Path("/nie-ma-takiego-projektu"), "../x")
        self.assertIn(wydania.exception.kod, {"zle-zadanie", "cel-niedozwolony"})


class TestBleduMiejsca(unittest.TestCase):
    def test_komunikat_dla_uzytkownika_szczegol_dla_dziennika_i_kod_zdarzenia_asystenta(self) -> None:
        blad = miejsce.BladMiejsca("Konfiguracja Code CLI asystenta jest niepoprawna.", "polecenie miejsca x: brak programu")
        self.assertIsInstance(blad, BladAkcji)
        self.assertEqual((blad.komunikat, blad.szczegol, blad.kod), ("Konfiguracja Code CLI asystenta jest niepoprawna.", "polecenie miejsca x: brak programu",
                                                                       miejsce.KOD_BLEDU_MIEJSCA))
        self.assertEqual(blad.dodatkowe, {"szczegol": "polecenie miejsca x: brak programu"})

    def test_kod_jest_taki_sam_jak_w_zdarzeniu_bledu_wysylanym_stronie(self) -> None:
        blad = miejsce.BladMiejsca("Brak konfiguracji miejsca.", "szczegół")
        with mock.patch.object(usluga.dziennik, "blad"):
            zdarzenie = usluga.Asystent.zglos_blad_miejsca(mock.Mock(), blad)
        self.assertEqual((zdarzenie["typ"], zdarzenie["kod"], zdarzenie["komunikat"]), ("blad", blad.kod, "Brak konfiguracji miejsca."))


if __name__ == "__main__":
    unittest.main()
