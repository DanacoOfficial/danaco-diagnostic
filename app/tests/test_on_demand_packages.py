# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import re
import unittest
from pathlib import Path

from danaco_diagnostic import interface_assembly

INDEX = Path(__file__).resolve().parents[1] / "template" / "index.html"


class PakietyNaZadanie(unittest.TestCase):
    """Pakiety na żądanie: jeden mechanizm pakietów (`GET /api/pakiet`), Danaco Config poza stroną główną, jedna kopia każdego modułu."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.strona = interface_assembly.zloz_szablon(INDEX)
        cls.pakiety = {n: interface_assembly.zloz_pakiet(INDEX, n) for n in interface_assembly.PAKIETY_NA_ZADANIE}
        cls.arkusze = {n: interface_assembly.arkusz_pakietu(INDEX, n) for n in interface_assembly.PAKIETY_NA_ZADANIE}

    def test_rejestr_pakietow_ma_oczekiwane_pakiety(self) -> None:
        self.assertEqual(sorted(self.pakiety), ["activity-log", "backup-restore", "cloud", "config", "connectivity", "examples", "file-editor", "files", "git", "hooki", "konfiguracja", "login-history", "narzedzia", "obszary", "platforms", "poczta", "preview-browser", "printer", "profile", "projects", "repairs", "sales", "scanner", "server-add", "sessions", "shared-files", "szczegoly", "terminal"])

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
        self.assertIn(".sessions-tresc", self.arkusze["sessions"])
        self.assertNotIn(".sessions-tresc", self.strona)
        # Odnośniki z obszarów „Sesje Claude” (link „Sesje obu serwerów”) i „Agenci i konta modelu” do nowej strony są w pakiecie „obszary”.
        self.assertIn('"Sesje obu serwerów", "#/sesje"', self.pakiety["obszary"])
        # Obszar „Agenci i konta modelu” jest w pakiecie „obszary” (razem z odnośnikiem do podagentów).
        self.assertIn('"#/sesje?karta=podagenci"', self.pakiety["obszary"])

    def test_samouczek_terminala_jest_w_pakiecie_a_sesje_terminala_w_stronie(self) -> None:
        """Widok terminala z samouczkiem poleceń idzie z pakietem „terminal”; w stronie zostają sesje terminala (xterm) i cytowanie poleceń."""
        self.assertIn("function widokTerminal(", self.pakiety["terminal"])
        self.assertNotIn("function widokTerminal(", self.strona)
        for fragment in ("function terminalCytuj(", "function terminalNowy(", "function zamontujTerminal("):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.strona)
                self.assertNotIn(fragment, self.pakiety["terminal"])

    def test_strony_szczegolow_i_dzialania_pulpitu_sa_w_pakiecie_a_pomoce_w_stronie_glownej(self) -> None:
        """Opisy rodzajów stron szczegółów, dane panelu i działania zbiorcze Pulpitu są w pakiecie „szczegoly”; pomoce wspólne, wejścia widoków i panel-zastępnik zostają w programie głównym."""
        for fragment in ("function szczegolProces(", "function szczegolyDanePanelu(", "function szczegolyAlarm(", "function pulpitAkcjaWycisz(", "function pulpitAkcjaZatwierdz("):
            self.assertIn(fragment, self.pakiety["szczegoly"], fragment)
            self.assertNotIn(fragment, self.strona, fragment)
        for fragment in ("function szkieletSzczegolow(", "function faktySzczegolow(", "function danePanelu(", "function widokProces(", "function widokPulpit("):
            self.assertIn(fragment, self.strona, fragment)
            self.assertNotIn(fragment, self.pakiety["szczegoly"], fragment)

    def test_widok_przykladowy_klockow_jest_w_pakiecie_a_klocki_w_stronie(self) -> None:
        """Klocki widoków są w programie głównym, a widok przykładowy tylko w pakiecie „examples” razem ze swoim arkuszem."""
        self.assertIn("function viewExamplesView(", self.pakiety["examples"])
        self.assertNotIn("function viewExamplesView(", self.strona)
        self.assertIn("function resourceView(", self.strona)
        self.assertNotIn("function resourceView(", self.pakiety["examples"])
        self.assertIn(".view-examples-grid", self.arkusze["examples"])
        self.assertNotIn(".view-examples-grid", self.strona)
        self.assertIn(".resource-state-skeleton", self.strona)

    def test_widoki_poczty_i_repozytorium_konfiguracji_sa_w_pakietach_a_nie_w_stronie_glownej(self) -> None:
        """Widoki dostępne tylko z połączeniem (Poczta, Repozytorium konfiguracji) idą z pakietem; w stronie zostają adresy, przycisk „Kopiuj” i wpisy rejestru tras."""
        for pakiet, fragmenty in (("poczta", ("function widokPoczta(", "function widokKontaPoczty(", "function widokDomenyPoczty(", "function widokSkrzynki(", "function mailPasswordSection(", "function mailAccountsTab(", "function mailMailboxPage(")),
                                  ("konfiguracja", ("function widokKonfiguracji(", "function drzewoPlikow(", "function panelPliku(", "function historiaRepozytorium(", "function widokWdrozen("))):
            for fragment in fragmenty:
                with self.subTest(pakiet=pakiet, fragment=fragment):
                    self.assertNotIn(fragment, self.strona)
                    self.assertIn(fragment, self.pakiety[pakiet])
        for fragment in ("function adresPoczty(", "function przyciskKopiuj(", 'mail: ["poczta", "widokPoczta"]', '"config-repository": ["konfiguracja", "widokKonfiguracji"]'):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.strona)
        self.assertIn(".mail-message-frame", self.arkusze["poczta"])
        self.assertNotIn(".mail-message-frame", self.strona)
        # Widoki Poczty składają się na wspólnych klockach, które zostają w programie głównym (pakiet ich nie powiela).
        for klocek in ("function dataTable(", "function filterList(", "function formView(", "function confirmAction(", "function detailPanel(", "function resourceView("):
            with self.subTest(klocek=klocek):
                self.assertIn(klocek, self.strona)
                self.assertNotIn(klocek, self.pakiety["poczta"])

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

    def test_widok_eksploratora_jest_w_pakiecie_a_zadania_do_uslugi_w_stronie(self) -> None:
        """Widok katalogu (table, filtry, panel Właściwości, okna potwierdzeń) idzie z pakietem „files”; w stronie zostają żądania do usługi, lista katalogu i szkielet widoku."""
        for fragment in ("function filesView(", "function filesPropertiesPanel(", "function filesTrash(", "function filesOperationConfirm(", "function filesUpload("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiety["files"])
        for fragment in ("function zapytaniePlikow(", "function pobierzListe(", "function odswiezListe(", "function widokPliki(", "function przewinDoWskazanegoPliku(", "function otworzUprawnienia("):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.strona)
                self.assertNotIn(fragment, self.pakiety["files"])
        self.assertIn('widokZPakietuNaZadanie(t, "filesView"', self.strona)
        self.assertRegex(self.pakiety["files"], r"return \{[^}]*filesView[^}]*\};")

    def test_arkusze_komponentow_pakietow_sa_poza_strona_glowna(self) -> None:
        """Style komponentów, których moduły są tylko w pakiecie, idą z pakietem (`arkusz` w `GET /api/pakiet`), a strona wstawia je przy jego ładowaniu;
        style komponentów programu głównego i katalogów współdzielonych zostają w stronie."""
        for nazwa, selektor in (("printer", ".printer-tresc"), ("config", ".config-editing"), ("narzedzia", ".config-releases")):
            with self.subTest(pakiet=nazwa):
                self.assertIn(selektor, self.arkusze[nazwa])
                self.assertNotIn(selektor, self.strona)
                self.assertNotIn("/*", self.arkusze[nazwa])
        # Komponent z modułem w programie głównym (np. ocena kafla obszaru w `*-ladowanie.js`) ma arkusz w stronie, a jego pakiet nie ma jego arkusza;
        # kolejka napraw (`repair-queue`) ma moduły tylko w pakiecie „obszary”, więc jej arkusz idzie z pakietem.
        for nazwa, selektor in (("obszary", ".danaco-too"), ("hooki", ".config-hooks")):
            with self.subTest(pakiet=nazwa):
                self.assertNotIn(selektor, self.arkusze[nazwa])
                self.assertIn(selektor, self.strona)
        self.assertEqual(self.arkusze["hooki"], "")
        self.assertIn(".repair-queue-", self.arkusze["obszary"])
        self.assertNotIn(".repair-queue-", self.strona)
        for selektor in (".block", ".message", ".table"):
            self.assertIn(selektor, self.strona)
        self.assertIn('id = "arkusz-pakietu-" + nazwa', self.strona)
        self.assertIn('wstawArkuszPakietu(nazwa, odp.dane.arkusz)', self.strona)
        with self.assertRaises(KeyError):
            interface_assembly.arkusz_pakietu(INDEX, "nie-ma")
        self.assertIs(interface_assembly.arkusz_pakietu(INDEX, "printer"), interface_assembly.arkusz_pakietu(INDEX, "printer"))

    def test_widoki_danaco_too_i_centrum_napraw_sa_w_pakiecie_a_ocena_kafla_w_stronie(self) -> None:
        for fragment in ("function trescDanacoToo(", "function trescCentrumNapraw(", "function trescPolaczenia(", "function trescUwierzytelnienia(", "function trescAutomatyzacje("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiety["obszary"])
        for fragment in ("function ocenaObszaruDanacoToo(", "function ocenaObszaruCentrumNapraw(", "function propozycjeNapraw(", "function ocenaObszaruPolaczenia(", "function testujPolaczenia(", "function ocenaObszaruUwierzytelnienia(", "function ocenaObszaruAutomatyzacje("):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.strona)
        self.assertFalse(hasattr(interface_assembly, "PAKIET_HOOKOW"))

    def test_widoki_zapory_kont_i_agentow_sa_w_pakiecie_a_ocena_kafla_w_stronie(self) -> None:
        """Zapora, konta oraz agenci i konta modelu (widoki z odczytem z usługi) idą z pakietem „obszary”; w stronie zostaje odczyt, ocena kafla i ładowanie."""
        for fragment in ("function trescZapora(", "function trescKonta(", "function trescAgenci("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiety["obszary"])
        for fragment in ("function ocenaObszaruZapora(", "function daneZapory(", "function ocenaObszaruKonta(", "function daneKont(", "function ocenaObszaruAgenci(", "function daneAgentow(",
                         "function trescZaporaLadowanie(", "function trescKontaLadowanie(", "function trescAgenciLadowanie("):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.strona)
        for odczyt in ('ODCZYTY_OBSZAROW.zapora = "zapora"', 'ODCZYTY_OBSZAROW.konta = "konta"', "ODCZYTY_OBSZAROW.agenci = ODCZYT_AGENTOW"):
            self.assertIn(odczyt, self.strona)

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
        a widoki z niego („Nie udało się uruchomić widoku”) nie działają — wykryła to próba na serwerze testowym."""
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
        # Zapis formularza miejsca łączy się z wdrożeniem na drugim serwerze przez adapter potwierdzeń (`kontekstyDalej` w programie głównym), a nie przez osobny przycisk.
        self.assertIn("function kontekstyDalej(", self.strona)
        self.assertIn("wykonajCzynnosc", self.pakiety["config"])


if __name__ == "__main__":
    unittest.main()
