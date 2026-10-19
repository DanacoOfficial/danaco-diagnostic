"""Równoległe uruchamianie testów: podział testów przeglądarkowych na procesy, wykaz `PROCESY_PRZEGLADARKI` i odkrywanie grup po pakietach (każdy test w dokładnie jednej grupie, stała kolejność, `--pakiet`)."""

import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from . import rownolegle


class TestProcesowPrzegladarki(unittest.TestCase):
    def procesy(self, watki: int, obciazenie: float, grupy: int = 24) -> int:
        with mock.patch.object(rownolegle.os, "cpu_count", return_value=watki), \
                mock.patch.object(rownolegle.os, "getloadavg", return_value=(obciazenie, 0.0, 0.0)):
            return rownolegle.procesy_przegladarki(grupy)

    def test_wolny_serwer_uruchamia_grupy_wedlug_wolnych_watkow(self) -> None:
        self.assertEqual(self.procesy(32, 0.0), 16)

    def test_bez_grup_ponad_ich_liczbe(self) -> None:
        self.assertEqual(self.procesy(64, 0.0, grupy=5), 5)

    def test_obciazony_serwer_zostaje_przy_minimum(self) -> None:
        self.assertEqual(self.procesy(32, 120.0), rownolegle.MIN_PROCESOW_PRZEGLADARKI)

    def test_jedna_grupa(self) -> None:
        self.assertEqual(self.procesy(32, 120.0, grupy=1), 1)


class TestWykazuProcesowPrzegladarki(unittest.TestCase):
    """`PROCESY_PRZEGLADARKI` ma wskazywać istniejące pliki; literówka po zmianie nazwy pliku po cichu wyłączyłaby podział na procesy."""

    katalog = rownolegle.KATALOG_TESTOW

    def pliki(self) -> list[Path]:
        return list(rownolegle.pliki_przegladarkowe(self.katalog))

    def test_kazdy_klucz_wskazuje_istniejacy_plik_przegladarkowy(self) -> None:
        nazwy = {plik.stem for plik in self.pliki()}
        for klucz in rownolegle.PROCESY_PRZEGLADARKI:
            with self.subTest(klucz):
                self.assertTrue(klucz.startswith("test_") and klucz.endswith("_przegladarka"), klucz)
                self.assertIn(klucz, nazwy, f"Brak pliku {klucz}.py w {self.katalog} (ani w jego podkatalogach).")

    def test_liczby_procesow_sa_dodatnie(self) -> None:
        for klucz, liczba in rownolegle.PROCESY_PRZEGLADARKI.items():
            with self.subTest(klucz):
                self.assertGreaterEqual(liczba, 1)

    def test_plik_ze_scenariuszami_z_kolejki_ma_wpis(self) -> None:
        """Scenariusze `przegladarka/*.cjs` wołające `przejmij(` dzielą się między procesy; plik testów, który je uruchamia, musi mieć wpis (choćby 1)."""
        z_kolejka = {
            plik.name for plik in (self.katalog / "przegladarka").glob("*.cjs") if plik.name != "kolejka.cjs" and "przejmij(" in plik.read_text(encoding="utf-8")
        }
        self.assertTrue(z_kolejka)
        sprawdzone = 0
        for plik in self.pliki():
            uzywane = {a or b for a, b in re.findall(r'scenariusz\s*=\s*"([\w-]+\.cjs)"|"przegladarka"\s*/\s*"([\w-]+\.cjs)"', plik.read_text(encoding="utf-8"))}
            if uzywane & z_kolejka:
                sprawdzone += 1
                with self.subTest(plik.stem):
                    self.assertIn(plik.stem, rownolegle.PROCESY_PRZEGLADARKI, f"{plik.name} uruchamia scenariusze z kolejki, ale nie ma wpisu w PROCESY_PRZEGLADARKI.")
        self.assertGreater(sprawdzone, 0)

    def test_grupy_przegladarkowe_odpowiadaja_wykazowi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            grupy = rownolegle.grupy_przegladarkowe(Path(tmp))
        self.assertEqual(len({g.cel for g in grupy}), len(self.pliki()))
        for grupa in grupy:
            modul = grupa.cel.rsplit(".", 1)[-1]
            liczba = rownolegle.PROCESY_PRZEGLADARKI.get(modul, 1)
            with self.subTest(grupa.nazwa):
                self.assertEqual(sum(1 for g in grupy if g.cel == grupa.cel), liczba)


