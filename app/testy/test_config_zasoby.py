"""Czyste funkcje edytorów konfiguracji spoza katalogu miejsca: dozwolone ścieżki, treść z okna, kopia próbna z dowiązaniami, wykaz README, podstawa instrukcji."""

import os
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic import config_instrukcje, config_nowe_miejsce, config_polityka, config_proba, config_zakres, config_zapis
from danaco_diagnostic.uwierzytelnianie import BladAkcji


class DozwoloneSciezki(unittest.TestCase):
    def test_instrukcja_tylko_w_katalogu_miejsca_i_jego_json(self) -> None:
        config_zakres.sprawdz_sciezke("instrukcja", "danaco-system-prompt-config/wlasciciel/admin-terminal/instrukcja.md")
        config_zakres.sprawdz_sciezke("instrukcja", "danaco-code-cli-config/danaco-wlasciciel-config/admin-terminal/instrukcja.json")
        for zla in ("danaco-system-prompt-config/wspolne/zasady-danaco-server.md", "danaco-code-cli-config/danaco-wlasciciel-config/admin-terminal/miejsce.json",
                    "danaco-system-prompt-config/wlasciciel/../wspolne/x.md", "/etc/passwd"):
            with self.assertRaises(BladAkcji, msg=zla):
                config_zakres.sprawdz_sciezke("instrukcja", zla)

    def test_blok_zna_jawna_liste_zrodel(self) -> None:
        for dobra in ("danaco-system-prompt-config/wspolne/podstawa-sesji-wlasciciela.md", "danaco-serwer-config/rules/danaco-server.md", "danaco-serwer-config/rules/nexus/serwer.md",
                      "danaco-code-cli-config/managed/danaco-nexus/CLAUDE.md"):
            config_zakres.sprawdz_sciezke("blok", dobra)
        with self.assertRaises(BladAkcji):
            config_zakres.sprawdz_sciezke("blok", "danaco-serwer-config/rules/inny.md")

    def test_polityka_tylko_dla_dwoch_serwerow(self) -> None:
        config_zakres.sprawdz_sciezke("polityka-serwera", "danaco-code-cli-config/managed/danaco-server/managed-settings.json")
        with self.assertRaises(BladAkcji):
            config_zakres.sprawdz_sciezke("polityka-serwera", "danaco-code-cli-config/managed/inny/managed-settings.json")

    def test_nowe_miejsce_dziewiec_plikow_agenci_i_readme(self) -> None:
        for dobra in ("danaco-code-cli-config/danaco-x-config/m/miejsce.json", "danaco-code-cli-config/danaco-x-config/m/polityka.json", "danaco-code-cli-config/danaco-x-config/m/agenci/a.md",
                      "danaco-code-cli-config/danaco-x-config/m/README.md", "danaco-code-cli-config/danaco-x-config/README.md", "danaco-system-prompt-config/x/m/instrukcja.md",
                      "danaco-system-prompt-config/x/README.md"):
            config_zakres.sprawdz_sciezke("nowe-miejsce", dobra)
        with self.assertRaises(BladAkcji):
            config_zakres.sprawdz_sciezke("nowe-miejsce", "danaco-code-cli-config/danaco-x-config/m/inny.json")


class TrescZOkna(unittest.TestCase):
    def test_normalizuje_konce_wierszy_i_pusta_tresc(self) -> None:
        self.assertEqual(config_zakres.sprawdz_tresc("a\r\nb\n\n\n", "T"), "a\nb\n")
        self.assertEqual(config_zakres.sprawdz_tresc("  \n", "T"), "")

    def test_odrzuca_znaki_sterujace_i_nie_tekst(self) -> None:
        for zla in ("a\x00b", "a\x07b", 5, None):
            with self.assertRaises(BladAkcji):
                config_zakres.sprawdz_tresc(zla, "T")


class PodstawaInstrukcji(unittest.TestCase):
    def test_wlasny_plik_zostaje_a_wspolny_jest_zastepowany_wlasnym(self) -> None:
        wlasny = "danaco-system-prompt-config/wlasciciel/admin-terminal/dopisek.md"
        self.assertEqual(config_instrukcje.cel_podstawy("wlasciciel", "admin-terminal", wlasny), wlasny)
        self.assertEqual(config_instrukcje.cel_podstawy("wlasciciel", "admin-terminal", "danaco-system-prompt-config/wspolne/podstawa-sesji-wlasciciela.md"),
                         "danaco-system-prompt-config/wlasciciel/admin-terminal/instrukcja.md")
        self.assertEqual(config_instrukcje.cel_podstawy("wlasciciel", "admin-terminal", ""), "danaco-system-prompt-config/wlasciciel/admin-terminal/instrukcja.md")

    def test_serwer_w_sciezce_bloku_rozwija_sie_dla_obu_serwerow(self) -> None:
        self.assertEqual(config_instrukcje._rozwin("danaco-system-prompt-config/wspolne/zasady-<serwer>.md"),
                         ["danaco-system-prompt-config/wspolne/zasady-danaco-server.md", "danaco-system-prompt-config/wspolne/zasady-danaco-nexus.md"])
        self.assertEqual(config_instrukcje._rozwin("a.md"), ["a.md"])


