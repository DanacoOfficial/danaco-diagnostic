"""Edytor treści pięciu bloków warstwy konta (rodzaj `blok-warstwy`): odczyt bloków, edycja treści aktywnego pliku `-0` z cofnięciem, odmowy i ponowne
złożenie miejsc warstwy. Testy działają na drzewie syntetycznym (`config_scope_helpers`) z warstwami `danaco-agent` i `danaco-agent/subagent`; render i brama są
zastąpione, bo wymagają roota i katalogu wersji serwera."""

import json
import subprocess
import unittest

from danaco_diagnostic import config_account_files as account_files, config_layer_blocks, config_resources as resources, config_scope
from danaco_diagnostic.authentication import BladAkcji

from . import test_config_account_scope as scope_tests
from .config_account_helpers import PYTHON, run_git, write_account
from .config_scope_helpers import MAIN_DIRECTORY, write, write_json

PROMPTS = "danaco-system-prompt-config"
USERS = "danaco-users-config"
REGISTRY = "danaco-code-cli-config/code-cli/danaco-code-cli-variables.json"
ACCOUNT = "danaco-agent"
PLACE = "danaco-official/danaco-agent"
SUBAGENT_GENERAL = "danaco-official/subagent-general-danaco-agent"
SUBAGENT_RESEARCH = "danaco-official/subagent-research-danaco-agent"
MAIN = "danaco-official/danaco-official"
LAYER_FILES = {
    "01-directive/DNC-TEST.EN-0.hpp": "Dyrektywa EN.\n", "01-directive/DNC-TEST.PL-1.hpp": "Dyrektywa PL.\n", "01-directive/README.md": "# blok 1\n",
    "02-policy/policy-0.md": "Polityka.\n", "02-policy/policy-1.md": "Polityka stara.\n",
    "03-regulations-danaco-nexus/regulations-nexus-0.md": "Zasady nexus.\n", "03-regulations-danaco-server/regulations-server-0.md": "Zasady server.\n",
    "04-agent-report/empty-0.md": "", "05-reserved/empty-0.md": "",
}
SUBAGENT_FILES = {
    "01-directive/empty-0.md": "", "02-policy/empty-0.md": "", "03-regulations-danaco-nexus/empty-0.md": "", "03-regulations-danaco-server/empty-0.md": "",
    "04-agent-report/agent-report-0.md": "Raport podagenta.\n", "05-reserved/empty-0.md": "",
}


def block(data: dict, number: int, server: str | None = None) -> dict:
    return next(b for b in data["blocks"] if b["numer"] == number and b["serwer"] == server)


class LayerCase(scope_tests.ScopeCase):
    def populate(self) -> None:
        super().populate()
        users, prompts = self.root / USERS, self.root / PROMPTS
        for name, files in ((ACCOUNT, LAYER_FILES), (f"{ACCOUNT}/subagent", SUBAGENT_FILES)):
            for relative, content in files.items():
                write(prompts / name / relative, content)
        for subprofile in ("subagent-general", "subagent-research"):
            write_account(users / ACCOUNT / subprofile, f"danaco-official/{subprofile}-{ACCOUNT}", ACCOUNT, {"CLAUDE_X": "4000", "CLAUDE_Y": "a"})
            write_json(users / ACCOUNT / subprofile / "system-prompt.json", {"layer": "<account>/subagent"})
            write_json(users / ACCOUNT / subprofile / "tools.json", {"mcp": []})
        run_git(self.root, "add", "-A")
        run_git(self.root, "commit", "-q", "-m", "warstwy: bloki konta i podagentów")

    def set_registry(self, variables: dict) -> None:
        """Rejestr programów z podanymi zmiennymi; walidator próbny wymaga dla każdej z nich wiersza w sekcji 4 wykazu (obie kopie, postać maszynowa przebudowana)."""
        rows = [f"| `{name}` | tekst | — | — | Opis. | `ignore` | — | Uzasadnienie. | czytnik | — | — |" for name in variables]
        for relative in account_files.INVENTORY_PATHS:
            lines = (self.root / relative).read_text(encoding="utf-8").split("\n")
            position = next(number for number, line in enumerate(lines) if line.startswith("| `DCC_LIMIT`"))
            (self.root / relative).write_text("\n".join(lines[:position + 1] + rows + lines[position + 1:]), encoding="utf-8")
        write_json(self.root / REGISTRY, {"variables": variables})
        subprocess.run([PYTHON, "-I", str(self.root / "danaco-code-cli-config/variables/build_variables.py")], check=True, capture_output=True)
        scope_tests.git(self.root, "add", "-A")
        scope_tests.git(self.root, "commit", "-q", "-m", "rejestr: zmienne warstwy")

    def request(self, number: int, content: str, **extra: object) -> dict:
        return {"rodzaj": "blok-warstwy", "miejsce": PLACE, "numer": number, "tresc": content, **extra}

    def active(self, number: int, server: str | None = None, place: str = PLACE) -> dict:
        return block(config_layer_blocks.odczytaj_bloki_warstwy(self.u, place), number, server)


