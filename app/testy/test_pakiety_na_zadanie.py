import re
import unittest
from pathlib import Path

from danaco_diagnostic import skladanie_interfejsu

INDEX = Path(__file__).resolve().parents[1] / "szablon" / "index.html"


class PakietyNaZadanie(unittest.TestCase):
    """Jeden mechanizm pakietów na żądanie (`GET /api/pakiet`): widoki Danaco Config i narzędzi leżą poza stroną główną, żeby strona mieściła
    się w budżecie bajtów, a każdy moduł ma dokładnie jedną kopię (jeden stan)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.strona = skladanie_interfejsu.zloz_szablon(INDEX)
        cls.pakiety = {n: skladanie_interfejsu.zloz_pakiet(INDEX, n) for n in skladanie_interfejsu.PAKIETY_NA_ZADANIE}

    def test_sa_dokladnie_cztery_pakiety_w_jednym_rejestrze(self) -> None:
        self.assertEqual(sorted(self.pakiety), ["config", "hooki", "narzedzia", "obszary"])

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
        """Ta sama nazwa funkcji w programie głównym i w pakiecie (dziś `kluczSzkicu` i `zapiszSzkic` w `edytor.js` oraz `config-code-cli.js`) jest
        nieszkodliwa tylko do chwili, gdy pakiet zaimportuje ją z programu; test pada, dopóki W07 nie zmieni nazw w `config-code-cli.js`."""
        nazwy: dict[str, int] = {}
        for tekst in (self.strona, *self.pakiety.values()):
            for nazwa in set(re.findall(r"^(?:async )?function ([A-Za-z_$][\w$]*)\(", tekst, re.M)):
                nazwy[nazwa] = nazwy.get(nazwa, 0) + 1
        powtorzone = sorted(n for n, ile in nazwy.items() if ile > 1)
        self.assertEqual(powtorzone, [])

    def test_deklaracje_najwyzszego_poziomu_sa_unikalne_w_kazdym_pakiecie(self) -> None:
        """Dwa komponenty jednego pakietu z tą samą stałą (np. `const SERWER_ZAPISU`) dają w przeglądarce SyntaxError całego pakietu,
        a widoki z niego („Nie udało się uruchomić widoku”) nie działają — taki błąd wyszedł na stagingu, więc test pilnuje go wprost."""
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

    def test_nazwa_importowana_z_programu_nie_jest_deklarowana_w_pakiecie(self) -> None:
        """Pakiet dostaje nazwy z programu głównego przez `const { … } = S;`; gdyby którąś z nich deklarował też sam (druga funkcja albo stała
        o tej nazwie w module pakietu), przeglądarka odrzuciłaby cały pakiet (SyntaxError) i żaden jego widok by nie wstał."""
        deklaracje = re.compile(r"^(?:async\s+)?(?:function\*?|const|let|var|class)\s+([A-Za-z_$][\w$]*)", re.M)
        for nazwa, pakiet in self.pakiety.items():
            with self.subTest(pakiet=nazwa):
                przypisanie = re.search(r"^const \{ ([^}]*) \} = S;$", pakiet, re.M)
                importowane = {n.strip() for n in przypisanie.group(1).split(",")} if przypisanie else set()
                self.assertEqual(sorted(importowane & set(deklaracje.findall(pakiet))), [])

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
        self.assertIn("Zapisz i wdróż na wszystkich serwerach", self.pakiety["config"])


if __name__ == "__main__":
    unittest.main()
