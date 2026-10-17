"""Układ kont (`danaco-users-config/<konto>-config`): indeks miejsc, ścieżki, rozbiór plików historii, rejestr i dozwolone ścieżki zakresu."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from danaco_diagnostic import config_git, config_rejestr, config_zakres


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
        projekt = self.korzen / "danaco-code-cli-config" / "danaco-nexus-config" / "agent"
        projekt.mkdir(parents=True)
        (projekt / "profile.json").write_text(json.dumps({"nazwa": "Nexus", "konto": "danaco-nexus-agent"}), encoding="utf-8")
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen, repozytorium=self.korzen / "danaco-code-cli-config"))
        config_git.odswiez_konta(self.korzen)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_indeks_tylko_gdy_konto_jest_nazwa_katalogu(self) -> None:
        self.assertEqual(config_git.odswiez_konta(self.korzen), {"lynx/ai": "danaco-lynx-agent-config"})

    def test_sciezki_i_rozbior(self) -> None:
        self.assertEqual(config_git.katalog_miejsca_wzgledny("lynx", "ai", config_git.UKLAD_NOWY), "danaco-users-config/danaco-lynx-agent-config")
        self.assertEqual(config_git.katalog_miejsca_wzgledny("nexus", "agent", config_git.UKLAD_NOWY), "danaco-code-cli-config/danaco-nexus-config/agent")
        self.assertEqual(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-lynx-agent-config/zmienne.json"), ("lynx", "ai", config_git.UKLAD_NOWY, "zmienne.json"))
        self.assertIsNone(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-inny-config/zmienne.json"))
        self.assertEqual(config_rejestr.katalog_miejsca_w_ukladzie(self.u, "lynx", "ai", config_git.UKLAD_NOWY), self.korzen / "danaco-users-config" / "danaco-lynx-agent-config")

    def test_zakres_dopuszcza_pliki_konta(self) -> None:
        config_zakres.sprawdz_sciezke("mcp", "danaco-users-config/danaco-lynx-agent-config/narzedzia.json")
        config_zakres.sprawdz_sciezke("mcp", "danaco-code-cli-config/danaco-nexus-config/agent/narzedzia.json")


if __name__ == "__main__":
    unittest.main()
