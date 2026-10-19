"""Cykle importów między modułami (silnie spójne składowe grafu, algorytm Tarjana): dzisiejsze cykle są zamrożone w `cykle.json`, nowych nie wolno dodawać.

Węzły noszą dawne nazwy modułów (patrz `test_warstwy`), więc lista nie zmienia się przy przenoszeniu modułów do podpakietów. Cykle rozcina się
wstrzyknięciem zależności albo przeniesieniem wspólnej części do niższej warstwy; docelowo lista jest pusta. Zniknięcie cyklu nie wymaga zmiany
pliku (zapadka tylko maleje); pole `do_usuniecia_przez` wskazuje pakiet prac, którego zmiana rozcina cykl."""

import json
import re
import unittest
import warnings
from pathlib import Path

from .test_warstwy import wczytaj_narzedzie

PLIK_CYKLI = Path(__file__).with_name("cykle.json")
WZOR_PAKIETOW = re.compile(r"^W\d\d(, W\d\d)*$")


def wczytaj_cykle(plik: Path = PLIK_CYKLI) -> list[dict]:
    return json.loads(plik.read_text(encoding="utf-8"))["cykle"]


# Cykle po scaleniu fali 1 (projekt architektury, rozdz. Z.1): każdy jako posortowana krotka węzłów.
CYKLE_ZAMROZONE = frozenset(tuple(cykl["wezly"]) for cykl in wczytaj_cykle())


class TestCykliImportow(unittest.TestCase):
    def test_cykle_nie_przybywaja_i_zadny_nie_rosnie(self) -> None:
        g = wczytaj_narzedzie()
        graf, _, _ = g.zbuduj_graf()
        obecne = set(g.cykle(graf))
        nowe = [" <-> ".join(c) for c in sorted(obecne - CYKLE_ZAMROZONE)]
        self.assertEqual(nowe, [], "Nowy cykl importów (albo dawny urósł o kolejny moduł). Rozetnij go wstrzyknięciem zależności lub przeniesieniem "
                                  "wspólnej części do niższej warstwy:\n" + "\n".join(nowe))
        znikle = [" <-> ".join(c) for c in sorted(CYKLE_ZAMROZONE - obecne)]
        if znikle:  # zniknięcie jest dozwolone; ostrzeżenie przypomina o usunięciu wpisu
            warnings.warn("Cykle z cykle.json, których już nie ma w grafie (usuń wpisy): " + "; ".join(znikle), stacklevel=1)

    def test_zamrozone_cykle_sa_krotkami_posortowanych_wezlow(self) -> None:
        for cykl in CYKLE_ZAMROZONE:
            with self.subTest(cykl=cykl):
                self.assertEqual(list(cykl), sorted(cykl))
                self.assertGreater(len(cykl), 1)

    def test_kazdy_cykl_w_pliku_ma_powod_i_pakiet_prac_ktory_go_rozetnie(self) -> None:
        cykle = wczytaj_cykle()
        self.assertEqual(len({tuple(c["wezly"]) for c in cykle}), len(cykle), "ten sam cykl dwa razy")
        for cykl in cykle:
            with self.subTest(cykl=cykl["wezly"]):
                self.assertRegex(cykl["do_usuniecia_przez"], WZOR_PAKIETOW)
                self.assertTrue(cykl["powod"].strip())
                self.assertEqual(set(cykl), {"wezly", "do_usuniecia_przez", "powod"})


class TestAlgorytmuTarjana(unittest.TestCase):
    def setUp(self) -> None:
        self.cykle = wczytaj_narzedzie().cykle

    def test_graf_bez_cykli_i_petla_wlasna_nie_daja_cyklu(self) -> None:
        self.assertEqual(self.cykle({"a": {"b"}, "b": {"c"}, "c": set()}), [])
        self.assertEqual(self.cykle({"a": {"a"}}), [])

    def test_dwa_rozlaczne_cykle_i_jeden_trzywezlowy(self) -> None:
        graf = {"a": {"b"}, "b": {"a"}, "c": {"d"}, "d": {"e"}, "e": {"c"}, "f": {"a", "c"}}
        self.assertEqual(self.cykle(graf), [("a", "b"), ("c", "d", "e")])

    def test_cykl_polaczony_dluzsza_droga_jest_jedna_skladowa(self) -> None:
        graf = {"a": {"b"}, "b": {"c"}, "c": {"a", "d"}, "d": {"b"}}
        self.assertEqual(self.cykle(graf), [("a", "b", "c", "d")])

    def test_wezel_wystepujacy_tylko_jako_cel_jest_obslugiwany(self) -> None:
        self.assertEqual(self.cykle({"a": {"nieznany"}}), [])


if __name__ == "__main__":
    unittest.main()
