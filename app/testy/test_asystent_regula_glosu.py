import dataclasses
import unittest

from danaco_diagnostic.asystent_ustawienia import DOMYSLNE, regula_glosowa, sprawdz_wartosc
from danaco_diagnostic.uwierzytelnianie import BladAkcji


class TestRegulaGlosowa(unittest.TestCase):
    def test_domyslna_regula(self) -> None:
        tekst = regula_glosowa(DOMYSLNE)
        self.assertIn("najwyżej 4 krótkich zdaniach", tekst)
        self.assertIn("ścieżek plików", tekst)
        self.assertIn("tylko na prośbę", tekst)

    def test_wylaczone_zakazy_znikaja(self) -> None:
        u = dataclasses.replace(DOMYSLNE, glos_zdania_max=1, glos_bez_sciezek=False, glos_bez_kodu=False, glos_bez_list=False, glos_szczegoly_na_prosbe=False)
        self.assertEqual(regula_glosowa(u), "Pytanie zadano głosem i odpowiedź zostanie przeczytana na głos: odpowiedz w jednym krótkim zdaniu.")

    def test_zakres_liczby_zdan(self) -> None:
        self.assertEqual(sprawdz_wartosc("glos_zdania_max", 8), 8)
        with self.assertRaises(BladAkcji):
            sprawdz_wartosc("glos_zdania_max", 0)


if __name__ == "__main__":
    unittest.main()
