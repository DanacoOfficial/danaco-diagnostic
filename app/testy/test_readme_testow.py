"""Wykaz plików w README testów i pomocy: każdy moduł ma wiersz z pierwszym zdaniem swojego docstringu, wiersze nie są zapychaczami, a wykaz zgadza się z generatorem (`python3 -m testy.rownolegle --wykaz-readme`)."""

import re
import tempfile
import unittest
from pathlib import Path

from . import rownolegle

POLECENIE_NAPRAWY = "cd app && /usr/bin/python3 -m testy.rownolegle --wykaz-readme --zapisz"
# Zapadka (A10-09): moduły testów bez docstringu modułu dostają w wykazie wiersz zastępczy z nazwami klas; liczba nie rośnie, każdy nowy moduł ma docstring.
LIMIT_MODULOW_BEZ_OPISU = 85
KATALOG_TESTOW = rownolegle.KATALOG_TESTOW
WIERSZ = re.compile(r"^\| `([^`]+)` \| (.*) \| administrator \| tak \|$")


def wiersze_wykazu(readme: Path) -> dict[str, str]:
    """Nazwa pliku/katalogu → opis z wierszy wykazu README."""
    return {m.group(1): m.group(2) for linia in readme.read_text(encoding="utf-8").splitlines() if (m := WIERSZ.match(linia))}


class TestPierwszegoZdania(unittest.TestCase):
    def test_zdanie_konczy_sie_kropka_przed_nastepnym_zdaniem(self) -> None:
        self.assertEqual(rownolegle.pierwsze_zdanie("Pierwsze zdanie. Drugie zdanie."), "Pierwsze zdanie.")
        self.assertEqual(rownolegle.pierwsze_zdanie("Cały opis bez drugiego zdania."), "Cały opis bez drugiego zdania.")

    def test_skroty_i_liczby_nie_koncza_zdania(self) -> None:
        self.assertEqual(rownolegle.pierwsze_zdanie("Parser (np. WireGuard) czyta wersję 3.13 i kończy. Dalej."), "Parser (np. WireGuard) czyta wersję 3.13 i kończy.")
        self.assertEqual(rownolegle.pierwsze_zdanie("Wartość 0.5 s, tzn. pół sekundy. Reszta."), "Wartość 0.5 s, tzn. pół sekundy.")

    def test_zdanie_z_wieloma_wierszami_i_znakami_kodu(self) -> None:
        tekst = "Testy `a.b` w wielu\nwierszach:\n- jedno,\n- drugie. Kolejne zdanie."
        self.assertEqual(rownolegle.pierwsze_zdanie(tekst), "Testy `a.b` w wielu wierszach: - jedno, - drugie.")

    def test_nazwa_czytelna_z_klasy_testow(self) -> None:
        self.assertEqual(rownolegle.nazwa_czytelna("TestZapisuSubskrypcji"), "zapisu subskrypcji")
        self.assertEqual(rownolegle.nazwa_czytelna("PodstawaKopiowania"), "podstawa kopiowania")


class TestOpisuModulu(unittest.TestCase):
    def opis(self, tresc: str) -> tuple[str, bool]:
        with tempfile.TemporaryDirectory() as tmp:
            plik = Path(tmp) / "test_probny.py"
            plik.write_text(tresc, encoding="utf-8")
            return rownolegle.opis_modulu(plik)

    def test_docstring_modulu_to_pierwsze_zdanie(self) -> None:
        self.assertEqual(self.opis('"""Opis modułu. Szczegóły."""\n\nclass TestA: pass\n'), ("Opis modułu.", True))

    def test_bez_docstringu_modulu_pierwsza_klasa_z_docstringiem(self) -> None:
        self.assertEqual(self.opis('class TestA:\n    """Opis klasy. Reszta."""\n'), ("Opis klasy.", False))

    def test_bez_zadnego_docstringu_wiersz_wymienia_klasy_i_jest_oznaczony(self) -> None:
        opis, z_docstringu = self.opis("class TestZapisuPlikow: pass\n\n\nclass TestOdczytuKont: pass\n")
        self.assertFalse(z_docstringu)
        self.assertEqual(opis, rownolegle.PREFIKS_BEZ_DOCSTRINGU + "zapisu plikow, odczytu kont.")

    def test_wiersz_zastepczy_jest_przyciety_dla_wielu_klas(self) -> None:
        opis, _ = self.opis("\n".join(f"class TestKlasa{n}: pass" for n in range(8)))
        self.assertTrue(opis.endswith(" …."), opis)