class WykazReadme(unittest.TestCase):
    def test_wiersz_trafia_na_koniec_tabeli_wykazu(self) -> None:
        tekst = "# X\n\n## Wykaz\n| Plik | Rola |\n|---|---|\n| `a` | b |\n\n## Sprzątanie\nNic.\n"
        wynik = config_nowe_miejsce._dopisz_wiersz(tekst, "| `c` | d |")
        self.assertEqual(wynik.splitlines()[6], "| `c` | d |")
        self.assertIn("## Sprzątanie", wynik)

    def test_brak_tabeli_daje_none(self) -> None:
        self.assertIsNone(config_nowe_miejsce._dopisz_wiersz("# X\n\nBez wykazu.\n", "| `c` | d |"))


class PolaMiejsca(unittest.TestCase):
    def test_dokladna_lista_pol_zagniezdzonych(self) -> None:
        for dobre in ("limity.tury", "limity.podagenci_rownolegle", "izolacja.bwrap", "pamiec.dni", "nazwa", "terytorium.zapis"):
            self.assertFalse(config_zapis.pole_poza_schematem_miejsca(dobre), dobre)
        for zle in ("limity.kroki", "agenci.rownolegle", "izolacja.cos", "uprawnienia.tryb"):
            self.assertTrue(config_zapis.pole_poza_schematem_miejsca(zle), zle)


class Polityka(unittest.TestCase):
    def test_polecenie_hooka_tylko_z_usr_local_sbin(self) -> None:
        self.assertIsNotNone(config_polityka.WZOR_POLECENIA.match("/usr/local/sbin/danaco-sesja-hook SessionStart"))
        for zle in ("/tmp/x", "/usr/local/sbin/x; rm -rf /", "bash -c x", "/usr/local/sbin/../bin/x"):
            self.assertIsNone(config_polityka.WZOR_POLECENIA.match(zle), zle)

    def test_program_z_polecenia(self) -> None:
        self.assertEqual(config_polityka._program("/usr/local/sbin/danaco-praca-hook prompt"), "danaco-praca-hook")


class KopiaProbna(unittest.TestCase):
    def test_zapis_przez_dowiazany_katalog_nie_dotyka_prawdziwego_repozytorium(self) -> None:
        with tempfile.TemporaryDirectory() as t:
            korzen, kopia = Path(t) / "repo", Path(t) / "kopia"
            (korzen / "a" / "b").mkdir(parents=True)
            (korzen / "a" / "b" / "plik.md").write_text("stare", encoding="utf-8")
            (korzen / "a" / "inny.md").write_text("inny", encoding="utf-8")
            kopia.mkdir()
            (kopia / "a").symlink_to(korzen / "a")
            config_proba.zapisz_w_kopii(kopia, korzen, "a/b/plik.md", "nowe")
            self.assertEqual((korzen / "a" / "b" / "plik.md").read_text(encoding="utf-8"), "stare")
            self.assertEqual((kopia / "a" / "b" / "plik.md").read_text(encoding="utf-8"), "nowe")
            self.assertEqual((kopia / "a" / "inny.md").read_text(encoding="utf-8"), "inny")
            self.assertFalse((kopia / "a").is_symlink())

    def test_zapis_zamiast_dowiazania_do_pliku_i_odmowa_wyjscia_poza_repozytorium(self) -> None:
        with tempfile.TemporaryDirectory() as t:
            korzen, kopia = Path(t) / "repo", Path(t) / "kopia"
            korzen.mkdir()
            kopia.mkdir()
            (korzen / "cel.md").write_text("cel", encoding="utf-8")
            os.symlink(korzen / "cel.md", kopia / "wskaznik.md")
            config_proba.zapisz_w_kopii(kopia, korzen, "wskaznik.md", "kandydat")
            self.assertFalse((kopia / "wskaznik.md").is_symlink())
            self.assertEqual((korzen / "cel.md").read_text(encoding="utf-8"), "cel")
            with self.assertRaises(BladAkcji):
                config_proba.zapisz_w_kopii(kopia, korzen, "../poza.md", "x")


if __name__ == "__main__":
    unittest.main()
