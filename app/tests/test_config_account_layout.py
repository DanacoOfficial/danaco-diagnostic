"""Układ kont (`danaco-users-config/<konto>[/<podprofil>]`, pliki renderu Code CLI): indeks miejsc, ścieżki, rozbiór plików historii,
rejestr w obrazie wewnętrznym i dozwolone pliki zapisu i cofnięcia."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from danaco_diagnostic import config_git, config_registry, config_scope


def account(directory: Path, profile: str, name: str, **files: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "account.json").write_text(json.dumps({"name": "Konto", "profile": profile, "account": name}), encoding="utf-8")
    for file, data in files.items():
        (directory / f"{file.replace('_', '-')}.json").write_text(json.dumps(data), encoding="utf-8")


class AccountLayout(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.korzen = Path(self._tmp.name)
        users = self.korzen / "danaco-users-config"
        account(users / "danaco-lynx-agent", "lynx/ai", "danaco-lynx-agent", environment={"set": {"A": "1"}})
        account(users / "danaco-other", "x/y", "danaco-ktos")
        for subprofile, ident in (("agent", "nexus/agent"), ("translator", "nexus/translator")):
            account(users / "danaco-nexus-agent" / subprofile, ident, "danaco-nexus-agent")
        account(users / "danaco-official", "danaco-official/danaco-official", "danaco-official")
        account(users / "danaco-official" / "subagent-general", "danaco-official/subagent-general-danaco-official", "danaco-official",
                tools={"builtin": ["Bash"], "mcp": []})
        projekt = self.korzen / "danaco-code-cli-config" / "danaco-pilot-config" / "hub"
        projekt.mkdir(parents=True)
        (projekt / "profile.json").write_text(json.dumps({"nazwa": "Hub", "konto": "danaco-harvey-agent"}), encoding="utf-8")
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen, repozytorium=self.korzen / "danaco-code-cli-config"))
        config_git.odswiez_konta(self.korzen)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_index_requires_account_equal_to_directory(self) -> None:
        self.assertEqual(config_git.odswiez_konta(self.korzen), {
            "danaco-official/danaco-official": "danaco-official",
            "danaco-official/subagent-general-danaco-official": "danaco-official/subagent-general",
            "lynx/ai": "danaco-lynx-agent", "nexus/agent": "danaco-nexus-agent/agent", "nexus/translator": "danaco-nexus-agent/translator"})

    def test_paths_and_history_split(self) -> None:
        self.assertEqual(config_git.katalog_miejsca_wzgledny("lynx", "ai", config_git.UKLAD_NOWY), "danaco-users-config/danaco-lynx-agent")
        self.assertEqual(config_git.katalog_miejsca_wzgledny("nexus", "agent", config_git.UKLAD_NOWY), "danaco-users-config/danaco-nexus-agent/agent")
        self.assertEqual(config_git.katalog_miejsca_wzgledny("pilot", "hub", config_git.UKLAD_NOWY), "danaco-code-cli-config/danaco-pilot-config/hub")
        self.assertEqual(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-nexus-agent/translator/environment.json"),
                         ("nexus", "translator", config_git.UKLAD_NOWY, "environment.json"))
        self.assertEqual(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-official/subagent-general/tools.json"),
                         ("danaco-official", "subagent-general-danaco-official", config_git.UKLAD_NOWY, "tools.json"))
        self.assertEqual(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-official/environment.json"),
                         ("danaco-official", "danaco-official", config_git.UKLAD_NOWY, "environment.json"))
        self.assertIsNone(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-other/environment.json"))
        self.assertEqual(config_registry.katalog_miejsca_w_ukladzie(self.u, "lynx", "ai", config_git.UKLAD_NOWY), self.korzen / "danaco-users-config" / "danaco-lynx-agent")
        self.assertEqual(config_registry.uklad_miejsca(self.u, "lynx", "ai"), config_git.UKLAD_NOWY)

    def test_registry_reads_actual_files_as_internal_image(self) -> None:
        katalog = self.korzen / "danaco-users-config" / "danaco-official" / "subagent-general"
        pliki, bledy = config_registry.wczytaj_pliki_miejsca(katalog, config_git.UKLAD_NOWY)
        self.assertEqual(bledy, [])
        self.assertEqual(pliki["profile.json"]["miejsce"], "danaco-official/subagent-general-danaco-official")
        self.assertEqual(pliki["profile.json"]["konto"], "danaco-official")
        self.assertEqual(pliki["narzedzia.json"], {"wbudowane": ["Bash"], "mcp": []})
        self.assertEqual(pliki["zmienne.json"], {})

    def test_scope_paths(self) -> None:
        self.assertEqual(config_scope.sciezka_miejsca("lynx", "ai", "instrukcja.json"), "danaco-users-config/danaco-lynx-agent/instrukcja.json")
        self.assertEqual(config_scope.sciezka_miejsca("nexus", "agent", "instrukcja.json"), "danaco-users-config/danaco-nexus-agent/agent/instrukcja.json")
        self.assertEqual(config_scope.zrodlo_miejsca("pilot", "hub", "danaco-system-prompt-config/x.md"), "danaco-system-prompt-config/x.md")

    def test_allowed_and_removable_files(self) -> None:
        for name in ("environment.json", "tools.json", "account.json", "managed-settings.json", "zmienne.json"):
            self.assertTrue(config_git.plik_dozwolony(config_git.UKLAD_NOWY, name), name)
        self.assertFalse(config_git.plik_dozwolony(config_git.UKLAD_NOWY, "code-cli-variables.md"))
        self.assertTrue(config_git.plik_dozwolony(config_git.UKLAD_NOWY, "sources/danaco-code-cli-config/skills/x/SKILL.md"))
        self.assertFalse(config_git.plik_dozwolony(config_git.UKLAD_NOWY, "sources/../profile.json"))
        self.assertFalse(config_git.plik_dozwolony(config_git.UKLAD_DAWNY, "sources/x"))
        self.assertTrue(config_git.usuwalny_przy_cofnieciu(config_git.UKLAD_NOWY, "managed-settings.json"))
        self.assertFalse(config_git.usuwalny_przy_cofnieciu(config_git.UKLAD_NOWY, "account.json"))
        self.assertFalse(config_git.usuwalny_przy_cofnieciu(config_git.UKLAD_NOWY, "profile.json"))


if __name__ == "__main__":
    unittest.main()
