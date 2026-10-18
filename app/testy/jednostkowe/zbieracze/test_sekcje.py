"""Tablica `SEKCJE` warstwy zbieraczy: nazwy sekcji są kluczami stanu serwera z kontraktu, zależności (`po`) są spełnione w kolejności tablicy,
a `stan.zbierz_sekcje` zamienia błąd zbieracza i brak dostawcy na sekcję `niedostepne` bez przerywania próbki."""

import json
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import zbieracze
from danaco_diagnostic.kontekst import BladZrodla, Kontekst
from danaco_diagnostic.zbieracze import POLA_ZASOBOW, SEKCJE, Sekcja, stan, z_kontekstu

from testy.kontraktowe.test_stan_ksztalt import PLIK_KONTRAKTU, SEKCJE_POZA_STANEM_PROBNYM
from testy.podstawa import PrzypadekZKatalogiem

# Pola stanu, których nie zbiera żaden zbieracz z tablicy: stałe próbki i kroki pochodne składane w `stan.zbierz_serwer` po pętli.
POLA_SKLADANE = {"serwer", "osiagalny", "zebrano", "czas_zbierania_ms", "wersja_programu", "alarmy", "trend"}


def klucze_stanu_z_kontraktu() -> set[str]:
    return set(json.loads(Path(PLIK_KONTRAKTU).read_text(encoding="utf-8"))["serwer"]) | set(SEKCJE_POZA_STANEM_PROBNYM)


class TestTablicySekcji(unittest.TestCase):
    def test_nazwy_sa_unikatowe_i_sa_kluczami_stanu(self) -> None:
        nazwy = [s.nazwa for s in SEKCJE]
        self.assertEqual(len(nazwy), len(set(nazwy)))
        klucze = klucze_stanu_z_kontraktu()
        for sekcja in SEKCJE:
            with self.subTest(sekcja=sekcja.nazwa):
                if sekcja.nazwa == "zasoby":
                    self.assertTrue(set(POLA_ZASOBOW) <= klucze, POLA_ZASOBOW)
                else:
                    self.assertIn(sekcja.nazwa, klucze)

    def test_tablica_i_pola_skladane_pokrywaja_caly_stan(self) -> None:
        zbierane = {s.nazwa for s in SEKCJE if s.nazwa != "zasoby"} | set(POLA_ZASOBOW)
        self.assertEqual(zbierane | POLA_SKLADANE, klucze_stanu_z_kontraktu())
        self.assertFalse(zbierane & POLA_SKLADANE)

    def test_kolejnosc_jest_topologiczna(self) -> None:
        wczesniejsze: set[str] = set()
        for sekcja in SEKCJE:
            with self.subTest(sekcja=sekcja.nazwa):
                for wymagana in sekcja.po:
                    self.assertIn(wymagana, wczesniejsze, f"sekcja {sekcja.nazwa} wymaga {wymagana} zebranej wcześniej")
            wczesniejsze.add(sekcja.nazwa)

    def test_zaleznosci_wskazuja_istniejace_sekcje(self) -> None:
        nazwy = {s.nazwa for s in SEKCJE}
        for sekcja in SEKCJE:
            self.assertTrue(set(sekcja.po) <= nazwy, (sekcja.nazwa, sekcja.po))
            self.assertNotIn(sekcja.nazwa, sekcja.po)

    def test_sekcja_jest_niezmienna(self) -> None:
        with self.assertRaises(AttributeError):
            SEKCJE[0].nazwa = "inna"  # type: ignore[misc]

    def test_zbieracze_sa_funkcjami_modulow_zbieraczy(self) -> None:
        for sekcja in SEKCJE:
            with self.subTest(sekcja=sekcja.nazwa):
                self.assertTrue(callable(sekcja.zbierz))
                if sekcja.nazwa not in ("strony", "danaco_config"):
                    self.assertTrue(sekcja.zbierz.__module__.startswith(zbieracze.__name__ + "."), sekcja.zbierz.__module__)


class TestZbieraniaSekcji(PrzypadekZKatalogiem):
    def kontekst_z_postepem(self, zgloszenia: list[str]) -> Kontekst:
        return self.kontekst(postep=lambda: zgloszenia.append("p"))

    def test_wynik_zbieracza_wraca_bez_zmian_i_zglasza_postep(self) -> None:
        zgloszenia: list[str] = []
        sekcja = Sekcja("probna", lambda k: {"dostepne": True, "lista": [1]}, "Nie udało się.")
        self.assertEqual(stan.zbierz_sekcje(self.kontekst_z_postepem(zgloszenia), sekcja), {"dostepne": True, "lista": [1]})
        self.assertEqual(zgloszenia, ["p"])

    def test_blad_zrodla_daje_sekcje_niedostepna_z_komunikatem_bledu(self) -> None:
        def zbierz(k: Kontekst) -> dict[str, Any]:
            raise BladZrodla("Źródło nie odpowiada.")

        zgloszenia: list[str] = []
        wynik = stan.zbierz_sekcje(self.kontekst_z_postepem(zgloszenia), Sekcja("probna", zbierz, "Nie udało się.", z_lista=True))
        self.assertEqual(wynik, {"dostepne": False, "powod": "Źródło nie odpowiada.", "lista": []})
        self.assertEqual(zgloszenia, ["p"], "postęp także po nieudanej sekcji")

    def test_inny_blad_daje_sekcje_niedostepna_z_powodem_z_tablicy(self) -> None:
        def zbierz(k: Kontekst) -> dict[str, Any]:
            raise ZeroDivisionError("błąd programu")

        wynik = stan.zbierz_sekcje(self.kontekst(), Sekcja("probna", zbierz, "Nie udało się odczytać sekcji próbnej."))
        self.assertEqual(wynik, {"dostepne": False, "powod": "Nie udało się odczytać sekcji próbnej."})

    def test_sekcja_z_kontekstu_bez_dostawcy_jest_niedostepna(self) -> None:
        sekcja = Sekcja("strony", z_kontekstu("sekcja_stron"), "Sprawdzanie stron i usług nie jest uruchomione.")
        self.assertEqual(stan.zbierz_sekcje(self.kontekst(), sekcja), {"dostepne": False, "powod": "Sprawdzanie stron i usług nie jest uruchomione."})
        k = self.kontekst(sekcja_stron=lambda: {"dostepne": True, "cele": []})
        self.assertEqual(stan.zbierz_sekcje(k, sekcja), {"dostepne": True, "cele": []})

    def test_pola_zasobow_po_awarii_calego_zbieracza(self) -> None:
        pola = stan._pola_zasobow({"dostepne": False, "powod": "Nie udało się odczytać zasobów serwera (/proc)."})
        self.assertEqual(sorted(pola), sorted(POLA_ZASOBOW))
        self.assertEqual((pola["rozruch"], pola["jadro"], pola["system"]), (None, None, None))
        self.assertEqual(pola["dyski"], {"dostepne": False, "powod": "Nie udało się odczytać zasobów serwera (/proc).", "lista": []})
        self.assertIs(pola["procesor"]["dostepne"], False)
        self.assertIs(pola["pamiec"]["dostepne"], False)


if __name__ == "__main__":
    unittest.main()
