"""Układ kont (`danaco-users-config/<konto>-config`): indeks miejsc, ścieżki, rozbiór plików historii, rejestr i dozwolone ścieżki zakresu."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from danaco_diagnostic import config_git, config_rejestr, config_zakres
from danaco_diagnostic.uwierzytelnianie import BladAkcji


class UkladKont(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.korzen = Path(self._tmp.name)
        konto = self.korzen / "danaco-users-config" / "danaco-lynx-agent-config"
        konto.mkdir(parents=True)
        (konto / "profile.json").write_text(json.dumps({"nazwa": "Lynx", "miejsce": "lynx/ai", "konto": "danaco-lynx-agent"}), encoding="utf-8")
        zly = self.korzen / "danaco-users-config" / "danaco-inny-config"
        zly.mkdir()
        (zly / "profile.json").write_text(json.dumps({"miejsce": "x/y", "konto": "danaco-ktos"}), encoding="utf-8")
        for zastosowanie, ident in (("agent", "nexus/agent"), ("tlumacz", "nexus/tlumacz")):
            kat = self.korzen / "danaco-users-config" / "danaco-nexus-agent-config" / zastosowanie
            kat.mkdir(parents=True)
            (kat / "profile.json").write_text(json.dumps({"miejsce": ident, "konto": "danaco-nexus-agent"}), encoding="utf-8")
        (self.korzen / "danaco-users-config" / "danaco-nexus-agent-config" / "sources").mkdir()
        projekt = self.korzen / "danaco-code-cli-config" / "danaco-pilot-config" / "hub"
        projekt.mkdir(parents=True)
        (projekt / "profile.json").write_text(json.dumps({"nazwa": "Hub", "konto": "danaco-harvey-agent"}), encoding="utf-8")
        # Projekt z przedrostkiem `danaco-` w nazwie: katalog `danaco-official-config`, identyfikator `danaco-official/<miejsce>` (nie `official/<miejsce>`).
        oficjalny = self.korzen / "danaco-code-cli-config" / "danaco-official-config" / "admin-aplikacja"
        oficjalny.mkdir(parents=True)
        (oficjalny / "profile.json").write_text(json.dumps({"nazwa": "Sesja z aplikacji", "konto": "admin"}), encoding="utf-8")
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen, repozytorium=self.korzen / "danaco-code-cli-config"))
        config_git.odswiez_konta(self.korzen)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_indeks_tylko_gdy_konto_jest_nazwa_katalogu(self) -> None:
        self.assertEqual(config_git.odswiez_konta(self.korzen), {"lynx/ai": "danaco-lynx-agent-config", "nexus/agent": "danaco-nexus-agent-config/agent",
                                                                  "nexus/tlumacz": "danaco-nexus-agent-config/tlumacz"})

    def test_sciezki_i_rozbior(self) -> None:
        self.assertEqual(config_git.katalog_miejsca_wzgledny("lynx", "ai", config_git.UKLAD_NOWY), "danaco-users-config/danaco-lynx-agent-config")
        self.assertEqual(config_git.katalog_miejsca_wzgledny("nexus", "agent", config_git.UKLAD_NOWY), "danaco-users-config/danaco-nexus-agent-config/agent")
        self.assertEqual(config_git.katalog_miejsca_wzgledny("pilot", "hub", config_git.UKLAD_NOWY), "danaco-code-cli-config/danaco-pilot-config/hub")
        self.assertEqual(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-nexus-agent-config/tlumacz/zmienne.json"), ("nexus", "tlumacz", config_git.UKLAD_NOWY, "zmienne.json"))
        self.assertEqual(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-lynx-agent-config/zmienne.json"), ("lynx", "ai", config_git.UKLAD_NOWY, "zmienne.json"))
        self.assertIsNone(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-inny-config/zmienne.json"))
        self.assertEqual(config_rejestr.katalog_miejsca_w_ukladzie(self.u, "lynx", "ai", config_git.UKLAD_NOWY), self.korzen / "danaco-users-config" / "danaco-lynx-agent-config")

    def test_sciezki_plikow_i_zrodel_konta(self) -> None:
        self.assertEqual(config_zakres.sciezka_miejsca("lynx", "ai", "instrukcja.json"), "danaco-users-config/danaco-lynx-agent-config/instrukcja.json")
        self.assertEqual(config_zakres.sciezka_miejsca("nexus", "agent", "instrukcja.json"), "danaco-users-config/danaco-nexus-agent-config/agent/instrukcja.json")
        config_zakres.sprawdz_sciezke("mcp", "danaco-users-config/danaco-nexus-agent-config/agent/narzedzia.json")
        config_zakres.sprawdz_sciezke("mcp", "danaco-users-config/danaco-nexus-agent-config/agent/sources/danaco-mcp-programs-config/servers.tsv")
        self.assertEqual(config_zakres.zrodlo_miejsca("lynx", "ai", "danaco-system-prompt-config/lynx/ai/instrukcja.md"),
                         "danaco-users-config/danaco-lynx-agent-config/sources/danaco-system-prompt-config/lynx/ai/instrukcja.md")
        self.assertEqual(config_zakres.zrodlo_miejsca("nexus", "agent", "danaco-system-prompt-config/x.md"),
                         "danaco-users-config/danaco-nexus-agent-config/agent/sources/danaco-system-prompt-config/x.md")
        self.assertEqual(config_zakres.zrodlo_miejsca("pilot", "hub", "danaco-system-prompt-config/x.md"), "danaco-system-prompt-config/x.md")
        config_zakres.sprawdz_sciezke("instrukcja", "danaco-users-config/danaco-lynx-agent-config/sources/danaco-system-prompt-config/lynx/ai/instrukcja.md")
        # Kopie w źródłach konta są dozwolone przy każdym rodzaju zmiany (panel dopisuje brakujące), inne pliki konta — nie.
        config_zakres.sprawdz_sciezke("instrukcja", "danaco-users-config/danaco-lynx-agent-config/sources/danaco-code-cli-config/skills/x/SKILL.md")
        for rodzaj, sciezka in (("instrukcja", "danaco-users-config/danaco-lynx-agent-config/inny.json"), ("mcp", "danaco-users-config/danaco-lynx-agent-config/sources/../x")):
            with self.assertRaises(BladAkcji, msg=sciezka) as blad:
                config_zakres.sprawdz_sciezke(rodzaj, sciezka)
            self.assertEqual(blad.exception.kod, "cel-niedozwolony")

    def test_pliki_zrodel_konta_w_zapisie_i_cofaniu(self) -> None:
        self.assertTrue(config_git.plik_dozwolony(config_git.UKLAD_NOWY, "sources/danaco-code-cli-config/skills/x/SKILL.md"))
        self.assertFalse(config_git.plik_dozwolony(config_git.UKLAD_NOWY, "sources/../profile.json"))
        self.assertFalse(config_git.plik_dozwolony(config_git.UKLAD_DAWNY, "sources/x"))
        self.assertTrue(config_git.usuwalny_przy_cofnieciu(config_git.UKLAD_NOWY, "sources/a/b.md"))
        self.assertFalse(config_git.usuwalny_przy_cofnieciu(config_git.UKLAD_NOWY, "profile.json"))

    def test_miejsca_nowego_ukladu_maja_identyfikatory_rejestru(self) -> None:
        """A05-01: układ projektów i układ kont w jednej liście; projekt `danaco-official` nie traci przedrostka, a konto ma pierwszeństwo przed katalogiem projektu."""
        katalogi = config_rejestr.katalogi_miejsc_nowego_ukladu(self.u)
        self.assertEqual(sorted(katalogi), ["danaco-official/admin-aplikacja", "lynx/ai", "nexus/agent", "nexus/tlumacz", "pilot/hub"])
        self.assertEqual(katalogi["danaco-official/admin-aplikacja"], (self.korzen / "danaco-code-cli-config" / "danaco-official-config" / "admin-aplikacja", None))
        self.assertEqual(katalogi["nexus/agent"][1], "danaco-nexus-agent-config/agent")
        miejsca = config_zakres.miejsca_nowego_ukladu(self.u)
        self.assertEqual(sorted(miejsca), sorted(katalogi))
        self.assertEqual(miejsca["danaco-official/admin-aplikacja"]["profile.json"]["nazwa"], "Sesja z aplikacji")
        self.assertNotIn("official/admin-aplikacja", miejsca)
        self.assertEqual(sorted(config_rejestr.wczytaj_rejestr(self.u).miejsca), sorted(katalogi))

    def test_zakres_dopuszcza_pliki_konta(self) -> None:
        config_zakres.sprawdz_sciezke("mcp", "danaco-users-config/danaco-lynx-agent-config/narzedzia.json")
        config_zakres.sprawdz_sciezke("mcp", "danaco-code-cli-config/danaco-pilot-config/hub/narzedzia.json")


if __name__ == "__main__":
    unittest.main()