class ReadBlocks(LayerCase):
    def test_layer_account_has_five_numbers_and_block_three_per_server(self) -> None:
        data = config_layer_blocks.odczytaj_bloki_warstwy(self.u, PLACE)
        self.assertEqual((data["account"], data["layer_template"], data["layer"], data["layer_directory"]), (ACCOUNT, "<account>", ACCOUNT, f"{PROMPTS}/{ACCOUNT}"))
        self.assertEqual(data["servers"], ["danaco-server", "danaco-nexus"])
        self.assertEqual(data["places"], [PLACE])
        self.assertEqual([(b["numer"], b["serwer"]) for b in data["blocks"]],
                         [(1, None), (2, None), (3, "danaco-server"), (3, "danaco-nexus"), (4, None), (5, None)])
        self.assertEqual(sorted({b["numer"] for b in data["blocks"]}), [1, 2, 3, 4, 5])
        self.assertEqual([b["katalog"] for b in data["blocks"]], ["01-directive", "02-policy", "03-regulations-danaco-server", "03-regulations-danaco-nexus", "04-agent-report", "05-reserved"])
        self.assertTrue(all(b["zaladowany"] is True for b in data["blocks"]))

    def test_active_file_content_variants_and_version_marker_are_read(self) -> None:
        first = self.active(1)
        self.assertEqual(first["aktywny_plik"], f"{PROMPTS}/{ACCOUNT}/01-directive/DNC-TEST.EN-0.hpp")
        self.assertEqual((first["tresc"], first["editable"], first["error"], first["exists"]), ("Dyrektywa EN.\n", True, None, True))
        self.assertEqual([(w["name"], w["state"]) for w in first["warianty"]], [("DNC-TEST.EN-0.hpp", "-0"), ("DNC-TEST.PL-1.hpp", "-1"), ("README.md", None)])
        self.assertEqual(first["baza"], config_scope.wersja_plikow(self.u, [first["aktywny_plik"]]))
        self.assertEqual([(w["name"], w["state"]) for w in self.active(2)["warianty"]], [("policy-0.md", "-0"), ("policy-1.md", "-1")])
        self.assertEqual(self.active(3, "danaco-nexus")["tresc"], "Zasady nexus.\n")
        self.assertEqual(self.active(3, "danaco-server")["tresc"], "Zasady server.\n")
        self.assertEqual(self.active(4)["tresc"], "")

    def test_version_marker_changes_with_the_active_file(self) -> None:
        before = self.active(2)["baza"]
        (self.root / self.active(2)["aktywny_plik"]).write_text("Inna treść.\n", encoding="utf-8")
        self.assertNotEqual(self.active(2)["baza"], before)

    def test_load_switch_and_directory_names_come_from_the_registry(self) -> None:
        self.set_registry({
            "DANACO_CODE_CLI_SYSTEM_PROMPT_BLOCK_2_LOAD": {"value": False, "default": True},
            "DANACO_CODE_CLI_SYSTEM_PROMPT_BLOCK_4_LOAD": {"value": None, "default": "false"},
            "DANACO_CODE_CLI_SYSTEM_PROMPT_BLOCK_5_LOAD": {"value": "banan", "default": True},
            "DANACO_CODE_CLI_SYSTEM_PROMPT_DIR_5": {"value": None, "default": "02-policy"},
        })
        data = config_layer_blocks.odczytaj_bloki_warstwy(self.u, PLACE)
        self.assertEqual([block(data, n)["zaladowany"] for n in (1, 2, 4, 5)], [True, False, False, None])
        self.assertEqual(block(data, 5)["katalog"], "02-policy")
        self.assertEqual(block(data, 5)["load_variable"], "DANACO_CODE_CLI_SYSTEM_PROMPT_BLOCK_5_LOAD")

    def test_block_without_active_file_and_with_two_active_files_are_reported(self) -> None:
        (self.root / PROMPTS / ACCOUNT / "05-reserved/empty-0.md").rename(self.root / PROMPTS / ACCOUNT / "05-reserved/empty-1.md")
        write(self.root / PROMPTS / ACCOUNT / "02-policy/second-0.md", "Drugi aktywny.\n")
        data = config_layer_blocks.odczytaj_bloki_warstwy(self.u, PLACE)
        self.assertEqual((block(data, 5)["aktywny_plik"], block(data, 5)["error"], block(data, 5)["editable"]), (None, None, False))
        self.assertIn("więcej niż jeden plik z końcówką -0", block(data, 2)["error"])
        self.assertIsNone(block(data, 2)["aktywny_plik"])

    def test_missing_block_directory_is_reported_without_failing_the_read(self) -> None:
        (self.root / PROMPTS / ACCOUNT / "05-reserved/empty-0.md").unlink()
        (self.root / PROMPTS / ACCOUNT / "05-reserved").rmdir()
        data = config_layer_blocks.odczytaj_bloki_warstwy(self.u, PLACE)
        self.assertIn("Brak katalogu bloku", block(data, 5)["error"])
        self.assertFalse(block(data, 5)["exists"])

    def test_subagent_layer_resolves_account_placeholder(self) -> None:
        data = config_layer_blocks.odczytaj_bloki_warstwy(self.u, SUBAGENT_GENERAL)
        self.assertEqual((data["layer_template"], data["layer"]), ("<account>/subagent", f"{ACCOUNT}/subagent"))
        self.assertEqual(data["places"], sorted([SUBAGENT_GENERAL, SUBAGENT_RESEARCH]))
        self.assertEqual(block(data, 4)["aktywny_plik"], f"{PROMPTS}/{ACCOUNT}/subagent/04-agent-report/agent-report-0.md")

    def test_layer_list_has_only_places_with_layer(self) -> None:
        places = {p["id"]: p for p in config_layer_blocks.list_layers(self.u)["places"]}
        self.assertEqual(set(places), {PLACE, SUBAGENT_GENERAL, SUBAGENT_RESEARCH})
        self.assertEqual((places[PLACE]["layer"], places[SUBAGENT_RESEARCH]["layer"]), (ACCOUNT, f"{ACCOUNT}/subagent"))

    def test_account_without_layer_is_refused(self) -> None:
        for place in (MAIN, "danaco-official/subagent-general-danaco-official"):
            with self.assertRaises(BladAkcji, msg=place) as refused:
                config_layer_blocks.odczytaj_bloki_warstwy(self.u, place)
            self.assertIn("to nie jest konto warstwy", refused.exception.komunikat.lower())
        for place in ("brak", "a/b/c", None, "danaco-official/nie-ma"):
            with self.assertRaises(BladAkcji, msg=str(place)):
                config_layer_blocks.odczytaj_bloki_warstwy(self.u, place)

    def test_registry_root_other_than_prompt_directory_is_refused(self) -> None:
        self.set_registry({"DANACO_CODE_CLI_SYSTEM_PROMPT_ROOT": {"value": "inny-katalog", "default": "danaco-system-prompt-config"}})
        with self.assertRaises(BladAkcji) as refused:
            config_layer_blocks.odczytaj_bloki_warstwy(self.u, PLACE)
        self.assertIn("DANACO_CODE_CLI_SYSTEM_PROMPT_ROOT", refused.exception.komunikat)


