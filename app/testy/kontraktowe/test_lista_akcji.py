"""Kontrakt listy akcji: pełna lista nazw akcji i ich przynależność do list specjalnych są zamrożone w `kontrakt/akcje.json`.

Lista akcji to część kontraktu zewnętrznego (strona, dziennik akcji, polecenia podpisane między serwerami w różnych wersjach programu),
więc każda zmiana — nowa akcja, zmiana nazwy, przeniesienie między listami — wymaga świadomej zmiany pliku kontraktu w tym samym commicie.
Plik tworzy się i odświeża funkcją `listy_akcji()`: `python3 -c "import json; from testy.kontraktowe.test_lista_akcji import listy_akcji;
print(json.dumps(listy_akcji(), ensure_ascii=False, indent=2))"`.
"""

import json
import unittest
from pathlib import Path

from danaco_diagnostic import akcje
from danaco_diagnostic.akcje import rejestr

PLIK_KONTRAKTU = Path(__file__).resolve().parent / "kontrakt" / "akcje.json"


def listy_akcji() -> dict[str, list[str]]:
    """Listy akcji z kodu w postaci porównywanej z plikiem kontraktu (posortowane, bez powtórzeń)."""
    return {
        "AKCJE": sorted(akcje.AKCJE),
        "AKCJE_ODCZYTU": sorted(akcje.AKCJE_ODCZYTU),
        "AKCJE_JEDNOCZESNE_POJEDYNCZO": sorted(akcje.AKCJE_JEDNOCZESNE_POJEDYNCZO),
        "TYLKO_LOKALNIE": sorted(rejestr.TYLKO_LOKALNIE),
        "Z_SEKRETEM": sorted(rejestr.SEKRETY),
    }


def kontrakt() -> dict[str, list[str]]:
    return json.loads(PLIK_KONTRAKTU.read_text(encoding="utf-8"))


class TestListyAkcji(unittest.TestCase):
    def test_listy_akcji_zgodne_z_kontraktem(self) -> None:
        zamrozone = kontrakt()
        z_kodu = listy_akcji()
        self.assertEqual(sorted(zamrozone), sorted(z_kodu), "zestaw list w pliku kontraktu")
        for nazwa, lista in z_kodu.items():
            with self.subTest(lista=nazwa):
                self.assertEqual(lista, zamrozone[nazwa], f"lista {nazwa} różni się od kontraktu: zmiana wymaga zmiany `kontrakt/akcje.json`")

    def test_akcje_bez_powtorzen(self) -> None:
        self.assertEqual(len(set(akcje.AKCJE)), len(akcje.AKCJE), "powtórzona nazwa akcji")

    def test_listy_specjalne_sa_podzbiorem_akcji(self) -> None:
        wszystkie = set(akcje.AKCJE)
        for nazwa, lista in listy_akcji().items():
            with self.subTest(lista=nazwa):
                self.assertLessEqual(set(lista), wszystkie)

    def test_kazda_akcja_ma_walidator_celu(self) -> None:
        self.assertEqual(sorted(akcje.WALIDATORY_CELU), sorted(akcje.AKCJE))

    def test_akcje_rejestru_sa_w_liscie_akcji(self) -> None:
        self.assertLessEqual(set(rejestr.AKCJE), set(akcje.AKCJE))
        self.assertEqual(sorted(rejestr.AKCJE), sorted((*rejestr.MODULY, *rejestr.AKCJE_WEWNETRZNE)))


if __name__ == "__main__":
    unittest.main()
