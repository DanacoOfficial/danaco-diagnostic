"""Pliki kont w obecnym układzie: tłumaczenie obrazu wewnętrznego panelu, pozycje katalogu opcji, wykaz zmiennych przy zmianie zmiennej
konta głównego, kopia próbna z walidatorem i odwrócenie zmiany."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from danaco_diagnostic import config_account_files as files, config_account_write as write, config_git
from danaco_diagnostic.authentication import BladAkcji

REAL_BUILD_VARIABLES = Path("/danaco-nexus/danaco-config/danaco-code-cli-config/variables/build_variables.py")


class LocalRunner:
    """Kontekst z metodą `uruchom` jak w usłudze: kod wyjścia i połączone wyjście polecenia."""

    def uruchom(self, argv: list[str], limit_s: float) -> tuple[int, str]:
        wynik = subprocess.run(argv, capture_output=True, timeout=limit_s, check=False)
        return wynik.returncode, (wynik.stdout + wynik.stderr).decode("utf-8", errors="replace")


class Translation(unittest.TestCase):
    def test_round_trip_keeps_order_and_unknown_keys(self) -> None:
        actual = {"name": "A", "profile": "p/q", "account": "a", "mode": "full", "limits": {"time_s": 10, "turns": 5, "extra": 1},
                  "scope": {"level": "server", "read_only": []}, "isolation": {"sandbox": False}}
        internal = files.to_internal("profile.json", actual)
        self.assertEqual(list(internal), ["nazwa", "miejsce", "konto", "mode", "limity", "terytorium", "izolacja"])
        self.assertEqual(internal["limity"], {"czas_s": 10, "tury": 5, "extra": 1})
        self.assertEqual(internal["terytorium"], {"zakres": "server", "read_only": []})
        self.assertEqual(files.to_actual("profile.json", internal), actual)
        self.assertEqual(list(files.to_actual("profile.json", internal)), list(actual))
        self.assertEqual(files.to_internal("zmienne.json", {"set": {"X": "1"}, "unset": ["Y"]}), {"ustaw": {"X": "1"}, "usun": ["Y"]})

    def test_candidate_files_and_names(self) -> None:
        converted = write.candidate_files({"zmienne.json": json.dumps({"ustaw": {"X": "2"}}), "README.md": "x", "polityka.json": None})
        self.assertEqual(converted, {"environment.json": files.serialize({"set": {"X": "2"}}), "README.md": "x", "managed-settings.json": None})
        self.assertEqual(files.actual_name("hooki.json"), "hooks.json")
        self.assertEqual(files.internal_name("skills.json"), "skille.json")

    def test_catalog_items_to_internal(self) -> None:
        item = files.catalog_item_to_internal({"id": "zmienna:X", "plik": "environment.json", "sciezka": "set.X.Y", "plik_polityki": "managed-settings.json"})
        self.assertEqual((item["plik"], item["sciezka"], item["plik_polityki"]), ("zmienne.json", "ustaw.X.Y", "polityka.json"))
        self.assertEqual(files.path_to_internal("account.json", "limits.turns"), ("profile.json", "limity.tury"))
        self.assertEqual(files.path_to_internal("tools.json", "programs.all"), ("narzedzia.json", "programy.wszystkie"))
        self.assertEqual(files.path_to_internal("settings.json", "permissions.defaultMode"), ("ustawienia.json", "permissions.defaultMode"))
        self.assertEqual(files.catalog_item_to_internal({"id": "x", "plik": "-", "sciezka": None})["plik"], "-")


class Inventory(unittest.TestCase):
    def test_value_cell(self) -> None:
        self.assertEqual(write.render_value_cell({"all": "1"}), "`1`")
        self.assertEqual(write.render_value_cell({"danaco-agent": "9", "danaco-official": "9", "subagent": "7"}),
                         "danaco-agent, danaco-official: `9`; subagent: `7`")

    @unittest.skipUnless(REAL_BUILD_VARIABLES.is_file(), "brak programu wykazu zmiennych danaco-config")
    def test_updated_inventory_scope_and_class(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("bv_test", REAL_BUILD_VARIABLES)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        text = "\n".join([
            "## 3. Zmienne Code CLI", "",
            "| `CLAUDE_X` | liczba | `1..9` | — | Opis. | `set` | `5` | Uzasadnienie. | kod 2.1.312 |",
            "| `CLAUDE_Y` | liczba | `1..9` | — | Opis. | `ignore` | — | Uzasadnienie. | kod 2.1.312 |",
            "| `CLAUDE_Z` | tekst | — | — | Opis. | `set` | wylicza launcher | Uzasadnienie. | kod 2.1.312 |", ""])
        nowy = write.updated_inventory(module, text, "danaco-agent", {"CLAUDE_X": "7"})
        self.assertIn("| `set` | all: `5`; danaco-agent: `7` |", nowy)
        self.assertEqual(module.parse_inventory(nowy)["CLAUDE_X"]["values"], {"all": "5", "danaco-agent": "7"})
        self.assertEqual(write.updated_inventory(module, text, "danaco-agent", {"CLAUDE_X": "5"}), text)
        for name in ("CLAUDE_Y", "CLAUDE_Z", "CLAUDE_BRAK"):
            with self.subTest(name=name), self.assertRaises(BladAkcji):
                write.updated_inventory(module, text, "danaco-agent", {name: "1"})


class TrialAndRevert(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root = base / "danaco-config"
        account = self.root / "danaco-users-config" / "danaco-pilot-agent" / "agent"
        account.mkdir(parents=True)
        (account / "account.json").write_text(json.dumps({"profile": "pilot/agent", "account": "danaco-pilot-agent"}) + "\n", encoding="utf-8")
        (account / "environment.json").write_text(files.serialize({"set": {"A": "1"}}), encoding="utf-8")
        validator = self.root / "danaco-code-cli-config" / "code-cli" / "config-validator"
        validator.mkdir(parents=True)
        # Walidator próbny: odrzuca katalog, w którym environment.json zawiera wartość "zla"; korzeń repozytorium jak w prawdziwym walidatorze.
        (validator / "validate_config.py").write_text(
            "import sys, pathlib\nroot = pathlib.Path(__file__).resolve().parents[3]\ntext = (pathlib.Path(sys.argv[2]) / 'environment.json').read_text()\n"
            "print('korzen', root)\nsys.exit(1 if 'zla' in text else 0)\n", encoding="utf-8")
        (self.root / "danaco-code-cli-config" / "variables").mkdir()
        self.data = base / "data"
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.root), katalog_danych_config=self.data)
        self.k = LocalRunner()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_check_candidate_runs_validator_from_trial_copy(self) -> None:
        good = write.candidate_files({"zmienne.json": json.dumps({"ustaw": {"A": "2"}})})
        preview = write.check_candidate(self.k, self.u, "danaco-pilot-agent/agent", good, {})
        self.assertEqual(json.loads(preview["environment.json"]), {"set": {"A": "2"}})
        self.assertEqual(json.loads((self.root / "danaco-users-config/danaco-pilot-agent/agent/environment.json").read_text()), {"set": {"A": "1"}})
        with self.assertRaises(BladAkcji):
            write.check_candidate(self.k, self.u, "danaco-pilot-agent/agent", write.candidate_files({"zmienne.json": json.dumps({"ustaw": {"A": "zla"}})}), {})

    def test_reverse_patch(self) -> None:
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        run = lambda *a: subprocess.run(["git", "-C", str(self.root), *a], check=True, capture_output=True, env=env)  # noqa: E731
        run("init", "-q", "-b", "main")
        run("add", "-A")
        run("commit", "-q", "-m", "start")
        path = "danaco-users-config/danaco-pilot-agent/agent/environment.json"
        (self.root / path).write_text(files.serialize({"set": {"A": "3"}}), encoding="utf-8")
        run("commit", "-q", "-am", "zmiana")
        commit = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        original_git = config_git.git_lub_blad
        config_git.git_lub_blad = lambda u, *a, **kw: subprocess.run(["git", "-C", str(self.root), *a], capture_output=True, text=True, check=True).stdout
        try:
            wynik = write.reverse_patch(self.k, self.u, commit, [path])
        finally:
            config_git.git_lub_blad = original_git
        self.assertEqual(json.loads(wynik[path]), {"set": {"A": "1"}})


if __name__ == "__main__":
    unittest.main()