class TestPlikowPrzegladarkowychWPodkatalogach(unittest.TestCase):
    """Po relokacji testów (`testy/przegladarkowe/`) grupy nadal powstają: nazwa modułu z pełną ścieżką pakietu, liczba procesów po nazwie pliku."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.korzen = Path(tmp.name)
        self.testy = self.korzen / "testy"
        for sciezka in ("przegladarkowe/test_strona_przegladarka.py", "przegladarkowe/test_nowy_przegladarka.py", "test_plaski_przegladarka.py",
                        "node_modules/pakiet/test_obcy_przegladarka.py", "jednostkowe/test_zwykly.py"):
            plik = self.testy / sciezka
            plik.parent.mkdir(parents=True, exist_ok=True)
            plik.write_text("", encoding="utf-8")
        (self.korzen / "kolejki").mkdir()

    def grupy(self, pakiet: str | None = None) -> list[rownolegle.Grupa]:
        with tempfile.TemporaryDirectory(dir=self.korzen) as kolejki:
            return rownolegle.grupy_przegladarkowe(Path(kolejki), pakiet, self.testy, self.korzen)

    def test_pliki_z_podkatalogow_sa_znajdowane_a_node_modules_pomijane(self) -> None:
        cele = {g.cel for g in self.grupy()}
        self.assertEqual(cele, {"testy.przegladarkowe.test_strona_przegladarka", "testy.przegladarkowe.test_nowy_przegladarka", "testy.test_plaski_przegladarka"})

    def test_liczba_procesow_zalezy_od_nazwy_pliku_bez_sciezki(self) -> None:
        grupy = self.grupy()
        strona = [g for g in grupy if g.cel.endswith("test_strona_przegladarka")]
        self.assertEqual(len(strona), rownolegle.PROCESY_PRZEGLADARKI["test_strona_przegladarka"])
        self.assertTrue(all("DANACO_KOLEJKA" in g.srodowisko for g in strona))
        self.assertEqual(len([g for g in grupy if g.cel.endswith("test_nowy_przegladarka")]), 1)

    def test_pakiet_ogranicza_grupy_do_modulu_albo_pakietu(self) -> None:
        self.assertEqual({g.cel for g in self.grupy("testy.przegladarkowe")}, {"testy.przegladarkowe.test_strona_przegladarka", "testy.przegladarkowe.test_nowy_przegladarka"})
        self.assertEqual({g.cel for g in self.grupy("testy.test_plaski_przegladarka")}, {"testy.test_plaski_przegladarka"})
        self.assertEqual(self.grupy("testy.jednostkowe"), [])


class TestGrupJednostkowych(unittest.TestCase):
    def test_kazdy_test_jest_w_dokladnie_jednej_grupie(self) -> None:
        zestaw = unittest.defaultTestLoader.discover(str(rownolegle.KATALOG_TESTOW), top_level_dir=str(rownolegle.KATALOG_APLIKACJI))
        wszystkie = [t.id() for t in rownolegle._wszystkie_testy(zestaw) if not type(t).__module__.endswith("_przegladarka")]
        powtorzone = [i for i, ile in Counter(wszystkie).items() if ile > 1]
        self.assertEqual(powtorzone, [], "Ten sam test odkryty dwukrotnie (klasa z testami zaimportowana do innego modułu testowego?).")
        w_grupach: Counter[str] = Counter()
        for grupa in rownolegle.grupy_jednostkowe():
            w_grupach.update(t.id() for t in rownolegle._wszystkie_testy(unittest.defaultTestLoader.loadTestsFromName(grupa.cel)))
        self.assertEqual(set(w_grupach), set(wszystkie))
        self.assertEqual([i for i, ile in w_grupach.items() if ile > 1], [])

    def test_kolejnosc_grup_jest_stabilna_najwieksze_pierwsze(self) -> None:
        pierwsza = rownolegle.grupy_jednostkowe("testy.jednostkowe")
        druga = rownolegle.grupy_jednostkowe("testy.jednostkowe")
        self.assertEqual([g.cel for g in pierwsza], [g.cel for g in druga])
        self.assertEqual(pierwsza, sorted(pierwsza, key=lambda g: (-g.waga, g.nazwa)))

    def test_pakiet_ogranicza_grupy(self) -> None:
        grupy = rownolegle.grupy_jednostkowe("testy.jednostkowe.rdzen")
        self.assertTrue(grupy)
        self.assertTrue(all(g.cel.startswith("testy.jednostkowe.rdzen.") for g in grupy), [g.cel for g in grupy])
        modul = rownolegle.grupy_jednostkowe("testy.test_rownolegle")
        self.assertTrue(modul)
        self.assertTrue(all(g.cel.startswith("testy.test_rownolegle.") for g in modul))

    def test_nieznany_pakiet_konczy_sie_komunikatem(self) -> None:
        with self.assertRaises(SystemExit) as kontekst:
            rownolegle.grupy_jednostkowe("testy.nie_ma_takiego_pakietu")
        self.assertIn("Nieznany pakiet testów", str(kontekst.exception))
