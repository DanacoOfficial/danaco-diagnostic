# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import unittest
from unittest import mock

from danaco_diagnostic import synchronization
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem, ustawienia_probne


def publikacja(przed: int | None = 0, za: int | None = 0, zapisuje: bool = True, gotowa: bool = True, powody: list[str] | None = None) -> dict:
    return {"przed": przed, "za": za, "ten_serwer_zapisuje": zapisuje, "gotowa": gotowa, "powody": powody or []}


class TestPlanuSynchronizacji(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog)

    def plan(self, pub: dict, niezatwierdzone: int | None = 0, do_zlozenia: list | None = None) -> tuple[list[str], list[str]]:
        return synchronization._plan(self.u, pub, niezatwierdzone, do_zlozenia or [])

    def test_zgodny_bez_krokow(self) -> None:
        self.assertEqual(self.plan(publikacja()), ([], []))

    def test_wyslanie_pobranie_i_zlozenie(self) -> None:
        kroki, przeszkody = self.plan(publikacja(przed=2))
        self.assertEqual((kroki, przeszkody), (["Wyślij 2 zatwierdzeń konfiguracji do GitHuba."], []))
        kroki, _ = self.plan(publikacja(za=3), do_zlozenia=[{"miejsce": "danaco-lex/agent", "powod": "x"}])
        self.assertEqual(kroki[0], "Pobierz 3 nowych zatwierdzeń z GitHuba (bez scalania).")
        self.assertIn("(1 teraz)", kroki[1])

    def test_przeszkody_reczne_zmiany_rozjazd_i_drugi_serwer(self) -> None:
        self.assertIn("ręcznie zmienionych", self.plan(publikacja(), niezatwierdzone=4)[1][0])
        self.assertIn("rozjechane", self.plan(publikacja(przed=1, za=1))[1][0])
        self.assertIn("wysyła je tylko serwer zapisu", self.plan(publikacja(przed=1, zapisuje=False))[1][0])
        self.assertEqual(self.plan(publikacja(przed=1, gotowa=False, powody=["Publikacja jest wyłączona."]))[1], ["Publikacja jest wyłączona."])


class TestOdczytuIAkcji(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = Kontekst(ustawienia_probne(self.katalog))

    def test_parametry_i_cel(self) -> None:
        for parametry in ({"pobierz": "tak"}, {"inne": True}):
            with self.subTest(parametry=parametry), self.assertRaises(BladAkcji):
                synchronization.odczytaj(self.k, parametry)
        self.assertEqual(synchronization.waliduj_cel(synchronization.SYNCHRONIZUJ, None), {})
        with self.assertRaises(BladAkcji):
            synchronization.waliduj_cel(synchronization.SYNCHRONIZUJ, {"krok": "x"})

    def test_przygotowanie_odmawia_bez_pobrania_i_przy_zgodnym(self) -> None:
        stan = {"pobrano": "brak sieci", "przeszkody": [], "plan": ["x"]}
        with mock.patch.object(synchronization, "odczytaj", return_value=stan), self.assertRaises(BladAkcji) as blad:
            synchronization.przygotuj(self.k, self.k.ustawienia, synchronization.SYNCHRONIZUJ, {})
        self.assertIn("brak sieci", blad.exception.komunikat)
        for stan in ({"pobrano": "ok", "przeszkody": [], "plan": []}, {"pobrano": "ok", "przeszkody": ["Publikacja jest wyłączona."], "plan": []}):
            with mock.patch.object(synchronization, "odczytaj", return_value=stan), self.assertRaises(BladAkcji) as blad:
                synchronization.przygotuj(self.k, self.k.ustawienia, synchronization.SYNCHRONIZUJ, {})
            self.assertEqual(blad.exception.kod, "cel-niedozwolony")

    def test_przeszkoda_wysylania_nie_blokuje_zlozenia(self) -> None:
        kroki, przeszkody = synchronization._plan(self.k.ustawienia, publikacja(przed=2, gotowa=False, powody=["Publikacja jest wyłączona."]), 0, [{"miejsce": "a/b", "powod": "x"}])
        self.assertEqual(len(kroki), 1)
        self.assertTrue(kroki[0].startswith("Złóż miejsca"))
        self.assertEqual(przeszkody, ["Publikacja jest wyłączona."])
        kroki, _ = synchronization._plan(self.k.ustawienia, publikacja(za=2), 3, [])
        self.assertEqual(kroki, [])

    def test_opis_przygotowania_z_planem_i_punktem_powrotu(self) -> None:
        stan = {"pobrano": "ok", "przeszkody": ["Publikacja jest wyłączona."], "plan": ["Pobierz 1 nowych zatwierdzeń z GitHuba (bez scalania)."], "head": {"commit": "abc1234", "temat": "t"},
                "publikacja": publikacja(za=1), "do_zlozenia": []}
        with mock.patch.object(synchronization, "odczytaj", return_value=stan):
            opis = synchronization.przygotuj(self.k, self.k.ustawienia, synchronization.SYNCHRONIZUJ, {})
        self.assertEqual(opis.ostrzezenia[:2], [stan["plan"][0], "Bez zmian (do decyzji): Publikacja jest wyłączona."])
        self.assertIn("abc1234", opis.cofniecie)


if __name__ == "__main__":
    unittest.main()
