import re
import unittest
from pathlib import Path

from danaco_diagnostic import skladanie_interfejsu

INDEX = Path(__file__).resolve().parents[1] / "szablon" / "index.html"


class PakietyNaZadanie(unittest.TestCase):
    """F-B6: jeden mechanizm pakietów (`GET /api/pakiet`), Danaco Config poza stroną główną, jedna kopia każdego modułu."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.strona = skladanie_interfejsu.zloz_szablon(INDEX)
        cls.pakiety = {n: skladanie_interfejsu.zloz_pakiet(INDEX, n) for n in skladanie_interfejsu.PAKIETY_NA_ZADANIE}

    def test_sa_dokladnie_piec_pakietow_w_jednym_rejestrze(self) -> None:
        self.assertEqual(sorted(self.pakiety), ["config", "hooki", "narzedzia", "obszary", "printer"])

    def test_karta_drukarki_jest_w_pakiecie_a_trasa_i_temat_w_stronie(self) -> None:
        for fragment in ("function printerView(", "function printerApiClient(", "function printerMarkerLevel(", '"printer.backup.restore"'):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiety["printer"])
        self.assertIn('widokZPakietuNaZadanie(t, "printerView"', self.strona)
        self.assertIn("function printerAddress(", self.strona)
        self.assertIn(".printer-karta", self.strona)

    def test_widoki_danaco_too_i_centrum_napraw_sa_w_pakiecie_a_ocena_kafla_w_stronie(self) -> None:
        for fragment in ("function trescDanacoToo(", "function trescCentrumNapraw(", "function trescPolaczenia(", "function trescUwierzytelnienia(", "function trescAutomatyzacje("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiety["obszary"])
        for fragment in ("function ocenaObszaruDanacoToo(", "function ocenaObszaruCentrumNapraw(", "function propozycjeNapraw(", "function ocenaObszaruPolaczenia(", "function testujPolaczenia(", "function ocenaObszaruUwierzytelnienia(", "function ocenaObszaruAutomatyzacje("):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.strona)
        self.assertFalse(hasattr(skladanie_interfejsu, "PAKIET_HOOKOW"))

    def test_kod_danaco_config_jest_w_pakiecie_a_nie_w_stronie_glownej(self) -> None:
        for fragment in ("function widokMiejscaConfig", "function widokEdycjiConfig", "function widokZakladkiConfig", "function trescUruchomien"):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiety["config"])
        self.assertIn("widokZPakietuNaZadanie(t, \"widokZakladkiConfig\"", self.strona)

    def test_kazda_funkcja_najwyzszego_poziomu_ma_jedna_kopie_w_programie_i_pakietach(self) -> None:
        nazwy: dict[str, int] = {}
        for tekst in (self.strona, *self.pakiety.values()):
            for nazwa in set(re.findall(r"^(?:async )?function ([A-Za-z_$][\w$]*)\(", tekst, re.M)):
                nazwy[nazwa] = nazwy.get(nazwa, 0) + 1
        powtorzone = sorted(n for n, ile in nazwy.items() if ile > 1)
        self.assertEqual(powtorzone, [])

    def test_deklaracje_najwyzszego_poziomu_sa_unikalne_w_kazdym_pakiecie(self) -> None:
        """Dwa komponenty jednego pakietu z tą samą stałą (np. `const SERWER_ZAPISU`) dają w przeglądarce SyntaxError całego pakietu,
        a widoki z niego („Nie udało się uruchomić widoku”) nie działają — wykrył to staging (U-B5)."""
        deklaracje = re.compile(r"^(?:async\s+)?(?:function\*?|const|let|var|class)\s+([A-Za-z_$][\w$]*)", re.M)
        for nazwa, pakiet in self.pakiety.items():
            with self.subTest(pakiet=nazwa):
                wszystkie = deklaracje.findall(pakiet)
                self.assertEqual(sorted({n for n in wszystkie if wszystkie.count(n) > 1}), [])

    def test_kazda_deklaracja_najwyzszego_poziomu_jest_jedna_w_swoim_zakresie(self) -> None:
        # Pakiet to jedna funkcja: dwie stałe o tej samej nazwie z dwóch komponentów dają SyntaxError i cały pakiet (np. Wydania, Zlecenia) nie startuje.
        for nazwa, tekst in (("strona", self.strona), *self.pakiety.items()):
            with self.subTest(zakres=nazwa):
                deklaracje = re.findall(r"^(?:const|let|var|class|(?:async )?function\*?) +([A-Za-z_$][\w$]*)", tekst, re.M)
                self.assertEqual(sorted({n for n in deklaracje if deklaracje.count(n) > 1}), [])

    def test_pakiety_nie_maja_importow_ani_zakazanych_konstrukcji(self) -> None:
        for nazwa, pakiet in self.pakiety.items():
            with self.subTest(pakiet=nazwa):
                self.assertTrue(pakiet.startswith(f'(globalThis.DanacoPakiety = globalThis.DanacoPakiety || {{}})["{nazwa}"] = function (S) {{'))
                self.assertNotRegex(pakiet, r"(?m)^(?:import|export) ")
                for zakazane in ("eval(", "new Function", "!important", 'createElement("style")'):
                    self.assertNotIn(zakazane, pakiet)

    def test_strona_glowna_miesci_sie_w_budzecie_bajtow_planu(self) -> None:
        # Strona żywa = szablon + zasoby i stan (na produkcji ok. 220 KB, pomiar 14.10: 2 039 171 B przy szablonie 1 818 836 B); cel planu < 2 000 000 B.
        self.assertLess(len(self.strona.encode("utf-8")) + 230_000, 2_000_000)

    def test_wyszukiwarka_i_laczenie_zapisu_z_wdrozeniem_sa_w_stronie(self) -> None:
        for fragment in ("function indeksSzukania", "function szukaj(", 'id="przycisk-szukaj"', 'id="okno-szukaj"', "laczDalej"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.strona)
        self.assertIn("Zapisz i wdróż na oba", self.pakiety["config"])


if __name__ == "__main__":
    unittest.main()
