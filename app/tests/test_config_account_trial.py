# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Próba przepływu panelu w obecnym układzie kont: podgląd i zapis zmiennej w podprofilu i w koncie głównym (wykaz w obu kopiach, postać maszynowa,
environment.json w jednym zatwierdzeniu), walidator z kopii próbnej, cofnięcie mechanizmem panelu, odmowy i wycofanie po nieudanym renderze.

Te same przypadki działają na dwóch drzewach: minimalnym drzewie syntetycznym (zawsze) i na klonie prawdziwego repozytorium danaco-config (pomijane, gdy
repozytorium jest niedostępne). Render i brama są zastąpione (wymagają roota i katalogu wersji serwera)."""

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from danaco_diagnostic import config_account_files as account_files, config_account_write, config_git, config_write as zapis
from danaco_diagnostic.authentication import BladAkcji
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.settings import z_slownika

from .config_account_helpers import PYTHON, build_synthetic_tree, edit_inventory_description
from .config_helpers import wykonawca_lokalny, zaufany_katalog_testu, zbuduj_magazyn

SOURCE = Path("/danaco-nexus/danaco-config")
SUBPROFILE = "danaco-official/subagent-general-danaco-official"
SUBPROFILE_DIRECTORY = "danaco-official/subagent-general"
MAIN = "danaco-official/danaco-official"
MAIN_DIRECTORY = "danaco-official"
COMPANIONS = account_files.COMPANION_PATHS


def git(root: Path, *arguments: str) -> str:
    return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True, check=True).stdout


def scoped(values: dict[str, str], scope: str) -> str:
    """Wartość zmiennej w zakresie konta głównego (wpis zakresu albo `all`)."""
    return values.get(scope, values.get("all"))


class FlowCases:
    """Przypadki wspólne dla obu drzew. Klasa pochodna ustawia w `setUp`: `root`, `variable` (liczbowa zmienna sekcji 3 wykazu, ustawiona w kontach),
    `range_variable` z `out_of_range` (zmienna Danaco z zakresem) oraz woła `configure`."""

    def configure(self, base: Path) -> None:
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
        # Patche wyłącznie przez `enterContext`: `mock.patch.stopall` zatrzymałby też globalny patch z `tests/__init__.py`.
        self.render = self.enterContext(mock.patch.object(config_account_write, "render_profile", return_value=(0, "render: zgodny")))
        self.enterContext(mock.patch.object(config_account_write, "gate_check", return_value={"kod": 0, "podsumowanie": "brama: 0 błędów", "wiersze": []}))

    # --- pomocnicze ---------------------------------------------------------------------------------------------------------------

    def environment(self, directory: str) -> dict[str, str]:
        return json.loads((self.root / "danaco-users-config" / directory / "environment.json").read_text(encoding="utf-8"))["set"]

    def machine(self) -> dict:
        return json.loads((self.root / account_files.MACHINE_INVENTORY_PATH).read_text(encoding="utf-8"))

    def head(self) -> str:
        return git(self.root, "rev-parse", "HEAD").strip()

    def build_check(self) -> subprocess.CompletedProcess:
        return subprocess.run([PYTHON, "-I", str(self.root / "danaco-code-cli-config/variables/build_variables.py"), "--check"], capture_output=True, text=True, check=False)

    def changed_in_head(self) -> set[str]:
        return set(git(self.root, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").split())

    def preview(self, profile: str, variable: str, value: str) -> dict:
        return zapis.przygotuj_propozycje(self.k, self.u, {"miejsce": profile, "autor": "agent", "pola": {f"code-cli:zmienna:{variable}": value}})

    def commit_preview(self, preview: dict, profile: str) -> dict:
        return zapis.zapisz(self.k, self.u, {"propozycja": preview["propozycja"], "miejsce": profile})

    def save(self, profile: str, value: str, variable: str | None = None) -> dict:
        preview = self.preview(profile, variable or self.variable, value)
        return {"preview": preview, "result": self.commit_preview(preview, profile)}

    def next_value(self, directory: str, delta: int) -> str:
        return str(int(self.environment(directory)[self.variable]) + delta)

    # --- zapis i cofnięcie ---------------------------------------------------------------------------------------------------------

    def test_subprofile_variable_save_and_revert(self) -> None:
        before = self.head()
        initial = self.environment(SUBPROFILE_DIRECTORY)[self.variable]
        value = self.next_value(SUBPROFILE_DIRECTORY, 1)
        outcome = self.save(SUBPROFILE, value)
        self.assertEqual(outcome["preview"]["pliki_zmienione"], ["environment.json", *sorted(COMPANIONS)])
        self.assertEqual(self.environment(SUBPROFILE_DIRECTORY)[self.variable], value)
        self.assertEqual(self.changed_in_head(), {f"danaco-users-config/{SUBPROFILE_DIRECTORY}/environment.json", *COMPANIONS})
        self.assertEqual(self.machine()["variables"][self.variable]["values"][SUBPROFILE_DIRECTORY], value)
        self.assertEqual(git(self.root, "log", "-1", "--format=%an").strip(), "Danaco Config (agent)")
        self.assertEqual(outcome["result"]["szczegoly"]["kontrola_bramy"]["kod"], 0)
        self.assertEqual(self.build_check().returncode, 0)
        zapis.cofnij(self.k, self.u, {"commit": outcome["result"]["szczegoly"]["commit"]})
        self.assertEqual(self.environment(SUBPROFILE_DIRECTORY)[self.variable], initial)
        self.assertEqual(git(self.root, "diff", before, "HEAD", "--stat").strip(), "")
        self.assertEqual(self.build_check().returncode, 0)

    def test_main_account_variable_updates_inventory_in_one_commit(self) -> None:
        initial = self.environment(MAIN_DIRECTORY)[self.variable]
        value = self.next_value(MAIN_DIRECTORY, 2)
        outcome = self.save(MAIN, value)
        self.assertEqual(self.changed_in_head(), {f"danaco-users-config/{MAIN_DIRECTORY}/environment.json", *COMPANIONS})
        values = self.machine()["variables"][self.variable]["values"]
        self.assertEqual(scoped(values, "danaco-official"), value)
        check = self.build_check()
        self.assertEqual(check.returncode, 0, check.stderr)
        zapis.cofnij(self.k, self.u, {"commit": outcome["result"]["szczegoly"]["commit"]})
        self.assertEqual(self.environment(MAIN_DIRECTORY)[self.variable], initial)
        self.assertEqual(scoped(self.machine()["variables"][self.variable]["values"], "danaco-official"), initial)
        self.assertEqual(self.build_check().returncode, 0)

    # --- K1: pliki towarzyszące liczone od nowa, mała propozycja i podgląd --------------------------------------------------------------

    def test_preview_and_proposal_hold_only_changes_and_changed_rows(self) -> None:
        value = self.next_value(MAIN_DIRECTORY, 1)
        preview = self.preview(MAIN, self.variable, value)
        for path in COMPANIONS:
            self.assertIn(path, preview["pliki_zmienione"])
            self.assertIn(path, preview["zlozone"])
        self.assertIn(value, preview["zlozone"][account_files.INVENTORY_PATHS[0]])
        self.assertLess(len(preview["zlozone"][account_files.INVENTORY_PATHS[0]]), 3000)
        self.assertLess(len(json.dumps(preview["zlozone"])), 60000)
        differences = {r["plik"]: r for r in preview["roznice_zlozone"]}
        self.assertIn(value, differences[account_files.MACHINE_INVENTORY_PATH]["roznice"])
        self.assertIn(value, differences[account_files.INVENTORY_PATHS[0]]["roznice"])
        proposal = zapis.wczytaj_propozycje(self.u, preview["propozycja"])
        self.assertNotIn("companions", proposal)
        self.assertEqual(proposal["variable_changes"], {self.variable: value})
        self.assertLess(len(json.dumps(proposal)), 150000)

    def test_inventory_commit_after_preview_invalidates_main_account_proposal(self) -> None:
        """Wykaz leży w katalogach kont głównych, więc jego zatwierdzenie zmienia też znacznik wersji konta: zapis jest odrzucony przed zmianą plików."""
        preview = self.preview(MAIN, self.variable, self.next_value(MAIN_DIRECTORY, 1))
        edit_inventory_description(self.root, self.variable)
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.commit_preview(preview, MAIN)
        self.assertEqual(refused.exception.kod, "cel-zmienil-sie")
        self.assertEqual(self.head(), head)

    def test_inventory_change_between_preview_and_save_is_kept(self) -> None:
        """Podprofil nie leży w katalogu wykazu, więc znacznik wersji się nie zmienia; pliki towarzyszące muszą być policzone od nowa przy zapisie."""
        value = self.next_value(SUBPROFILE_DIRECTORY, 1)
        preview = self.preview(SUBPROFILE, self.variable, value)
        edit_inventory_description(self.root, self.variable)
        self.commit_preview(preview, SUBPROFILE)
        inventory = (self.root / account_files.INVENTORY_PATHS[0]).read_text(encoding="utf-8")
        self.assertIn("Uzupełnienie testowe.", inventory)
        self.assertIn(f"`{value}`", inventory)
        self.assertTrue(any("Uzupełnienie testowe." in e["description"] for e in self.machine()["variables"].values()))
        check = self.build_check()
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_uncommitted_inventory_change_blocks_save_and_revert(self) -> None:
        preview = self.preview(MAIN, self.variable, self.next_value(MAIN_DIRECTORY, 1))
        path = self.root / account_files.INVENTORY_PATHS[0]
        original = path.read_text(encoding="utf-8")
        path.write_text(original + "\nRęczna zmiana poza panelem.\n", encoding="utf-8")
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            self.commit_preview(preview, MAIN)
        self.assertIn("poza panelem", refused.exception.komunikat)
        self.assertEqual(self.head(), head)
        with self.assertRaises(BladAkcji):
            config_git.sprawdz_stan_repozytorium(self.u, f"danaco-users-config/{SUBPROFILE_DIRECTORY}")
        path.write_text(original, encoding="utf-8")
        saved = self.commit_preview(preview, MAIN)
        path.write_text(path.read_text(encoding="utf-8") + "\nRęczna zmiana po zapisie.\n", encoding="utf-8")
        with self.assertRaises(BladAkcji) as refused_revert:
            zapis.cofnij(self.k, self.u, {"commit": saved["szczegoly"]["commit"]})
        self.assertIn("poza panelem", refused_revert.exception.komunikat)

    # --- odmowy -----------------------------------------------------------------------------------------------------------------

    def test_validator_refuses_out_of_range_value_without_trace(self) -> None:
        """Zmienne Danaco nie przechodzą przez katalog opcji Code CLI, więc kandydat jest składany wprost; kontrolę wykonuje walidator z kopii próbnej."""
        head = self.head()
        environment = {**self.environment(MAIN_DIRECTORY), self.range_variable: self.out_of_range}
        candidate = {"environment.json": account_files.serialize({"set": environment})}
        changes = config_account_write.variable_changes(self.u, MAIN_DIRECTORY, candidate)
        self.assertEqual(changes, {self.range_variable: self.out_of_range})
        companions = config_account_write.companion_files(self.u, MAIN_DIRECTORY, changes)
        with self.assertRaises(BladAkcji) as refused:
            config_account_write.check_candidate(self.k, self.u, MAIN_DIRECTORY, candidate, companions)
        self.assertIn("kontroli walidatora", refused.exception.komunikat)
        self.assertIn("zakresu", refused.exception.komunikat)
        self.assertEqual(self.head(), head)
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")

    def test_removing_main_account_variable_is_refused(self) -> None:
        environment = dict(self.environment(MAIN_DIRECTORY))
        del environment[self.variable]
        candidate = {"environment.json": account_files.serialize({"set": environment})}
        with self.assertRaises(BladAkcji) as refused:
            config_account_write.variable_changes(self.u, MAIN_DIRECTORY, candidate)
        self.assertIn(self.variable, refused.exception.komunikat)
        self.assertIn("nie usuwa", refused.exception.komunikat)

    def test_failed_render_reverts_whole_change_with_companions(self) -> None:
        tree = git(self.root, "rev-parse", "HEAD^{tree}").strip()
        self.render.return_value = (1, "render: błąd składania")
        with self.assertRaises(BladAkcji) as refused:
            self.save(MAIN, self.next_value(MAIN_DIRECTORY, 1))
        self.assertIn("cofnięta", refused.exception.komunikat)
        self.assertEqual(git(self.root, "rev-parse", "HEAD^{tree}").strip(), tree)
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")
        self.assertTrue(git(self.root, "log", "-1", "--format=%s").startswith("Danaco Config: cofnięcie zmiany"))
        self.assertEqual(self.build_check().returncode, 0)

    def test_revert_conflict_with_later_change_is_refused(self) -> None:
        first = self.save(MAIN, self.next_value(MAIN_DIRECTORY, 1))["result"]["szczegoly"]["commit"]
        self.save(MAIN, self.next_value(MAIN_DIRECTORY, 1))
        head = self.head()
        with self.assertRaises(BladAkcji) as refused:
            zapis.cofnij(self.k, self.u, {"commit": first})
        self.assertIn("późniejsze zmiany", refused.exception.komunikat)
        self.assertEqual(self.head(), head)
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")


class SyntheticAccountFlow(FlowCases, unittest.TestCase):
    """Minimalne drzewo syntetyczne: uruchamiane zawsze, bez repozytorium danaco-config."""

    variable = "CLAUDE_X"
    range_variable = "DCC_LIMIT"
    out_of_range = "99"

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.root = base / "danaco-config"
        self.root.mkdir()
        build_synthetic_tree(self.root)
        self.configure(base)
        # Katalog opcji i tłumaczenie pól Code CLI mają własne testy; tu zmiana zmiennej jest składana wprost na environment.json konta.
        self.enterContext(mock.patch.object(zapis.config_katalog, "zbuduj", return_value={}))
        self.enterContext(mock.patch.object(zapis, "_pliki_zmian", side_effect=self.candidate_changes))

    def candidate_changes(self, u, projekt, miejsce, uklad, obraz, zmiany_pol, zmiany_tresci, katalog, poziomy=None):
        directory = config_account_write.account_directory(u, projekt, miejsce)
        data = json.loads((self.root / "danaco-users-config" / directory / "environment.json").read_text(encoding="utf-8"))
        roznice = []
        for field, value in zmiany_pol.items():
            name = field.removeprefix("code-cli:zmienna:")
            roznice.append({"pole": field, "etykieta": name, "bylo": data["set"].get(name), "jest": value})
            data["set"][name] = value
        return {"environment.json": account_files.serialize(data)}, roznice, []

    def test_unparsable_inventory_row_is_refusal_not_exception(self) -> None:
        for relative in account_files.INVENTORY_PATHS:
            path = self.root / relative
            path.write_text(path.read_text(encoding="utf-8").replace("| `4000` |", "| nieznany-zakres: `4000` |"), encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "wykaz z błędem")
        with self.assertRaises(BladAkcji) as refused:
            config_account_write.companion_files(self.u, MAIN_DIRECTORY, {self.variable: "4001"})
        self.assertEqual(refused.exception.kod, "cel-niedozwolony")
        self.assertIn("niepoprawny", refused.exception.komunikat)

    def test_companions_are_written_through_directories_without_symlinks(self) -> None:
        variables = self.root / "danaco-code-cli-config" / "variables"
        moved = self.root.parent / "outside-repository"
        variables.rename(moved)
        variables.symlink_to(moved)
        written: list[str] = []
        with self.assertRaises(BladAkcji):
            zapis._write_companions(self.u, {account_files.MACHINE_INVENTORY_PATH: "{}\n"}, written)
        self.assertEqual(written, [])
        self.assertNotEqual((moved / "code-cli-variables.json").read_text(encoding="utf-8"), "{}\n")

    def test_symlinked_companion_file_is_refused(self) -> None:
        path = self.root / account_files.MACHINE_INVENTORY_PATH
        target = self.root.parent / "target.json"
        target.write_text("{}\n", encoding="utf-8")
        path.unlink()
        path.symlink_to(target)
        with self.assertRaises(BladAkcji):
            zapis._write_companions(self.u, {account_files.MACHINE_INVENTORY_PATH: "nowe\n"}, [])
        self.assertEqual(target.read_text(encoding="utf-8"), "{}\n")


@unittest.skipUnless((SOURCE / ".git").is_dir() and (SOURCE / "danaco-users-config" / "danaco-official" / "account.json").is_file(),
                     "brak repozytorium danaco-config w obecnym układzie")
class CloneAccountFlow(FlowCases, unittest.TestCase):
    """Klon prawdziwego repozytorium danaco-config: prawdziwy katalog opcji, walidator i program wykazu; wartości wyjściowe są odczytywane z klonu."""

    variable = "BASH_MAX_OUTPUT_LENGTH"

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.root = base / "danaco-config"
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(SOURCE), str(self.root)], check=True, capture_output=True)
        git(self.root, "checkout", "-q", "-B", "main")
        self.configure(base)
        self.require_valid_baseline()
        if not self.variable_is_numeric(MAIN_DIRECTORY) or not self.variable_is_numeric(SUBPROFILE_DIRECTORY):
            self.skipTest(f"zmienna {self.variable} nie jest liczbą w kontach klonu")
        self.range_variable, self.out_of_range = self.find_range_variable()

    def require_valid_baseline(self) -> None:
        """Przypadki zakładają, że klon bez zmian przechodzi własny walidator. Gdy profile kont w danaco-config nie przechodzą walidatora
        tego samego repozytorium (rozjazd reguł walidatora z profilami poza tym programem), każdy zapis zostałby odrzucony niezależnie
        od sprawdzanego przepływu, więc klasa jest pomijana z pierwszymi błędami walidatora; przepływ sprawdza `SyntheticAccountFlow`."""
        validator = self.root / config_account_write.VALIDATOR
        directories = [str(self.root / account_files.ACCOUNTS_DIRECTORY / d) for d in (MAIN_DIRECTORY, SUBPROFILE_DIRECTORY)]
        result = subprocess.run([PYTHON, "-I", str(validator), "sources", *directories], capture_output=True, text=True, check=False)
        if result.returncode != 0:
            errors = [w.strip() for w in result.stdout.splitlines() if "BŁĄD" in w][:3]
            self.skipTest("klon danaco-config nie przechodzi własnego walidatora kont: " + "; ".join(errors))

    def variable_is_numeric(self, directory: str) -> bool:
        return self.environment(directory).get(self.variable, "").isdigit()

    def find_range_variable(self) -> tuple[str, str]:
        environment = self.environment(MAIN_DIRECTORY)
        for name, entry in self.machine()["variables"].items():
            if entry["section"] == "danaco" and entry["class"] == "set" and "range" in entry and name in environment:
                return name, str(entry["range"][1] + 1)
        self.skipTest("brak zmiennej Danaco z zakresem w koncie głównym klonu")


if __name__ == "__main__":
    unittest.main()
