"""Opis akcji dla okna potwierdzenia (`rdzen/opis_akcji.py`): kształt rekordu, wartości domyślne, tożsamość z dawną ścieżką modułu."""

import unittest

from danaco_diagnostic import opis_akcji as dawny_modul
from danaco_diagnostic.rdzen import opis_akcji
from danaco_diagnostic.rdzen.opis_akcji import OpisAkcji


def opis_probny(**pola) -> OpisAkcji:
    return OpisAkcji(**{
        "opis": "Zatrzymanie usługi.", "ostrzezenia": ["Usługa przestanie odpowiadać."], "ryzyko": "srednie", "ryzyko_powod": "Usługa jest używana.",
        "odwracalne": "tak", "cofniecie": "Uruchom usługę ponownie.", "szczegoly": [("Usługa", "ssh.service")], **pola,
    })


class TestOpisuAkcji(unittest.TestCase):
    def test_pola_opcjonalne_maja_wartosci_domyslne(self) -> None:
        opis = opis_probny()
        self.assertEqual((opis.krytyczne, opis.wymaga_hasla), (None, False))

    def test_kolejnosc_pol_jest_stala_bo_rekord_bywa_rozpakowywany_pozycyjnie(self) -> None:
        self.assertEqual(OpisAkcji._fields, ("opis", "ostrzezenia", "ryzyko", "ryzyko_powod", "odwracalne", "cofniecie", "szczegoly", "krytyczne", "wymaga_hasla"))

    def test_rekord_jest_niezmienny_a_dane_mozna_zamienic_na_slownik(self) -> None:
        opis = opis_probny(krytyczne="Obiekt krytyczny dla serwera.", wymaga_hasla=True)
        with self.assertRaises(AttributeError):
            opis.ryzyko = "niskie"  # type: ignore[misc]
        slownik = opis._asdict()
        self.assertEqual((slownik["krytyczne"], slownik["wymaga_hasla"], slownik["szczegoly"]), ("Obiekt krytyczny dla serwera.", True, [("Usługa", "ssh.service")]))

    def test_dawna_sciezka_modulu_to_ten_sam_modul(self) -> None:
        self.assertIs(dawny_modul, opis_akcji)
        self.assertIs(dawny_modul.OpisAkcji, OpisAkcji)


if __name__ == "__main__":
    unittest.main()
