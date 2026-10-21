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
        cls.arkusze = {n: skladanie_interfejsu.arkusz_pakietu(INDEX, n) for n in skladanie_interfejsu.PAKIETY_NA_ZADANIE}

    def test_rejestr_pakietow_ma_oczekiwane_pakiety(self) -> None:
        self.assertEqual(sorted(self.pakiety), ["activity-log", "config", "connectivity", "file-editor", "git", "hooki", "login-history", "narzedzia", "obszary", "platforms", "printer", "projects", "repairs", "scanner", "sessions", "shared-files"])

    def test_pakiety_bazowe_sa_w_jednym_rejestrze(self) -> None:
        """Pięć pakietów bazowych jest zawsze; nowe strony dopisują własne pakiety do tego samego rejestru (każdy ma osobny test swojej strony)."""
        self.assertLessEqual({"config", "hooki", "narzedzia", "obszary", "printer"}, set(self.pakiety))

    def test_strona_git_jest_w_pakiecie_a_trasy_w_stronie(self) -> None:
        for fragment in ("function gitListView(", "function gitRepoView(", "function gitGraph(", "function gitRead(", "function gitIntraline("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiety["git"])
        self.assertIn('lazyPackage: "git", loader: "gitListView"', self.strona)
        self.assertIn('lazyPackage: "git", loader: "gitRepoView"', self.strona)
        self.assertNotIn(".git-diff", self.strona)
        self.assertIn(".git-diff", self.arkusze["git"])

    def test_strona_sesje_jest_w_pakiecie_a_trasa_i_odnosniki_w_stronie(self) -> None:
        for fragment in ("function sessionsView(", "function sessionView(", "function sessionsBuild(", "function sessionsEnsure(", "function sessionsBulkActions("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiety["sessions"])
        self.assertIn('lazyPackage: "sessions", loader: "sessionsView"', self.strona)
        self.assertIn('lazyPackage: "sessions", loader: "sessionView"', self.strona)
        self.assertIn("function akcjeHurtoweSesji(", self.strona)
        self.assertIn("function wierszeSesjiClaude(", self.strona)
        self.assertIn(".sessions-fakty", self.arkusze["sessions"])
        self.assertNotIn(".sessions-fakty", self.strona)
        # Odnośniki z obszarów „Sesje Claude” i „Agenci i konta modelu” do nowej strony zostają w programie głównym.
        self.assertIn('adres: "#/sesje"', self.strona)
        self.assertIn('adres: "#/sesje?karta=podagenci"', self.strona)

    def test_karta_drukarki_jest_w_pakiecie_a_trasa_i_temat_w_stronie(self) -> None:
        for fragment in ("function printerView(", "function printerApiClient(", "function printerMarkerLevel(", "backupRestore: (id) =>"):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiety["printer"])
        # Widok z pakietu wskazuje rejestr tras (pakiet i funkcja widoku), a router woła go przez `widokZPakietuNaZadanie`.
        self.assertIn('lazyPackage: "printer", loader: "printerView"', self.strona)
        self.assertIn("widokZPakietuNaZadanie(t, r.loader, r.intro, r.lazyPackage)", self.strona)
        self.assertIn("function printerAddress(", self.strona)
        self.assertNotIn(".printer-tresc", self.strona)
        self.assertIn(".printer-tresc", self.arkusze["printer"])

    def test_arkusze_komponentow_pakietow_sa_poza_strona_glowna(self) -> None:
        """Style komponentów, których moduły są tylko w pakiecie, idą z pakietem (`arkusz` w `GET /api/pakiet`), a strona wstawia je przy jego ładowaniu;
        style komponentów programu głównego i katalogów współdzielonych zostają w stronie."""
        for nazwa, selektor in (("printer", ".printer-tresc"), ("config", ".config-edycja"), ("narzedzia", ".config-releases")):
            with self.subTest(pakiet=nazwa):
                self.assertIn(selektor, self.arkusze[nazwa])
                self.assertNotIn(selektor, self.strona)
                self.assertNotIn("/*", self.arkusze[nazwa])
        # Komponent z modułem w programie głównym (np. ocena kafla obszaru w `*-ladowanie.js`) ma arkusz w stronie, a jego pakiet nie ma arkusza.
        for nazwa, selektor in (("obszary", ".danaco-too"), ("hooki", ".config-hooks")):
            with self.subTest(pakiet=nazwa):
                self.assertEqual(self.arkusze[nazwa], "")
                self.assertIn(selektor, self.strona)
        for selektor in (".blok", ".komunikat", ".tabela"):
            self.assertIn(selektor, self.strona)
        self.assertIn('id = "arkusz-pakietu-" + nazwa', self.strona)
        self.assertIn('wstawArkuszPakietu(nazwa, odp.dane.arkusz)', self.strona)
        with self.assertRaises(KeyError):
            skladanie_interfejsu.arkusz_pakietu(INDEX, "nie-ma")
        self.assertIs(skladanie_interfejsu.arkusz_pakietu(INDEX, "printer"), skladanie_interfejsu.arkusz_pakietu(INDEX, "printer"))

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
        self.assertIn('lazyPackage: "config", loader: "widokZakladkiConfig"', self.strona)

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
