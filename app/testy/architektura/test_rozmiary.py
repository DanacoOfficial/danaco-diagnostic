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
# Identyfikator modułu (dawna nazwa) → (dopuszczalna liczba wierszy, termin podziału). Stan po scaleniu fali 1; wpisy `eksplorator`, `kosz_wpisy`,
# `danaco_code_cli_sessions` i `dostep` zniknęły, bo moduły podzielono poniżej granicy (W05, W06).
WYJATKI_ROZMIARU = {
    "serwer": (2026, "fala 2: podział na `http/` (W11); w fali 1 urósł o 74 wiersze po poprawkach W03 (kolejność sesja → treść, polityka treści, prawa gniazda, "
                     "limit połączeń), wyjątek znika razem z `serwer.py`"),
    "akcje": (1255, "fala 2: podział na `akcje/` (W13); w fali 1 urósł o 1 wiersz po poprawkach W04, wyjątek znika razem z `akcje.py`"),
    "asystent": (1263, "fala 3 (W21): podział `domeny/asystent/usluga.py` na usługę, konta i strumień — W10 uznał go w fali 1 za opcjonalny; urósł o 56 wierszy "
                       "po poprawkach W10"),
    "odwiedziny_zbieranie": (1151, "fala 3 (W21): podział `domeny/odwiedziny/zbieranie.py` na zbieranie i wizyty — W09 odłożył go w fali 1; urósł o 3 wiersze"),
    "uprawnienia": (890, "fala 3 (W21): podział `domeny/pliki/uprawnienia.py` po przeniesieniu do `domeny/pliki` — W05 odłożył go w fali 1; urósł o 2 wiersze"),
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
        luzne = sorted(f"{m}: limit {limit}, jest {self.wiersze.get(m, 0)}" for m, (limit, _) in WYJATKI_ROZMIARU.items() if self.wiersze.get(m, 0) < limit)
        if luzne:  # moduł skurczył się albo zniknął; ostrzeżenie przypomina o zaostrzeniu albo usunięciu wpisu
            warnings.warn("WYJATKI_ROZMIARU z limitem wyższym niż stan faktyczny (zaostrz albo usuń wpis): " + "; ".join(luzne), stacklevel=1)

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