class TestWstawianiaWykazu(unittest.TestCase):
    README = "# x\n\n## Cel\nopis\n\n## Wykaz\n| stara | tabela |\n\n## Sprzątanie\nnic\n"

    def test_pierwsze_wstawienie_zastepuje_cala_sekcje_wykaz_i_zachowuje_reszte(self) -> None:
        wynik = rownolegle.wstaw_wykaz(self.README, "<WYKAZ>\n" + rownolegle.KONIEC_WYKAZU)
        self.assertIn("## Cel\nopis\n\n## Wykaz\n<WYKAZ>", wynik)
        self.assertNotIn("stara", wynik)
        self.assertTrue(wynik.endswith("\n## Sprzątanie\nnic\n"))

    def test_kolejne_wstawienie_zamienia_tylko_blok_miedzy_znacznikami(self) -> None:
        raz = rownolegle.wstaw_wykaz(self.README, rownolegle.POCZATEK_WYKAZU + "\nPIERWSZY\n" + rownolegle.KONIEC_WYKAZU)
        dwa = rownolegle.wstaw_wykaz(raz, rownolegle.POCZATEK_WYKAZU + "\nDRUGI\n" + rownolegle.KONIEC_WYKAZU)
        self.assertIn("DRUGI", dwa)
        self.assertNotIn("PIERWSZY", dwa)
        self.assertEqual(dwa.count(rownolegle.KONIEC_WYKAZU), 1)
        self.assertTrue(dwa.endswith("\n## Sprzątanie\nnic\n"))

    def test_readme_bez_sekcji_wykaz_to_blad(self) -> None:
        with self.assertRaises(ValueError):
            rownolegle.wstaw_wykaz("# x\n\n## Cel\nopis\n", "x")


class TestWykazuReadmeTestow(unittest.TestCase):
    def test_wykaz_zgadza_sie_z_docstringami_modulow(self) -> None:
        for readme in rownolegle.READMY_Z_WYKAZEM:
            with self.subTest(str(readme.relative_to(KATALOG_TESTOW))):
                self.assertTrue(rownolegle.odswiez_wykaz(readme), f"Wykaz w {readme} jest nieaktualny (nowy, usunięty albo zmieniony moduł albo docstring). Popraw: {POLECENIE_NAPRAWY}")

    def test_kazdy_modul_testow_i_kazda_pomoc_ma_wiersz(self) -> None:
        wiersze = wiersze_wykazu(KATALOG_TESTOW / "README.md")
        for plik in sorted(KATALOG_TESTOW.glob("*.py")):
            with self.subTest(plik.name):
                self.assertIn(plik.name, wiersze, f"{plik.name} nie ma wiersza w README testów. Popraw: {POLECENIE_NAPRAWY}")
        pomoce = wiersze_wykazu(KATALOG_TESTOW / "pomoce" / "README.md")
        for plik in sorted((KATALOG_TESTOW / "pomoce").glob("*.py")):
            with self.subTest("pomoce/" + plik.name):
                self.assertIn(plik.name, pomoce, f"{plik.name} nie ma wiersza w pomoce/README.md. Popraw: {POLECENIE_NAPRAWY}")

    def test_kazdy_podkatalog_testow_z_plikami_ma_wiersz(self) -> None:
        wiersze = wiersze_wykazu(KATALOG_TESTOW / "README.md")
        for katalog in sorted(p for p in KATALOG_TESTOW.iterdir() if p.is_dir() and p.name not in rownolegle.POMIJANE_KATALOGI and any(p.iterdir())):
            with self.subTest(katalog.name):
                self.assertIn(katalog.name + "/", wiersze)

    def test_zaden_wiersz_nie_jest_zapychaczem(self) -> None:
        for readme in rownolegle.READMY_Z_WYKAZEM:
            for nazwa, opis in wiersze_wykazu(readme).items():
                with self.subTest(nazwa):
                    self.assertFalse(opis.lower().startswith("testy:"), f"Wiersz „{nazwa}” to zapychacz („{opis}”): opisz moduł w docstringu.")
                    self.assertNotEqual(opis.lower().rstrip("."), nazwa.removesuffix(".py").replace("_", " ").lower())
                    self.assertGreaterEqual(len(opis), 8)

    def test_wiersz_modulu_z_docstringiem_zaczyna_sie_od_jego_pierwszego_zdania(self) -> None:
        wiersze = wiersze_wykazu(KATALOG_TESTOW / "README.md")
        for plik in sorted(KATALOG_TESTOW.glob("test_*.py")):
            opis, z_docstringu = rownolegle.opis_modulu(plik)
            if z_docstringu:
                with self.subTest(plik.name):
                    self.assertEqual(wiersze[plik.name].replace("\\|", "|"), opis)

    def test_moduly_bez_docstringu_modulu_nie_przybywaja(self) -> None:
        bez_opisu = [nazwa for readme in rownolegle.READMY_Z_WYKAZEM for nazwa, _, z_docstringu in rownolegle.wpisy_wykazu(readme.parent) if nazwa.endswith(".py") and not z_docstringu]
        self.assertLessEqual(len(bez_opisu), LIMIT_MODULOW_BEZ_OPISU, "Nowy moduł bez docstringu modułu: dopisz jedno zdanie opisu na początku pliku.")

    def test_wymagania_srodowiska_z_readme_zostaly(self) -> None:
        tresc = (KATALOG_TESTOW / "README.md").read_text(encoding="utf-8")
        self.assertIn("## Wymagania środowiska", tresc)
        self.assertIn("| Co | Które testy | Gdy brakuje |", tresc)
        for wymaganie in ("Python 3.13", "ssh-keygen", "rsync", "Playwright"):
            self.assertIn(wymaganie, tresc)

    def test_kazdy_plik_testow_przegladarkowych_jest_w_wykazie(self) -> None:
        wiersze = wiersze_wykazu(KATALOG_TESTOW / "README.md")
        for plik in rownolegle.pliki_przegladarkowe(KATALOG_TESTOW):
            if plik.parent == KATALOG_TESTOW:
                self.assertIn(plik.name, wiersze)
