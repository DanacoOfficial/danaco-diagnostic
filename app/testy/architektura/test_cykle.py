"""Cykle importów między modułami (silnie spójne składowe grafu, algorytm Tarjana): dzisiejsze cykle są zamrożone, nowych nie wolno dodawać.

Węzły noszą dawne nazwy modułów (patrz `test_warstwy`), więc lista nie zmienia się przy przenoszeniu modułów do podpakietów. Cykle rozcina się
wstrzyknięciem zależności albo przeniesieniem wspólnej części do niższej warstwy; docelowo lista jest pusta."""

import unittest

from .test_warstwy import wczytaj_narzedzie

# Cykle z początku fali 1 (projekt architektury, rozdz. Z.1): każdy jako posortowana krotka węzłów.
CYKLE_ZAMROZONE = frozenset({
    ("adresy_wlasciciela", "odwiedziny_klasyfikacja"),
    ("config_katalog", "config_zmiany"),
    ("config_zasoby", "dostepy_akcje"),
    ("eksplorator", "kosz_wpisy"),
    ("uslugi", "zadania", "zadania_szczegoly", "zarzadzanie_uslugami"),
})


class TestCykliImportow(unittest.TestCase):
    def test_cykle_nie_przybywaja_i_zadny_nie_rosnie(self) -> None:
        g = wczytaj_narzedzie()
        graf, _, _ = g.zbuduj_graf()
        nowe = [" <-> ".join(c) for c in g.cykle(graf) if c not in CYKLE_ZAMROZONE]
        self.assertEqual(nowe, [], "Nowy cykl importów (albo dawny urósł o kolejny moduł). Rozetnij go wstrzyknięciem zależności lub przeniesieniem "
                                  "wspólnej części do niższej warstwy:\n" + "\n".join(nowe))

    def test_zamrozone_cykle_sa_krotkami_posortowanych_wezlow(self) -> None:
        for cykl in CYKLE_ZAMROZONE:
            with self.subTest(cykl=cykl):
                self.assertEqual(list(cykl), sorted(cykl))
                self.assertGreater(len(cykl), 1)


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
