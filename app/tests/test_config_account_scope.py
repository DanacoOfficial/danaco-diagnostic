# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytory potoku zakresu (instrukcja, MCP, polityka serwera, nowy profil) na kontach w obecnym układzie `danaco-users-config/<konto>[/<podprofil>]/`:
zapis plików obecnego układu, kontrola kandydata walidatorem źródeł na kopii próbnej, render skonfigurowanym programem i cofnięcie. Dawny układ miejsc
(`danaco-code-cli-config/danaco-<projekt>[-config]/<miejsce>`) zostaje na dawnej drodze.

Testy działają na drzewie syntetycznym (`config_scope_helpers`); render i brama są zastąpione, bo wymagają roota i katalogu wersji serwera."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from danaco_diagnostic import config_account_files as account_files, config_account_write, config_git, config_new_profile, config_policy, config_resources as resources, config_system_prompts
from danaco_diagnostic.authentication import BladAkcji
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.settings import z_slownika

from .config_helpers import wykonawca_lokalny, zaufany_katalog_testu, zbuduj_magazyn
from .config_scope_helpers import LAYER_DIRECTORY, MAIN_DIRECTORY, OWN_PROMPT, build_scope_tree, write_json
from .config_account_helpers import SUBPROFILE_DIRECTORY

MAIN = "danaco-official/danaco-official"
LAYER = "danaco-official/danaco-nexus-agent"
SUBPROFILE = "danaco-official/subagent-general-danaco-official"
PROMPTS = "danaco-system-prompt-config"
USERS = "danaco-users-config"
SUBPROFILE_PROMPT = "danaco-official/subagent-general-danaco-official/system-prompt.md"


def git(root: Path, *arguments: str) -> str:
    return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True, check=True).stdout


