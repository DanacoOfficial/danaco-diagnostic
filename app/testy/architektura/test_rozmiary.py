"""Rozmiar modułów (projekt architektury, rozdz. B.4): cel do 600 wierszy, granica 800.

Moduły ponad 800 wierszy są wymienione poniżej z terminem podziału i nie mogą rosnąć (zapadka: limit to dzisiejsza liczba wierszy);
nowy moduł ponad granicę jest odrzucany. Moduły od 601 do 800 wierszy są tylko raportowane (ostrzeżenie). Moduł jest rozpoznawany po dawnej
nazwie (patrz `test_warstwy`), więc wpis przeżywa przeniesienie do podpakietu. Wpis, którego moduł skurczył się poniżej granicy albo zniknął,
można usunąć — zapadka go nie wymaga."""

import unittest
import warnings

from .test_warstwy import wczytaj_narzedzie

GRANICA_WIERSZY = 800
CEL_WIERSZY = 600
# Identyfikator modułu (dawna nazwa) → (dopuszczalna liczba wierszy, termin podziału).
WYJATKI_ROZMIARU = {
    "serwer": (1952, "fala 2: podział na `http/` (W11)"),
    "eksplorator": (1412, "fala 1: podział na `domeny/pliki` i `wspolne/sciezki` (W05)"),
    "akcje": (1254, "fala 2: podział na `akcje/` (W13)"),
    "asystent": (1207, "fala 1: podział na usługę, konta i strumień (W10)"),
    "odwiedziny_zbieranie": (1148, "następna iteracja: po ustabilizowaniu domeny odwiedzin"),
    "kosz_wpisy": (1097, "fala 1: rozcięcie cyklu z eksploratorem (W05)"),
    "danaco_code_cli_sessions": (1050, "fala 1: podział na `sesje_code_cli` i przebieg (W06)"),
    "dostep": (969, "fala 1: wydzielenie `dostep_wzorzec` (W06)"),
    "uprawnienia": (888, "fala 3: podział po przeniesieniu do `domeny/pliki` (W21)"),
}


def liczby_wierszy() -> dict[str, int]:
    """Identyfikator modułu → liczba wierszy pliku (aliasy pominięte)."""
    g = wczytaj_narzedzie()
    moduly = g.wczytaj_moduly()
    ident = g.identyfikatory(moduly)
    return {ident[nazwa]: len(m.sciezka.read_text(encoding="utf-8").splitlines()) for nazwa, m in moduly.items() if not m.alias_dla}


class TestRozmiaruModulow(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.wiersze = liczby_wierszy()

    def test_moduly_ponad_granice_sa_na_liscie_wyjatkow_i_nie_rosna(self) -> None:
        przekroczenia = []
        for modul, ile in sorted(self.wiersze.items()):
            if ile > GRANICA_WIERSZY:
                limit = WYJATKI_ROZMIARU.get(modul, (GRANICA_WIERSZY, ""))[0]
                if ile > limit:
                    przekroczenia.append(f"{modul}: {ile} wierszy (dopuszczalne {limit}; granica {GRANICA_WIERSZY})")
        self.assertEqual(przekroczenia, [], "Moduł ponad granicę rozmiaru: podziel go (rozdz. B.4) zamiast dopisywać wyjątek:\n" + "\n".join(przekroczenia))

    def test_wyjatki_maja_termin_podzialu_i_dodatni_limit(self) -> None:
        for modul, (limit, termin) in WYJATKI_ROZMIARU.items():
            with self.subTest(modul=modul):
                self.assertGreater(limit, GRANICA_WIERSZY)
                self.assertTrue(termin.strip())

    def test_moduly_od_600_do_800_wierszy_sa_tylko_raportowane(self) -> None:
        blisko = sorted(f"{m} ({n})" for m, n in self.wiersze.items() if CEL_WIERSZY < n <= GRANICA_WIERSZY)
        if blisko:
            warnings.warn(f"Moduły między {CEL_WIERSZY} a {GRANICA_WIERSZY} wierszy ({len(blisko)}): " + ", ".join(blisko), stacklevel=1)
        self.assertTrue(all(n > 0 for n in self.wiersze.values()))


if __name__ == "__main__":
    unittest.main()