class EditBlocks(LayerCase):
    def test_active_file_content_is_saved_rendered_and_reverted(self) -> None:
        before = self.head()
        path = f"{PROMPTS}/{ACCOUNT}/02-policy/policy-0.md"
        preview, result = self.save(self.request(2, "Nowa polityka.\n", baza=self.active(2)["baza"]))
        self.assertEqual((preview["rodzaj"], preview["zakres"], preview["pliki_zmienione"], preview["miejsca"]), ("blok-warstwy", ACCOUNT, [path], [PLACE]))
        self.assertEqual(preview["ryzyko"]["poziom"], "wysokie")
        self.assertEqual(self.text(path), "Nowa polityka.\n")
        self.assertEqual(self.text(f"{PROMPTS}/{ACCOUNT}/02-policy/policy-1.md"), "Polityka stara.\n")
        self.assertEqual(self.changed_in_head(), {path})
        self.render.assert_called_once_with(self.k, self.u, PLACE)
        self.assertEqual(result["szczegoly"]["zlozone_miejsca"], [PLACE])
        self.assertEqual(result["szczegoly"]["kontrola_bramy"]["kod"], 0)
        self.revert(result)
        self.assertEqual(self.text(path), "Polityka.\n")
        self.assertEqual(scope_tests.git(self.root, "diff", before, "HEAD", "--stat").strip(), "")
        self.assertEqual(config_resources_places(self.u, ACCOUNT), [PLACE])

    def test_edit_keeps_hpp_file_and_other_files_untouched(self) -> None:
        path = f"{PROMPTS}/{ACCOUNT}/01-directive/DNC-TEST.EN-0.hpp"
        preview, _ = self.save(self.request(1, "// nowy nagłówek\r\n#define X 1"))
        self.assertEqual(preview["pliki_zmienione"], [path])
        self.assertEqual(self.text(path), "// nowy nagłówek\n#define X 1\n")
        self.assertEqual(self.text(f"{PROMPTS}/{ACCOUNT}/01-directive/DNC-TEST.PL-1.hpp"), "Dyrektywa PL.\n")
        self.assertEqual(self.text(f"{PROMPTS}/{ACCOUNT}/01-directive/README.md"), "# blok 1\n")

    def test_block_three_is_edited_per_server(self) -> None:
        nexus = f"{PROMPTS}/{ACCOUNT}/03-regulations-danaco-nexus/regulations-nexus-0.md"
        preview, _ = self.save(self.request(3, "Zasady nexus v2.\n", serwer="danaco-nexus"))
        self.assertEqual(preview["pliki_zmienione"], [nexus])
        self.assertEqual(self.text(f"{PROMPTS}/{ACCOUNT}/03-regulations-danaco-server/regulations-server-0.md"), "Zasady server.\n")
        self.assertTrue(any("serwera danaco-nexus" in note for note in preview["uwagi"]))
        head = self.head()
        for server in (None, "danaco-inny", 3):
            with self.assertRaises(BladAkcji, msg=str(server)) as refused:
                self.preview(self.request(3, "Inne.\n", serwer=server))
            self.assertIn("osobny katalog dla każdego serwera", refused.exception.komunikat)
        self.assert_untouched(head)

    def test_every_place_of_the_layer_is_rendered(self) -> None:
        request = {"rodzaj": "blok-warstwy", "miejsce": SUBAGENT_GENERAL, "numer": 4, "tresc": "Raport v2.\n"}
        preview, result = self.save(request)
        self.assertEqual((preview["zakres"], preview["miejsca"], preview["miejsca_sprawdzone"]), (f"{ACCOUNT}/subagent", sorted([SUBAGENT_GENERAL, SUBAGENT_RESEARCH]), sorted([SUBAGENT_GENERAL, SUBAGENT_RESEARCH])))
        self.assertEqual([call.args[2] for call in self.render.call_args_list], sorted([SUBAGENT_GENERAL, SUBAGENT_RESEARCH]))
        self.assertEqual(result["szczegoly"]["zlozone_miejsca"], sorted([SUBAGENT_GENERAL, SUBAGENT_RESEARCH]))
        self.assertEqual(self.text(f"{PROMPTS}/{ACCOUNT}/subagent/04-agent-report/agent-report-0.md"), "Raport v2.\n")
        self.assertEqual(self.text(f"{PROMPTS}/{ACCOUNT}/04-agent-report/empty-0.md"), "")
        self.revert(result)
        self.assertEqual(self.render.call_count, 4)
        self.assertEqual(self.text(f"{PROMPTS}/{ACCOUNT}/subagent/04-agent-report/agent-report-0.md"), "Raport podagenta.\n")
        self.assertEqual(config_resources_places(self.u, f"{ACCOUNT}/subagent"), sorted([SUBAGENT_GENERAL, SUBAGENT_RESEARCH]))

    def test_account_without_layer_is_refused_without_trace(self) -> None:
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview({"rodzaj": "blok-warstwy", "miejsce": MAIN, "numer": 1, "tresc": "Treść"})
        self.assertIn("to nie jest konto warstwy", refused.exception.komunikat.lower())
        self.assert_untouched(head)
        self.render.assert_not_called()

    def test_unchanged_content_is_not_a_change(self) -> None:
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview(self.request(2, "Polityka.\n"))
        self.assertIn("niczego nie zmienia", refused.exception.komunikat)
        self.assert_untouched(head)

    def test_stale_version_marker_is_refused(self) -> None:
        marker = self.active(2)["baza"]
        (self.root / self.active(2)["aktywny_plik"]).write_text("Zmiana poza panelem.\n", encoding="utf-8")
        scope_tests.git(self.root, "add", "-A")
        scope_tests.git(self.root, "commit", "-q", "-m", "zmiana poza panelem")
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview(self.request(2, "Nowa polityka.\n", baza=marker))
        self.assertIn("zmienił się od chwili odczytu", refused.exception.komunikat)
        self.assert_untouched(head)

    def test_invalid_block_number_and_content_are_refused(self) -> None:
        head = self.head()
        for number in (0, 6, "1", 1.0, True, None):
            with self.assertRaises(BladAkcji, msg=repr(number)):
                self.preview(self.request(number, "Treść\n"))
        for content in (None, 5, "zły\x00znak", "x" * (config_scope.MAKS_TRESCI_B + 1)):
            with self.assertRaises(BladAkcji, msg=repr(content)[:20]):
                self.preview(self.request(2, content))
        self.assert_untouched(head)

    def test_block_without_active_file_is_not_created_or_switched(self) -> None:
        (self.root / PROMPTS / ACCOUNT / "05-reserved/empty-0.md").rename(self.root / PROMPTS / ACCOUNT / "05-reserved/empty-1.md")
        scope_tests.git(self.root, "add", "-A")
        scope_tests.git(self.root, "commit", "-q", "-m", "blok 5 bez aktywnego pliku")
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview(self.request(5, "Treść\n"))
        self.assertIn("nie ma aktywnego pliku", refused.exception.komunikat)
        self.assert_untouched(head)
        self.assertEqual(sorted(p.name for p in (self.root / PROMPTS / ACCOUNT / "05-reserved").iterdir()), ["empty-1.md"])

    def test_block_with_two_active_files_is_refused(self) -> None:
        write(self.root / PROMPTS / ACCOUNT / "02-policy/second-0.md", "Drugi aktywny.\n")
        scope_tests.git(self.root, "add", "-A")
        scope_tests.git(self.root, "commit", "-q", "-m", "dwa pliki aktywne")
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview(self.request(2, "Treść\n"))
        self.assertIn("więcej niż jeden plik z końcówką -0", refused.exception.komunikat)
        self.assert_untouched(head)

    def test_symlinked_active_file_is_refused(self) -> None:
        active = self.root / PROMPTS / ACCOUNT / "05-reserved/empty-0.md"
        active.unlink()
        active.symlink_to(self.root / PROMPTS / ACCOUNT / "04-agent-report/empty-0.md")
        scope_tests.git(self.root, "add", "-A")
        scope_tests.git(self.root, "commit", "-q", "-m", "blok 5 jako dowiązanie")
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview(self.request(5, "Treść\n"))
        self.assertIn("dowiązaniem", refused.exception.komunikat)
        self.assert_untouched(head)

    def test_layer_without_any_content_after_the_change_is_refused(self) -> None:
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.preview({"rodzaj": "blok-warstwy", "miejsce": SUBAGENT_GENERAL, "numer": 4, "tresc": "  \n"})
        self.assertIn("nie miałaby treści", refused.exception.komunikat)
        self.assert_untouched(head)

    def test_disabled_block_can_be_edited_with_a_note(self) -> None:
        self.set_registry({"DANACO_CODE_CLI_SYSTEM_PROMPT_BLOCK_2_LOAD": {"value": False}})
        preview = self.preview(self.request(2, "Polityka wyłączona.\n"))
        self.assertTrue(any("BLOCK_2_LOAD=false" in note for note in preview["uwagi"]))

    def test_registry_is_not_changed_by_this_editor(self) -> None:
        self.set_registry({"DANACO_CODE_CLI_SYSTEM_PROMPT_BLOCK_2_LOAD": {"value": False}})
        before = (self.root / REGISTRY).read_text(encoding="utf-8")
        self.save(self.request(1, "Dyrektywa v2.\n"))
        self.assertEqual((self.root / REGISTRY).read_text(encoding="utf-8"), before)
        self.assertEqual(json.loads(before)["variables"]["DANACO_CODE_CLI_SYSTEM_PROMPT_BLOCK_2_LOAD"]["value"], False)