class ScopeCase(unittest.TestCase):
    def populate(self) -> None:
        self.root.mkdir()
        build_scope_tree(self.root)

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.root = base / "danaco-config"
        self.populate()
        self.enterContext(mock.patch.dict(os.environ, {"DANACO_MCP_DIRECTORY": str(self.root / "danaco-mcp-programs-config")}))
        zaufany_katalog_testu(self)
        for key, value in (("user.name", "test"), ("user.email", "test@example.invalid")):
            git(self.root, "config", key, value)
        store = base / "code-cli"
        zbuduj_magazyn(store)
        self.u = z_slownika({
            "serwer": "danaco-nexus", "serwer_akcji": "danaco-nexus", "wyjscie": str(base / "wyjscie"), "sasiedzi": [], "email_wlasciciela": "test@example.invalid",
            "danaco_config": {"korzen": str(self.root), "magazyn": str(store), "program": "/bin/false", "przechwytywanie": False,
                              "publikacja": {"wlaczona": False, "zdalne": "origin", "galaz": "main"}},
        })
        self.k = Kontekst(self.u, wykonawca=wykonawca_lokalny)
        config_git.odswiez_konta(self.root)
        self.render = self.enterContext(mock.patch.object(config_account_write, "render_profile", return_value=(0, "render: zgodny")))
        self.gate = self.enterContext(mock.patch.object(config_account_write, "gate_check", return_value={"kod": 0, "podsumowanie": "brama: 0 błędów", "wiersze": []}))
        self.enterContext(mock.patch.object(config_policy.config_zmiany, "sprawdz_polityke_serwera"))
        self.enterContext(mock.patch.object(config_new_profile.pwd, "getpwnam"))

    def head(self) -> str:
        return git(self.root, "rev-parse", "HEAD").strip()

    def text(self, relative: str) -> str:
        return (self.root / relative).read_text(encoding="utf-8")

    def data(self, relative: str) -> dict:
        return json.loads(self.text(relative))

    def changed_in_head(self) -> set[str]:
        return set(git(self.root, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").split())

    def assert_untouched(self, head: str) -> None:
        self.assertEqual(self.head(), head)
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")

    def assert_no_legacy_layout(self) -> None:
        legacy = [p for p in git(self.root, "ls-files", "danaco-code-cli-config").splitlines() if p.startswith("danaco-code-cli-config/danaco-")]
        self.assertEqual(legacy, [])

    def preview(self, request: dict) -> dict:
        return resources.przygotuj_propozycje(self.k, self.u, request)

    def commit(self, preview: dict) -> dict:
        return resources.zapisz(self.k, self.u, {"propozycja": preview["propozycja"], "zakres": f"{preview['rodzaj']}/{preview['zakres']}"})

    def save(self, request: dict) -> tuple[dict, dict]:
        preview = self.preview(request)
        return preview, self.commit(preview)

    def revert(self, result: dict) -> dict:
        return resources.cofnij(self.k, self.u, {"commit": result["szczegoly"]["commit"]})


class SystemPromptEditor(ScopeCase):
    def test_main_account_base_text_is_saved_in_prompt_directory_and_reverted(self) -> None:
        before = self.head()
        preview, result = self.save({"rodzaj": "instrukcja", "miejsce": MAIN, "tresc": "Nowa podstawa.\n"})
        self.assertEqual(preview["pliki_zmienione"], [f"{PROMPTS}/{OWN_PROMPT}"])
        self.assertEqual(self.text(f"{PROMPTS}/{OWN_PROMPT}"), "Nowa podstawa.\n")
        self.assertEqual(self.changed_in_head(), {f"{PROMPTS}/{OWN_PROMPT}"})
        self.render.assert_called_once_with(self.k, self.u, MAIN)
        self.assertEqual(result["szczegoly"]["kontrola_bramy"]["kod"], 0)
        self.assertEqual(result["szczegoly"]["zlozone_miejsca"], [MAIN])
        self.assertEqual(preview["podglad_instrukcji"], "Nowa podstawa.\n")
        self.revert(result)
        self.assertEqual(self.text(f"{PROMPTS}/{OWN_PROMPT}"), "Podstawa konta.\n")
        self.assertEqual(git(self.root, "diff", before, "HEAD", "--stat").strip(), "")
        self.assert_no_legacy_layout()

    def test_account_instruction_is_read_as_one_flat_source_list(self) -> None:
        data = config_system_prompts.odczytaj_instrukcje(self.u, MAIN)
        self.assertEqual(data["zrodlo"], [f"{PROMPTS}/{OWN_PROMPT}", f"{PROMPTS}/common/block-a.md"])
        self.assertEqual([(p["sciezka"], p["wlasny"], p["istnieje"]) for p in data["pliki"]], [(f"{PROMPTS}/{OWN_PROMPT}", True, True), (f"{PROMPTS}/common/block-a.md", False, True)])
        self.assertEqual((data["wlasny_plik"], data["wlasny_w_zrodle"], data["wlasny_tresc"], data["tylko_odczyt"]), (f"{PROMPTS}/{OWN_PROMPT}", True, "Podstawa konta.\n", False))
        for removed in ("podstawa", "bloki", "bloki_wskazane", "podstawa_tresc", "podstawa_zapis", "wspolna_podstawa"):
            self.assertNotIn(removed, data)
        self.assertIn(f"{PROMPTS}/common/block-b.md", data["pliki_dostepne"])

    def test_source_list_is_reordered_extended_and_emptied_without_a_base_role(self) -> None:
        own, a, b = f"{PROMPTS}/{OWN_PROMPT}", f"{PROMPTS}/common/block-a.md", f"{PROMPTS}/common/block-b.md"
        self.save({"rodzaj": "instrukcja", "miejsce": MAIN, "zrodlo": [b, own, a]})
        self.assertEqual(self.data(f"{USERS}/{MAIN_DIRECTORY}/system-prompt.json"), {"source": ["common/block-b.md", OWN_PROMPT, "common/block-a.md"]})
        self.save({"rodzaj": "instrukcja", "miejsce": MAIN, "zrodlo": [a]})
        self.assertEqual(self.data(f"{USERS}/{MAIN_DIRECTORY}/system-prompt.json"), {"source": ["common/block-a.md"]})
        self.save({"rodzaj": "instrukcja", "miejsce": MAIN, "zrodlo": []})
        self.assertEqual(self.data(f"{USERS}/{MAIN_DIRECTORY}/system-prompt.json"), {"source": []})
        self.assertEqual(config_system_prompts.odczytaj_instrukcje(self.u, MAIN)["pliki"], [])

    def test_duplicate_source_entries_are_refused(self) -> None:
        head = self.head()
        with self.assertRaises(BladAkcji):
            self.preview({"rodzaj": "instrukcja", "miejsce": MAIN, "zrodlo": [f"{PROMPTS}/common/block-a.md", f"{PROMPTS}/common/block-a.md"]})
        self.assert_untouched(head)

    def test_main_account_blocks_are_written_as_source_entries(self) -> None:
        before = self.head()
        blocks = [f"{PROMPTS}/{OWN_PROMPT}", f"{PROMPTS}/common/block-a.md", f"{PROMPTS}/common/block-b.md"]
        preview, result = self.save({"rodzaj": "instrukcja", "miejsce": MAIN, "zrodlo": blocks})
        self.assertEqual(preview["pliki_zmienione"], [f"{USERS}/{MAIN_DIRECTORY}/system-prompt.json"])
        self.assertEqual(self.data(f"{USERS}/{MAIN_DIRECTORY}/system-prompt.json"), {"source": [OWN_PROMPT, "common/block-a.md", "common/block-b.md"]})
        self.assertEqual(preview["ryzyko"]["poziom"], "srednie")
        self.revert(result)
        self.assertEqual(self.data(f"{USERS}/{MAIN_DIRECTORY}/system-prompt.json"), {"source": [OWN_PROMPT, "common/block-a.md"]})
        self.assertEqual(git(self.root, "diff", before, "HEAD", "--stat").strip(), "")

    def test_subprofile_without_base_gets_own_file_and_later_change_is_reverted(self) -> None:
        first_preview, first = self.save({"rodzaj": "instrukcja", "miejsce": SUBPROFILE, "tresc": "Podprofil v1\n"})
        self.assertEqual(sorted(first_preview["pliki_zmienione"]), sorted([f"{PROMPTS}/{SUBPROFILE_PROMPT}", f"{USERS}/{SUBPROFILE_DIRECTORY}/system-prompt.json"]))
        self.assertEqual(self.data(f"{USERS}/{SUBPROFILE_DIRECTORY}/system-prompt.json"), {"source": [SUBPROFILE_PROMPT]})
        self.render.assert_called_with(self.k, self.u, SUBPROFILE)
        _, second = self.save({"rodzaj": "instrukcja", "miejsce": SUBPROFILE, "tresc": "Podprofil v2\n"})
        self.assertEqual(self.text(f"{PROMPTS}/{SUBPROFILE_PROMPT}"), "Podprofil v2\n")
        self.revert(second)
        self.assertEqual(self.text(f"{PROMPTS}/{SUBPROFILE_PROMPT}"), "Podprofil v1\n")
        with self.assertRaises(BladAkcji) as refused:
            self.revert(first)
        self.assertIn("nie usuwa plików", refused.exception.komunikat)
        self.assert_no_legacy_layout()

    def test_layer_account_instruction_is_not_edited(self) -> None:
        head = self.head()
        for request in ({"tresc": "Treść"}, {"zrodlo": [f"{PROMPTS}/common/block-a.md"]}):
            with self.assertRaises(BladAkcji) as refused:
                self.preview({"rodzaj": "instrukcja", "miejsce": LAYER, **request})
            self.assertIn("edytorze bloków warstwy", refused.exception.komunikat)
        self.assert_untouched(head)
        data = config_system_prompts.odczytaj_instrukcje(self.u, LAYER)
        self.assertTrue(data["tylko_odczyt"])
        self.assertEqual((data["zrodlo"], data["warstwa"]), ([], "<account>"))
        self.assertIn("edytuj w edytorze bloków warstwy", data["uwaga"])
        self.assertEqual(self.data(f"{USERS}/{LAYER_DIRECTORY}/system-prompt.json"), {"layer": "<account>"})

    def test_settings_missing_in_account_layout_are_refused(self) -> None:
        head = self.head()
        for request in ({"sposob": "dopisz"}, {"przez": "hook"}, {"dla_podagentow": True}, {"dopisek": "Uwaga"}):
            with self.assertRaises(BladAkcji, msg=str(request)) as refused:
                self.preview({"rodzaj": "instrukcja", "miejsce": MAIN, **request})
            self.assertIn("Obecny układ konta", refused.exception.komunikat)
        self.assert_untouched(head)

    def test_blocks_outside_prompt_directory_and_missing_blocks_are_refused(self) -> None:
        head = self.head()
        for block in ("danaco-server-config/rules/session-rules/x.md", f"{PROMPTS}/common/brak.md", f"{PROMPTS}/../x.md", f"{PROMPTS}/common/block-a.txt"):
            with self.assertRaises(BladAkcji, msg=block):
                self.preview({"rodzaj": "instrukcja", "miejsce": MAIN, "zrodlo": [block]})
        self.assert_untouched(head)

    def test_source_list_without_own_file_is_valid_and_text_edit_prepends_own_file(self) -> None:
        a = f"{PROMPTS}/common/block-a.md"
        self.save({"rodzaj": "instrukcja", "miejsce": SUBPROFILE, "zrodlo": [a]})
        self.assertEqual(self.data(f"{USERS}/{SUBPROFILE_DIRECTORY}/system-prompt.json"), {"source": ["common/block-a.md"]})
        self.save({"rodzaj": "instrukcja", "miejsce": SUBPROFILE, "tresc": "Własny\n"})
        self.assertEqual(self.data(f"{USERS}/{SUBPROFILE_DIRECTORY}/system-prompt.json"), {"source": [SUBPROFILE_PROMPT, "common/block-a.md"]})
        self.assertEqual(self.text(f"{PROMPTS}/{SUBPROFILE_PROMPT}"), "Własny\n")

    def test_shared_block_change_renders_every_account_that_lists_it(self) -> None:
        preview, _ = self.save({"rodzaj": "blok", "nazwa": "block-a.md", "tresc": "Blok A v2\n"})
        self.assertEqual(preview["miejsca"], [MAIN])
        self.assertEqual(self.text(f"{PROMPTS}/common/block-a.md"), "Blok A v2\n")
        self.render.assert_called_once_with(self.k, self.u, MAIN)


class McpEditor(ScopeCase):
    def test_main_account_tools_are_saved_with_actual_keys_and_reverted(self) -> None:
        before = self.head()
        request = {"rodzaj": "mcp", "miejsce": MAIN, "mcp": ["mcp__alpha", "mcp__beta__tool"], "mcp_tylko_z_miejsca": True,
                   "programy": {"wszystkie": False, "dziedziny": ["code"], "programy": ["git"]}}
        preview, result = self.save(request)
        self.assertEqual(preview["pliki_zmienione"], [f"{USERS}/{MAIN_DIRECTORY}/tools.json"])
        tools = self.data(f"{USERS}/{MAIN_DIRECTORY}/tools.json")
        self.assertEqual(tools, {"mcp": ["mcp__alpha", "mcp__beta__tool"], "connectors": False, "mcp_only_from_profile": True,
                                 "programs": {"all": False, "categories": ["code"], "programs": ["git"]}})
        self.render.assert_called_once_with(self.k, self.u, MAIN)
        self.assertEqual(result["szczegoly"]["kontrola_bramy"]["kod"], 0)
        self.revert(result)
        self.assertEqual(self.data(f"{USERS}/{MAIN_DIRECTORY}/tools.json"), {"mcp": ["mcp__alpha"], "connectors": False})
        self.assertEqual(git(self.root, "diff", before, "HEAD", "--stat").strip(), "")
        self.assert_no_legacy_layout()

    def test_subprofile_tools_are_saved_and_reverted(self) -> None:
        before = self.head()
        preview, result = self.save({"rodzaj": "mcp", "miejsce": SUBPROFILE, "mcp": ["mcp__alpha"]})
        self.assertEqual(preview["pliki_zmienione"], [f"{USERS}/{SUBPROFILE_DIRECTORY}/tools.json"])
        self.assertEqual(self.data(f"{USERS}/{SUBPROFILE_DIRECTORY}/tools.json"), {"mcp": ["mcp__alpha"]})
        self.render.assert_called_with(self.k, self.u, SUBPROFILE)
        self.revert(result)
        self.assertEqual(git(self.root, "diff", before, "HEAD", "--stat").strip(), "")

    def test_unknown_server_is_refused_without_trace(self) -> None:
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview({"rodzaj": "mcp", "miejsce": MAIN, "mcp": ["mcp__gamma"]})
        self.assertIn("gamma", refused.exception.komunikat)
        self.assert_untouched(head)


class ServerPolicyEditor(ScopeCase):
    POLICY = "danaco-code-cli-config/managed/danaco-nexus/managed-settings.json"

    def test_policy_is_saved_validated_for_accounts_and_rendered_for_each_of_them(self) -> None:
        before = self.head()
        preview, result = self.save({"rodzaj": "polityka-serwera", "serwer": "danaco-nexus", "language": "english"})
        self.assertEqual(preview["miejsca"], [MAIN, SUBPROFILE])
        self.assertEqual(self.data(self.POLICY)["language"], "english")
        self.assertEqual([call.args[2] for call in self.render.call_args_list], [MAIN, SUBPROFILE])
        self.assertEqual(result["szczegoly"]["kontrola_bramy"]["kod"], 0)
        self.assertEqual(self.changed_in_head(), {self.POLICY})
        self.revert(result)
        self.assertEqual(self.data(self.POLICY)["language"], "polski")
        self.assertEqual(git(self.root, "diff", before, "HEAD", "--stat").strip(), "")
        self.assert_no_legacy_layout()

    def test_policy_change_is_refused_when_an_account_fails_validation(self) -> None:
        write_json(self.root / USERS / SUBPROFILE_DIRECTORY / "system-prompt.json", {"source": [], "layer": "x"})
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "podprofil z błędną instrukcją")
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview({"rodzaj": "polityka-serwera", "serwer": "danaco-nexus", "language": "english"})
        self.assertIn("kontroli walidatora", refused.exception.komunikat)
        self.assertIn("source albo layer", refused.exception.komunikat)
        self.assert_untouched(head)
        self.render.assert_not_called()


class CandidateRefusal(ScopeCase):
    def test_validator_refuses_invalid_candidate_and_leaves_no_trace(self) -> None:
        head = self.head()
        invalid = {f"{USERS}/{MAIN_DIRECTORY}/system-prompt.json": json.dumps({"source": ["a.md"], "layer": "x"})}
        with self.assertRaises(BladAkcji) as refused:
            config_account_write.check_scope(self.k, self.u, [MAIN_DIRECTORY], invalid)
        self.assertIn("kontroli walidatora", refused.exception.komunikat)
        self.assert_untouched(head)

    def test_failing_validator_stops_save_after_preview(self) -> None:
        preview = self.preview({"rodzaj": "instrukcja", "miejsce": MAIN, "tresc": "Nowa podstawa.\n"})
        validator = self.root / "danaco-code-cli-config/code-cli/config-validator/validate_config.py"
        validator.write_text("import sys\nprint('BŁĄD system-prompt.json: test')\nsys.exit(1)\n", encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "walidator próbny odrzuca")
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.commit(preview)
        self.assertIn("kontroli walidatora", refused.exception.komunikat)
        self.assertEqual(self.text(f"{PROMPTS}/{OWN_PROMPT}"), "Podstawa konta.\n")
        self.assert_untouched(head)
        self.render.assert_not_called()

    def test_failed_render_reverts_the_whole_change(self) -> None:
        tree = git(self.root, "rev-parse", "HEAD^{tree}").strip()
        self.render.return_value = (1, "render: błąd składania")
        with self.assertRaises(BladAkcji) as refused:
            self.save({"rodzaj": "mcp", "miejsce": MAIN, "mcp": ["mcp__alpha", "mcp__beta"]})
        self.assertIn("cofnięta", refused.exception.komunikat)
        self.assertEqual(git(self.root, "rev-parse", "HEAD^{tree}").strip(), tree)
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")
        self.gate.assert_not_called()

    def test_candidate_cannot_be_written_through_a_symlink_outside_the_trial_copy(self) -> None:
        outside = self.root.parent / "outside"
        outside.mkdir()
        (self.root / PROMPTS / "common/linked").symlink_to(outside)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "dowiązanie w katalogu instrukcji")
        config_account_write.check_scope(self.k, self.u, [MAIN_DIRECTORY], {f"{PROMPTS}/common/linked/x.md": "treść"})
        self.assertEqual(list(outside.iterdir()), [])


