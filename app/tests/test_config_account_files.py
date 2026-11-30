# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pliki kont w obecnym układzie: tłumaczenie obrazu wewnętrznego panelu, pozycje katalogu opcji, wykaz zmiennych przy zmianie zmiennej
konta głównego, kopia próbna z walidatorem i odwrócenie zmiany."""

import importlib.util
import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import config_account_files as files, config_account_write as write, config_git
from danaco_diagnostic.authentication import BladAkcji

from .config_account_helpers import BUILD_VARIABLES, INVENTORY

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

    def test_removed_keys_have_no_actual_counterpart(self) -> None:
        for internal, path in (("profile.json", "konta_modelu"), ("profile.json", "start.aplikacje"), ("instrukcja.json", "zastap"), ("instrukcja.json", "sposob")):
            with self.subTest(path=path):
                self.assertEqual(files.path_to_actual(internal, path), ("-", None))
        self.assertEqual(files.path_to_actual("profile.json", "limity.tury"), ("account.json", "limits.turns"))


class Inventory(unittest.TestCase):
    def test_value_cell(self) -> None:
        self.assertEqual(write.render_value_cell({"all": "1"}), "`1`")
        self.assertEqual(write.render_value_cell({"danaco-official": "9", "danaco-official/subagent-general": "9", "subagent": "7"}),
                         "danaco-official, danaco-official/subagent-general: `9`; subagent: `7`")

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
        nowy = write.updated_inventory(module, text, "danaco-official", {"CLAUDE_X": "7"})
        self.assertIn("| `set` | all: `5`; danaco-official: `7` |", nowy)
        self.assertEqual(module.parse_inventory(nowy)["CLAUDE_X"]["values"], {"all": "5", "danaco-official": "7"})
        self.assertEqual(write.updated_inventory(module, text, "danaco-official", {"CLAUDE_X": "5"}), text)
        for name in ("CLAUDE_Y", "CLAUDE_Z", "CLAUDE_BRAK"):
            with self.subTest(name=name), self.assertRaises(BladAkcji):
                write.updated_inventory(module, text, "danaco-official", {name: "1"})


class InventoryEditing(unittest.TestCase):
    """Edycja wykazu na zredukowanej kopii kontraktu programu wykazu (bez repozytorium danaco-config)."""

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        variables = Path(self._tmp.name) / "danaco-code-cli-config" / "variables"
        variables.mkdir(parents=True)
        (variables / "build_variables.py").write_text(BUILD_VARIABLES, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("stub_build_variables", variables / "build_variables.py")
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def test_columns_match_inventory_layout(self) -> None:
        cells = write.ROW_SPLIT.split("| `CLAUDE_X` | liczba | `1..99999` | — | Opis X. | `set` | `4000` | Uzasadnienie. | kod |")
        self.assertEqual((cells[write.NAME_COLUMN].strip(), cells[write.CLASS_COLUMN].strip(), cells[write.VALUE_COLUMN].strip()), ("`CLAUDE_X`", "`set`", "`4000`"))
        self.assertEqual((write.CLASS_COLUMN, write.VALUE_COLUMN), (6, 7))

    def test_only_sections_three_and_four_are_edited(self) -> None:
        outside = "| `CLAUDE_X` | liczba | `1..99999` | — | Wiersz poza sekcjami 3 i 4. | `set` | `1` | Uzasadnienie. | kod |"
        updated = write.updated_inventory(self.module, INVENTORY, "danaco-official", {"CLAUDE_X": "4002"})
        self.assertIn(outside, updated.split("\n"))
        self.assertIn("| `set` | all: `4000`; danaco-official: `4002` |", updated)
        self.assertEqual(self.module.parse_inventory(updated)["CLAUDE_X"]["values"], {"all": "4000", "danaco-official": "4002"})

    def test_pipe_newline_and_backtick_are_refused_with_clear_message(self) -> None:
        for value in ("a|b", "a\nb", "a\rb", "a`b"):
            with self.subTest(value=value), self.assertRaises(BladAkcji) as refused:
                write.updated_inventory(self.module, INVENTORY, "danaco-official", {"CLAUDE_Y": value})
            self.assertEqual(refused.exception.kod, "zle-zadanie")
            self.assertIn("nie może zawierać znaków", refused.exception.komunikat)

    def test_scope_entry_equal_to_inherited_value_is_removed(self) -> None:
        changed = write.updated_inventory(self.module, INVENTORY, "danaco-official", {"CLAUDE_X": "4002"})
        self.assertEqual(write.updated_inventory(self.module, changed, "danaco-official", {"CLAUDE_X": "4000"}), INVENTORY)
        subprofile = write.updated_inventory(self.module, INVENTORY, "danaco-official", {"CLAUDE_X": "4001"}, "subagent-general")
        self.assertIn("all: `4000`; danaco-official/subagent-general: `4001`", subprofile)
        self.assertEqual(write.updated_inventory(self.module, subprofile, "danaco-official", {"CLAUDE_X": "4000"}, "subagent-general"), INVENTORY)

    def test_inventory_error_from_unreadable_cell_is_not_swallowed_by_edit(self) -> None:
        broken = INVENTORY.replace("| `4000` |", "| nieznany-zakres: `4000` |")
        with self.assertRaises(self.module.InventoryError):
            write.updated_inventory(self.module, broken, "danaco-official", {"CLAUDE_X": "1"})


class GateAndRender(unittest.TestCase):
    def setUp(self) -> None:
        self.u = SimpleNamespace(serwer="danaco-nexus", danaco_config=SimpleNamespace(program=Path("/usr/local/sbin/danaco-code-cli")))
        patcher = mock.patch.object(write, "GATE_PROGRAM", __file__)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_render_runs_configured_program_with_old_contract(self) -> None:
        with mock.patch.object(write, "run_outside_sandbox", return_value=(0, "zgodny")) as run:
            self.assertEqual(write.render_profile(None, self.u, "danaco-official/danaco-official"), (0, "zgodny"))
        run.assert_called_once_with(None, ["/usr/local/sbin/danaco-code-cli", "--server", "danaco-nexus", "render", "danaco-official/danaco-official"], write.RENDER_LIMIT_S)
        self.assertFalse(hasattr(write, "ADMIN_PROGRAM"))

    def report(self, results: list[dict]) -> str:
        summary = {"checks": 50, "error": 1, "warning": 1, "notice": 0, "baselined": 1}
        return json.dumps({"schema_version": 1, "mode": "fast", "summary": summary, "checks": [], "results": results})

    def test_gate_reads_json_summary_and_results(self) -> None:
        results = [
            {"code": "CFG-INV-001", "severity": "error", "subject": "wykaz", "message": "postać maszynowa różni się od wykazu", "baseline": None},
            {"code": "CFG-CAT-001", "severity": "warning", "subject": "X", "message": "brak klasy", "baseline": None},
            {"code": "CFG-TREE-001", "severity": "warning", "subject": "drzewo", "message": "wyciszone", "baseline": "powód (do 2027-01-01)"},
            {"code": "CFG-NOTE-001", "severity": "notice", "subject": "n", "message": "informacja", "baseline": None},
        ]
        output = "wiersz przed raportem\n" + self.report(results)
        with mock.patch.object(write, "run_outside_sandbox", return_value=(1, output)) as run:
            result = write.gate_check(None, self.u)
        self.assertEqual(run.call_args.args[1], [__file__, "run", "--mode", "fast", "--format", "json", "--server", "danaco-nexus"])
        self.assertEqual(result["kod"], 1)
        self.assertEqual(result["summary"]["error"], 1)
        self.assertIn("błędy 1", result["podsumowanie"])
        self.assertEqual([f["code"] for f in result["findings"]], ["CFG-INV-001", "CFG-CAT-001"])
        self.assertTrue(any("CFG-INV-001" in row for row in result["wiersze"]))
        self.assertEqual(len(result["wiersze"]), 2)

    def test_gate_output_that_is_not_a_report_is_reported_as_such(self) -> None:
        for output in ("danaco-config-check: tryb fast, błędy 0\n", '{"inne": 1}\n', "{ nie json"):
            with self.subTest(output=output), mock.patch.object(write, "run_outside_sandbox", return_value=(0, output)):
                result = write.gate_check(None, self.u)
            self.assertEqual(result["kod"], 0)
            self.assertIn("nie jest raportem JSON", result["podsumowanie"])
            self.assertEqual(result["wiersze"], [])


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

    def test_symlinked_directory_in_account_never_receives_candidate_file(self) -> None:
        outside = Path(self._tmp.name) / "outside"
        outside.mkdir()
        (self.root / "danaco-users-config/danaco-pilot-agent/agent/sources").symlink_to(outside)
        with self.assertRaises(BladAkcji) as refused:
            write.check_candidate(self.k, self.u, "danaco-pilot-agent/agent", {"sources/x.md": "treść"}, {})
        self.assertIn("dowiązanie", refused.exception.komunikat)
        self.assertEqual(list(outside.iterdir()), [])

    def test_reverse_patch_refuses_uncommitted_companion_change(self) -> None:
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        run = lambda *a: subprocess.run(["git", "-C", str(self.root), *a], check=True, capture_output=True, text=True, env=env).stdout  # noqa: E731
        companion = files.INVENTORY_PATHS[0]
        (self.root / companion).parent.mkdir(parents=True, exist_ok=True)
        (self.root / companion).write_text("a\n", encoding="utf-8")
        run("init", "-q", "-b", "main")
        run("add", "-A")
        run("commit", "-q", "-m", "start")
        (self.root / companion).write_text("b\n", encoding="utf-8")
        run("commit", "-q", "-am", "zmiana")
        commit = run("rev-parse", "HEAD").strip()
        (self.root / companion).write_text("c\n", encoding="utf-8")
        with mock.patch.object(config_git, "git_lub_blad", lambda u, *a, **kw: run(*a)):
            with self.assertRaises(BladAkcji) as refused:
                write.reverse_patch(self.k, self.u, commit, [companion])
            self.assertIn("poza panelem", refused.exception.komunikat)
            (self.root / companion).write_text("b\n", encoding="utf-8")
            self.assertEqual(write.reverse_patch(self.k, self.u, commit, [companion]), {companion: "a\n"})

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
