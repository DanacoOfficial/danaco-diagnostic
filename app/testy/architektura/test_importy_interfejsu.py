"""Importy interfejsu (projekt architektury D.2): moduły wspólne bez wiedzy o komponentach, podstawa niezależna od domen, szkielet niezależny od komponentów domenowych,
a komponenty domenowe niezależne od siebie. Obecny stan jest zamrożony w `importy-interfejsu.json` (zapadka): nowy import wymaga świadomego wpisu w tym pliku,
a import, który zniknął, usunięcia wpisu — lista może tylko maleć. Graf importów liczy `narzedzia/interfejs/readme_komponentow.py` z modułów ES szablonu i pola `grupa`
manifestu; po świadomej zmianie nowy plik daje `python3 narzedzia/interfejs/readme_komponentow.py --importy > app/testy/architektura/importy-interfejsu.json`."""

import importlib.util
import json
import unittest
from pathlib import Path

REPOZYTORIUM = Path(__file__).resolve().parents[3]
KATALOG_SZABLONU = REPOZYTORIUM / "app" / "szablon"
PLIK_ZAMROZONY = Path(__file__).resolve().parent / "importy-interfejsu.json"
PLIK_GENERATORA = REPOZYTORIUM / "narzedzia" / "interfejs" / "readme_komponentow.py"
SEKCJE = ("wspolne_do_komponentow", "podstawa_do_wspolnych", "szkielet_do_domen", "miedzy_domenami")


def wczytaj_generator():
    specyfikacja = importlib.util.spec_from_file_location("readme_komponentow", PLIK_GENERATORA)
    modul = importlib.util.module_from_spec(specyfikacja)
    specyfikacja.loader.exec_module(modul)
    return modul


def pary(sekcja: dict[str, list[str]]) -> set[tuple[str, str]]:
    return {(zrodlo, cel) for zrodlo, cele in sekcja.items() for cel in cele}


class TestImportowInterfejsu(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.generator = wczytaj_generator()
        cls.zamrozone = json.loads(PLIK_ZAMROZONY.read_text(encoding="utf-8"))
        cls.aktualne = cls.generator.importy_interfejsu(KATALOG_SZABLONU)

    def test_plik_zamrozony_ma_znane_sekcje_posortowane_listy_i_opis(self) -> None:
        self.assertEqual(list(self.zamrozone), ["opis", *SEKCJE])
        for sekcja in SEKCJE:
            with self.subTest(sekcja=sekcja):
                self.assertEqual(list(self.zamrozone[sekcja]), sorted(self.zamrozone[sekcja]))
                for zrodlo, cele in self.zamrozone[sekcja].items():
                    self.assertEqual(cele, sorted(set(cele)), f"{zrodlo}: lista celów ma być posortowana i bez powtórzeń")
                    self.assertTrue(cele, f"{zrodlo}: pusta lista celów (usuń wpis)")

    def test_moduly_wspolne_podstawy_nie_importuja_komponentow(self) -> None:
        for modul in self.generator.MODULY_WSPOLNE_PODSTAWY:
            with self.subTest(modul=modul):
                self.assertTrue((KATALOG_SZABLONU / modul).is_file())
                self.assertNotIn(modul, self.aktualne["wspolne_do_komponentow"], "moduł podstawy wspólnej nie może importować komponentów (rejestry i wywołania zwrotne ustawia uruchomienie.js)")
                self.assertNotIn(modul, self.zamrozone["wspolne_do_komponentow"])

    def test_podstawa_nie_importuje_komponentow_spoza_podstawy(self) -> None:
        rozwiazany = self.generator.manifest_interfejsu.rozwiaz(KATALOG_SZABLONU)
        katalogi = self.generator.katalogi_komponentow(KATALOG_SZABLONU, rozwiazany)
        graf = self.generator.zbuduj_graf(KATALOG_SZABLONU)
        grupa = rozwiazany.manifest.grupa
        naruszenia = sorted(f"{z} → {c}" for z, cele in self.generator.importy_miedzy_komponentami(graf, katalogi).items() if grupa[z] == "podstawa" for c in cele if grupa[c] != "podstawa")
        self.assertEqual(naruszenia, [], "komponent z grupy podstawa importuje komponent innej grupy")

    def sprawdz_sekcje(self, sekcja: str, wyjasnienie: str) -> None:
        zamrozone, aktualne = pary(self.zamrozone[sekcja]), pary(self.aktualne[sekcja])
        nowe = sorted(f"{z} → {c}" for z, c in aktualne - zamrozone)
        zniknely = sorted(f"{z} → {c}" for z, c in zamrozone - aktualne)
        self.assertEqual(nowe, [], f"Nowe importy w sekcji „{sekcja}” ({wyjasnienie}): rozwiąż rejestrem albo wywołaniem zwrotnym, a gdy import jest uzasadniony, dopisz go świadomie do importy-interfejsu.json.")
        self.assertEqual(zniknely, [], f"Importy z sekcji „{sekcja}” już nie istnieją: usuń je z importy-interfejsu.json (zapadka ma tylko się zaciskać).")

    def test_wspolne_importujace_komponenty_nie_przybywaja(self) -> None:
        self.sprawdz_sekcje("wspolne_do_komponentow", "moduł wspólny importuje komponent")

    def test_podstawa_importujaca_moduly_wspolne_spoza_podstawy_nie_przybywa(self) -> None:
        self.sprawdz_sekcje("podstawa_do_wspolnych", "komponent podstawy importuje moduł wspólny kompozycji strony")

    def test_szkielet_importujacy_komponenty_domenowe_nie_przybywa(self) -> None:
        self.sprawdz_sekcje("szkielet_do_domen", "komponent szkieletu importuje komponent domenowy")

    def test_komponenty_domenowe_importujace_inne_grupy_domenowe_nie_przybywaja(self) -> None:
        self.sprawdz_sekcje("miedzy_domenami", "komponent domenowy importuje komponent innej grupy domenowej")

    def test_plik_ma_opis_z_generatora_i_ksztalt_wyniku_polecenia_importy(self) -> None:
        """Opis i układ pliku pochodzą z generatora, więc `--importy > importy-interfejsu.json` daje plik w tym samym kształcie co zatwierdzony."""
        self.assertEqual(self.zamrozone["opis"], self.aktualne["opis"])
        self.assertEqual(PLIK_ZAMROZONY.read_text(encoding="utf-8"), json.dumps(self.zamrozone, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    unittest.main()