class NewProfile(ScopeCase):
    REQUEST = {"rodzaj": "nowe-miejsce", "szablon": "code-agent", "projekt": "lex", "miejsce": "asystent", "nazwa": "Asystent", "opis": "Opis asystenta.",
               "serwery": ["danaco-nexus"], "konto": "danaco-official"}
    DIRECTORY = f"{USERS}/danaco-official/asystent"

    def test_template_in_account_layout_is_listed(self) -> None:
        listed = config_new_profile.lista_szablonow(self.u)["szablony"]
        self.assertEqual([(s["nazwa"], s["polityka"], s["agenci"]) for s in listed], [("code-agent", True, ["helper"])])
        self.assertEqual([s["konta"] for s in listed], [True])

    def test_profile_is_created_from_template_in_account_directory(self) -> None:
        preview, result = self.save(self.REQUEST)
        created = {p.removeprefix(f"{self.DIRECTORY}/") for p in preview["pliki_zmienione"] if p.startswith(self.DIRECTORY)}
        self.assertEqual(created, {*account_files.ACTUAL_FILES, "README.md", "agents/helper.md"})
        account = self.data(f"{self.DIRECTORY}/account.json")
        self.assertEqual({k: account[k] for k in ("name", "description", "template", "servers", "profile", "account", "stage", "sudo")},
                         {"name": "Asystent", "description": "Opis asystenta.", "template": "code-agent", "servers": ["danaco-nexus"], "profile": "lex/asystent",
                          "account": "danaco-official", "stage": "production", "sudo": "none"})
        self.assertEqual(account["scope"], {"level": "project"})
        self.assertEqual(account["memory"], {"days": 30, "automatic": False})
        self.assertEqual(self.data(f"{self.DIRECTORY}/system-prompt.json"), {"source": ["lex/asystent/system-prompt.md"]})
        self.assertEqual(self.text(f"{PROMPTS}/lex/asystent/system-prompt.md"), "Wspólna podstawa.\n")
        self.assertIn("| `asystent/` |", self.text(f"{USERS}/danaco-official/README.md"))
        self.assertIn("| `asystent/` |", self.text(f"{PROMPTS}/lex/README.md"))
        self.assertEqual(config_git.katalog_konta("lex", "asystent"), "danaco-official/asystent")
        self.render.assert_called_once_with(self.k, self.u, "lex/asystent")
        self.assertEqual(result["szczegoly"]["kontrola_bramy"]["kod"], 0)
        self.assertIn("lex/asystent", __import__("danaco_diagnostic.config_scope", fromlist=["x"]).miejsca_nowego_ukladu(self.u))
        self.assert_no_legacy_layout()

    def test_creation_is_not_reverted_by_the_panel(self) -> None:
        _, result = self.save(self.REQUEST)
        with self.assertRaises(BladAkcji) as refused:
            self.revert(result)
        self.assertIn("Założenia miejsca", refused.exception.komunikat)

    def test_existing_profile_name_is_refused(self) -> None:
        self.save(self.REQUEST)
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview(self.REQUEST)
        self.assertIn("już istnieje", refused.exception.komunikat)
        self.assert_untouched(head)

    def test_template_without_required_file_is_refused_by_the_validator(self) -> None:
        (self.root / "danaco-code-cli-config/templates/code-agent/tools.json").unlink()
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "szablon bez tools.json")
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview(self.REQUEST)
        self.assertIn("brak wymaganego pliku", refused.exception.komunikat)
        self.assert_untouched(head)
        self.assertFalse((self.root / self.DIRECTORY).exists())

    def test_other_server_profile_is_only_checked_not_rendered(self) -> None:
        request = {**self.REQUEST, "serwery": ["danaco-server"]}
        preview, _ = self.save(request)
        self.assertEqual(preview["miejsca"], [])
        self.render.assert_not_called()
        self.assertTrue((self.root / self.DIRECTORY / "account.json").is_file())

    def test_sudo_switch_maps_on_to_full_and_off_or_missing_to_none(self) -> None:
        for index, (given, expected) in enumerate(((True, "full"), (False, "none"), (None, "none"))):
            request = {**self.REQUEST, "miejsce": f"profil-{index}"}
            if given is not None:
                request["sudo"] = given
            preview, _ = self.save(request)
            self.assertEqual(self.data(f"{USERS}/danaco-official/profil-{index}/account.json")["sudo"], expected, msg=str(given))
            self.assertEqual(preview["ryzyko"]["poziom"], "wysokie" if given else "srednie")

    def test_sudo_from_template_is_kept_without_the_switch_and_overridden_by_it(self) -> None:
        template = self.root / "danaco-code-cli-config/templates/code-agent/account.json"
        write_json(template, {**json.loads(template.read_text(encoding="utf-8")), "sudo": "full"})
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "szablon z sudo full")
        self.save({**self.REQUEST, "miejsce": "bez-pola"})
        self.assertEqual(self.data(f"{USERS}/danaco-official/bez-pola/account.json")["sudo"], "full")
        self.save({**self.REQUEST, "miejsce": "z-polem", "sudo": False})
        self.assertEqual(self.data(f"{USERS}/danaco-official/z-polem/account.json")["sudo"], "none")

    def test_sudo_must_be_boolean(self) -> None:
        head = self.head()
        for value in ("full", "none", 1, "tak"):
            with self.assertRaises(BladAkcji, msg=str(value)) as refused:
                self.preview({**self.REQUEST, "sudo": value})
            self.assertIn("sudo", refused.exception.komunikat)
        self.assert_untouched(head)

    def test_new_top_level_account_has_its_own_account_json_and_no_parent(self) -> None:
        request = {**self.REQUEST, "wariant": "konto", "konto": "danaco-nowe-konto", "sudo": True}
        directory = f"{USERS}/danaco-nowe-konto"
        preview, result = self.save(request)
        created = {p.removeprefix(f"{directory}/") for p in preview["pliki_zmienione"] if p.startswith(directory + "/")}
        self.assertEqual(created, {*account_files.ACTUAL_FILES, "README.md", "agents/helper.md"})
        account = self.data(f"{directory}/account.json")
        self.assertEqual({k: account[k] for k in ("name", "template", "servers", "profile", "account", "sudo")},
                         {"name": "Asystent", "template": "code-agent", "servers": ["danaco-nexus"], "profile": "lex/asystent", "account": "danaco-nowe-konto", "sudo": "full"})
        self.assertFalse((self.root / directory / "asystent").exists())
        self.assertEqual(self.data(f"{directory}/system-prompt.json"), {"source": ["lex/asystent/system-prompt.md"]})
        self.assertEqual(self.text(f"{PROMPTS}/lex/asystent/system-prompt.md"), "Wspólna podstawa.\n")
        self.assertIn("danaco-nowe-konto", self.text(f"{directory}/README.md"))
        self.assertEqual(config_git.katalog_konta("lex", "asystent"), "danaco-nowe-konto")
        self.render.assert_called_once_with(self.k, self.u, "lex/asystent")
        self.assertEqual(result["szczegoly"]["kontrola_bramy"]["kod"], 0)
        self.assertTrue(any("Wykaz kont" in note for note in preview["uwagi"]))
        self.assertEqual(self.changed_in_head() - {p for p in self.changed_in_head() if p.startswith(directory + "/") or p.startswith(f"{PROMPTS}/lex/")}, set())
        self.assert_no_legacy_layout()

    def test_podprofile_variant_stays_the_default(self) -> None:
        preview, _ = self.save({**self.REQUEST, "wariant": "podprofil"})
        self.assertTrue(any(p.startswith(self.DIRECTORY) for p in preview["pliki_zmienione"]))
        self.assertEqual(config_git.katalog_konta("lex", "asystent"), "danaco-official/asystent")

    def test_top_level_account_refusals(self) -> None:
        head = self.head()
        for request, fragment in (({"wariant": "konto", "konto": "danaco-official"}, "już istnieje"), ({"wariant": "konto", "konto": "danaco-nexus-agent"}, "już istnieje"),
                                  ({"wariant": "nowe"}, "Wariant")):
            with self.assertRaises(BladAkcji, msg=str(request)) as refused:
                self.preview({**self.REQUEST, **request})
            self.assertIn(fragment, refused.exception.komunikat)
        self.assert_untouched(head)

    def test_top_level_account_without_system_account_is_refused(self) -> None:
        self.enterContext(mock.patch.object(config_new_profile.pwd, "getpwnam", side_effect=KeyError("nie ma")))
        with self.assertRaises(BladAkcji) as refused:
            self.preview({**self.REQUEST, "wariant": "konto", "konto": "danaco-nowe-konto"})
        self.assertIn("Konta „danaco-nowe-konto” nie ma", refused.exception.komunikat)

    def test_new_place_allow_list_covers_top_level_account_files_only_in_the_account_directory(self) -> None:
        from danaco_diagnostic import config_scope
        for path in (*(f"{USERS}/nowe-konto/{n}" for n in (*account_files.ACTUAL_FILES, "README.md", "agents/helper.md")), f"{USERS}/nowe-konto/asystent/account.json"):
            config_scope.sprawdz_sciezke("nowe-miejsce", path)
        for path in (f"{USERS}/nowe-konto/other.json", f"{USERS}/nowe-konto/agents/a/b.md", f"{USERS}/nowe-konto/../x/account.json", f"{USERS}/account.json"):
            with self.assertRaises(BladAkcji, msg=path):
                config_scope.sprawdz_sciezke("nowe-miejsce", path)