class AllowedPaths(unittest.TestCase):
    ALLOWED = (
        f"{PROMPTS}/danaco-official/01-directive/DNC-SYS-DIR-2026-10-20-001.EN-0.hpp",
        f"{PROMPTS}/danaco-official/01-directive/DNC-SYS-DIR-2026-10-20-001.PL-1.hpp",
        f"{PROMPTS}/danaco-official/02-policy/DNC-SYS-PROMPT-POLICY-2026-10-25-003-0.md",
        f"{PROMPTS}/danaco-official/03-regulations-danaco-nexus/regulations-info-danaco-nexus-0.md",
        f"{PROMPTS}/danaco-official/subagent/04-agent-report/agent-report-0.md",
        f"{PROMPTS}/danaco-agent/05-reserved/empty-1.md",
    )
    REFUSED = (
        f"{PROMPTS}/common/block-a.md", f"{PROMPTS}/common/x-0.md", f"{PROMPTS}/danaco-official/01-directive/README.md",
        f"{PROMPTS}/danaco-official/01-directive/a-2.md", f"{PROMPTS}/danaco-official/01-directive/a-0", f"{PROMPTS}/danaco-official/01-directive/.hidden-0.md",
        f"{PROMPTS}/danaco-official/../danaco-agent/01-directive/a-0.md", f"{PROMPTS}/danaco-official/01-directive/../../x-0.md",
        f"/{PROMPTS}/danaco-official/01-directive/a-0.md", f"{PROMPTS}/danaco-official/01-directive/sub/a-0.md", f"{PROMPTS}/danaco-official/a-0.md",
        f"{PROMPTS}/danaco-official/subagent/a-0.md", f"{PROMPTS}/danaco-official/subagent/subagent/01-directive/a-0.md",
        f"{PROMPTS}/Danaco-Official/01-directive/a-0.md", f"{PROMPTS}/danaco-official/01-directive/a-0.md/", f"{PROMPTS}/danaco-official//01-directive/a-0.md",
        f"{USERS}/danaco-official/system-prompt.json", "danaco-server-config/rules/session-rules/danaco-nexus-source-0.md", f"{PROMPTS}/danaco-official/01-directive/a-0.md\n",
    )

    def test_layer_block_files_are_allowed(self) -> None:
        for path in self.ALLOWED:
            config_scope.sprawdz_sciezke("blok-warstwy", path)

    def test_files_outside_layer_block_directories_are_refused(self) -> None:
        for path in self.REFUSED:
            with self.assertRaises(BladAkcji, msg=path) as refused:
                config_scope.sprawdz_sciezke("blok-warstwy", path)
            self.assertEqual(refused.exception.kod, "cel-niedozwolony")

    def test_other_kinds_do_not_accept_layer_block_files(self) -> None:
        for kind in ("blok", "instrukcja", "zmienne-danaco"):
            with self.assertRaises(BladAkcji, msg=kind):
                config_scope.sprawdz_sciezke(kind, self.ALLOWED[0])

    def test_kind_label_and_registration(self) -> None:
        self.assertIn("blok-warstwy", config_scope.RODZAJE)
        self.assertEqual(resources.ETYKIETY_RODZAJOW["blok-warstwy"], "Blok warstwy konta")
        self.assertEqual(config_layer_blocks.KIND, "blok-warstwy")


def config_resources_places(u, identifier: str) -> list[str]:
    return resources.miejsca_zakresu(u, "blok-warstwy", identifier)


if __name__ == "__main__":
    unittest.main()
