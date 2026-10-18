"""Punkt montowania `szablon/index.html` równa się wynikowi generatora z `manifest.json`: wpisy arkuszy i modułów leżą wyłącznie w blokach
generowanych, w kolejności z manifestu, a kontenery `data-komponent` w treści pliku to dokładnie lista `kontenery` manifestu."""

import importlib.util
import re
import unittest
from pathlib import Path

from danaco_diagnostic.interfejs import manifest, skladanie

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[3]
KATALOG_SZABLONU = KORZEN_REPOZYTORIUM / "app" / "szablon"
PLIK_GENERATORA = KORZEN_REPOZYTORIUM / "narzedzia" / "interfejs" / "generuj_index.py"


def wczytaj_generator():
    specyfikacja = importlib.util.spec_from_file_location("generuj_index", PLIK_GENERATORA)
    modul = importlib.util.module_from_spec(specyfikacja)
    specyfikacja.loader.exec_module(modul)
    return modul


class TestIndexZManifestu(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.generator = wczytaj_generator()
        cls.index = (KATALOG_SZABLONU / "index.html").read_text(encoding="utf-8")
        cls.rozwiazany = manifest.rozwiaz(KATALOG_SZABLONU)

    def test_index_rowna_sie_wynikowi_generatora(self) -> None:
        self.assertEqual(self.index, self.generator.wygeneruj(KATALOG_SZABLONU),
                         "index.html różni się od manifestu: uruchom `python3 -m narzedzia.interfejs.generuj_index` (albo popraw manifest.json).")

    def test_sprawdzenie_z_wiersza_polecen(self) -> None:
        self.assertEqual(self.generator.main(["--sprawdz"]), 0)

    def test_wpisy_arkuszy_i_modulow_leza_tylko_w_blokach_generowanych(self) -> None:
        blok_arkuszy = skladanie.WZORZEC_BLOKU_ARKUSZY.search(self.index)
        blok_modulow = skladanie.WZORZEC_BLOKU_MODULOW.search(self.index)
        self.assertIsNotNone(blok_arkuszy)
        self.assertIsNotNone(blok_modulow)
        self.assertEqual(skladanie.WZORZEC_ARKUSZA.findall(self.index), skladanie.WZORZEC_ARKUSZA.findall(blok_arkuszy.group(1)))
        self.assertEqual(skladanie.WZORZEC_MODULU.findall(self.index), skladanie.WZORZEC_MODULU.findall(blok_modulow.group(1)))
        self.assertEqual(skladanie.WZORZEC_ARKUSZA.findall(self.index), list(self.rozwiazany.arkusze))
        self.assertEqual(skladanie.WZORZEC_MODULU.findall(self.index), list(self.rozwiazany.moduly))

    def test_kazdy_wpis_w_osobnym_wierszu(self) -> None:
        for wiersz in self.index.splitlines():
            with self.subTest(wiersz=wiersz[:80]):
                self.assertLessEqual(wiersz.count("<link rel=\"stylesheet\""), 1)
                self.assertLessEqual(wiersz.count("<script type=\"module\""), 1)

    def test_kontenery_w_tresci_rownaja_sie_liscie_manifestu(self) -> None:
        kontenery = list(dict.fromkeys(m.group("nazwa") for m in skladanie.WZORZEC_KONTENERA.finditer(self.index)))
        self.assertEqual(kontenery, list(self.rozwiazany.manifest.kontenery))
        self.assertEqual(len(re.findall(r'data-komponent="', self.index)), len(list(skladanie.WZORZEC_KONTENERA.finditer(self.index))),
                         "każdy kontener data-komponent ma znacznik zamykający (element bez niego, np. <input>, owija się w <div>)")

    def test_kontener_bez_katalogu_komponentu_jest_wyjatkiem_z_listy(self) -> None:
        bez_katalogu = sorted(k for k in self.rozwiazany.manifest.kontenery if k not in self.rozwiazany.komponenty)
        self.assertEqual(bez_katalogu, sorted(manifest.KONTENERY_BEZ_KOMPONENTU))

    def test_fragmenty_html_komponentow_sa_kontenerami(self) -> None:
        """Komponent z fragmentem `<nazwa>.html` jest wstawiany do kontenera o tej nazwie, więc musi być w `kontenery` (inaczej fragment nikogo nie dotyczy)."""
        z_fragmentem = sorted(n for n, k in self.rozwiazany.komponenty.items() if k.plik(".html") is not None)
        self.assertEqual(sorted(set(z_fragmentem) - set(self.rozwiazany.manifest.kontenery)), [])


if __name__ == "__main__":
    unittest.main()