class Routing(ScopeCase):
    """Konto przechodzi walidator i render obecnego układu; miejsce dawnego układu zostaje na dawnej drodze (próba składania w kopii repozytorium)."""

    def setUp(self) -> None:
        super().setUp()
        write_json(self.root / "danaco-code-cli-config/danaco-lex-config/ai/profile.json", {"nazwa": "Dawne", "serwery": ["danaco-nexus"]})
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "dawne miejsce")
        self.legacy = "lex/ai"

    def test_probe_sends_each_place_to_its_own_check(self) -> None:
        with mock.patch.object(resources.config_proba, "proba_miejsc", return_value={self.legacy: {"instructions.txt": "x"}}) as probe, \
                mock.patch.object(config_account_write, "check_scope") as scope:
            composed, _ = resources._proba(self.k, self.u, {f"{PROMPTS}/common/block-a.md": "Blok\n"}, {}, [self.legacy, MAIN], None)
        self.assertEqual(probe.call_args.args[3], [self.legacy])
        self.assertEqual(scope.call_args.args[2], [MAIN_DIRECTORY])
        self.assertEqual(sorted(composed), sorted([self.legacy, MAIN]))

    def test_render_uses_one_program_contract_and_the_gate_only_for_accounts(self) -> None:
        with mock.patch.object(resources, "uruchom_poza_sandbox", return_value=(0, "ok")) as legacy:
            composed, failed, _ = resources._zloz_miejsca(self.k, self.u, [self.legacy, MAIN])
        self.assertEqual((composed, failed), ([self.legacy, MAIN], None))
        self.assertEqual(legacy.call_args.args[1], [str(self.u.danaco_config.program), "--server", "danaco-nexus", "render", self.legacy])
        self.render.assert_called_once_with(self.k, self.u, MAIN)

    def test_legacy_only_commit_does_not_run_the_account_gate(self) -> None:
        with mock.patch.object(resources, "uruchom_poza_sandbox", return_value=(0, "ok")):
            result = resources.zatwierdz_i_zloz(self.k, self.u, "blok", "block-b.md", {f"{PROMPTS}/common/block-b.md": "B2\n"}, [self.legacy], "Danaco Config: test", "agent", {})
        self.assertNotIn("kontrola_bramy", result)
        self.gate.assert_not_called()
        self.render.assert_not_called()


SOURCE = Path("/danaco-nexus/danaco-config")


@unittest.skipUnless((SOURCE / ".git").is_dir() and (SOURCE / USERS / "danaco-nexus-agent" / "translator" / "account.json").is_file(),
                     "brak repozytorium danaco-config w obecnym układzie")
class CloneScope(ScopeCase):
    """Klon prawdziwego repozytorium danaco-config: pliki wytworzone przez edytory przechodzą prawdziwy walidator źródeł."""

    PROFILE = "nexus/translator"
    DIRECTORY = "danaco-nexus-agent/translator"

    def populate(self) -> None:
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(SOURCE), str(self.root)], check=True, capture_output=True)
        git(self.root, "checkout", "-q", "-B", "main")

    def test_instruction_text_passes_the_real_validator_and_is_reverted(self) -> None:
        prompt = f"{PROMPTS}/nexus/translator/system-prompt.md"
        before_text, before = self.text(prompt), self.head()
        preview, result = self.save({"rodzaj": "instrukcja", "miejsce": self.PROFILE, "tresc": before_text.rstrip("\n") + "\nDopisek próbny.\n"})
        self.assertEqual(preview["pliki_zmienione"], [prompt])
        self.assertTrue(self.text(prompt).endswith("Dopisek próbny.\n"))
        self.revert(result)
        self.assertEqual(self.text(prompt), before_text)
        self.assertEqual(git(self.root, "diff", before, "HEAD", "--stat").strip(), "")

    def test_tools_pass_the_real_validator_and_are_reverted(self) -> None:
        tools_path = f"{USERS}/{self.DIRECTORY}/tools.json"
        before = self.head()
        current = self.data(tools_path).get("mcp_only_from_profile", False)
        _, result = self.save({"rodzaj": "mcp", "miejsce": self.PROFILE, "mcp_tylko_z_miejsca": not current})
        self.assertEqual(self.data(tools_path)["mcp_only_from_profile"], not current)
        self.revert(result)
        self.assertEqual(git(self.root, "diff", before, "HEAD", "--stat").strip(), "")

    def test_new_profile_from_every_template_is_created_or_refused_by_the_real_validator(self) -> None:
        """Szablon z danych repozytorium może być niezgodny z walidatorem (to dane szablonu, nie edytora): wtedy odmowa niesie komunikat walidatora
        i nie zostaje ślad; każdy szablon przechodzący walidator daje profil z dziewięcioma plikami obecnego układu."""
        templates = [s["nazwa"] for s in config_new_profile.lista_szablonow(self.u)["szablony"]]
        self.assertTrue(templates)
        created = refused_count = 0
        for template in templates:
            with self.subTest(template=template):
                request = {"rodzaj": "nowe-miejsce", "szablon": template, "projekt": "lex-test", "miejsce": "probe", "nazwa": "Próba", "opis": "Profil próbny.",
                           "serwery": ["danaco-nexus"], "konto": "danaco-nexus-agent"}
                head = self.head()
                try:
                    preview, _ = self.save(request)
                except BladAkcji as refused:
                    self.assertIn("kontroli walidatora", refused.komunikat)
                    self.assert_untouched(head)
                    refused_count += 1
                    continue
                created += 1
                directory = f"{USERS}/danaco-nexus-agent/probe"
                self.assertEqual(self.data(f"{directory}/account.json")["profile"], "lex-test/probe")
                self.assertTrue(all((self.root / directory / name).is_file() for name in account_files.ACTUAL_FILES))
                self.assertIn(f"{directory}/README.md", preview["pliki_zmienione"])
                git(self.root, "reset", "-q", "--hard", head)
                config_git.odswiez_konta(self.root)
        self.assertEqual(created + refused_count, len(templates))


if __name__ == "__main__":
    unittest.main()
