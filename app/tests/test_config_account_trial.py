"""Próba przepływu panelu na klonie prawdziwego repozytorium danaco-config (obecny układ kont): podgląd i zapis zmiennej w podprofilu i w koncie
głównym (wykaz w obu kopiach, postać maszynowa, environment.json w jednym zatwierdzeniu), walidator z kopii próbnej, cofnięcie mechanizmem panelu.
Render i brama są zastąpione (wymagają roota i katalogu wersji serwera); test pomija się, gdy repozytorium danaco-config jest niedostępne."""

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from danaco_diagnostic import config_account_write, config_git, config_write as zapis
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.settings import z_slownika

from .config_helpers import wykonawca_lokalny, zaufany_katalog_testu, zbuduj_magazyn

SOURCE = Path("/danaco-nexus/danaco-config")
SUBPROFILE = "danaco-official/subagent-general-danaco-official"
MAIN = "danaco-official/danaco-agent"
VARIABLE = "BASH_MAX_OUTPUT_LENGTH"


def git(root: Path, *arguments: str) -> str:
    return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True, check=True).stdout


@unittest.skipUnless((SOURCE / ".git").is_dir() and (SOURCE / "danaco-users-config" / "danaco-agent" / "account.json").is_file(),
                     "brak repozytorium danaco-config w obecnym układzie")
class AccountTrial(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        zaufany_katalog_testu(self)
        base = Path(self._tmp.name)
        self.root = base / "danaco-config"
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(SOURCE), str(self.root)], check=True, capture_output=True)
        git(self.root, "checkout", "-q", "-B", "main")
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
        patches = (mock.patch.object(config_account_write, "render_profile", return_value=(0, "render: zgodny")),
                   mock.patch.object(config_account_write, "gate_check", return_value={"kod": 0, "podsumowanie": "brama: 0 błędów", "wiersze": []}))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def environment(self, directory: str) -> dict:
        return json.loads((self.root / "danaco-users-config" / directory / "environment.json").read_text(encoding="utf-8"))["set"]

    def save(self, profile: str, value: str) -> dict:
        preview = zapis.przygotuj_propozycje(self.k, self.u, {"miejsce": profile, "autor": "agent", "pola": {f"code-cli:zmienna:{VARIABLE}": value}})
        result = zapis.zapisz(self.k, self.u, {"propozycja": preview["propozycja"], "miejsce": profile})
        return {"preview": preview, "result": result}

    def test_subprofile_variable_save_and_revert(self) -> None:
        before = git(self.root, "rev-parse", "HEAD").strip()
        outcome = self.save(SUBPROFILE, "4001")
        self.assertEqual(outcome["preview"]["pliki_zmienione"], ["environment.json"])
        self.assertEqual(self.environment("danaco-official/subagent-general")[VARIABLE], "4001")
        changed = git(self.root, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").split()
        self.assertEqual(set(changed), {"danaco-users-config/danaco-official/subagent-general/environment.json", *config_account_write.COMPANION_PATHS})
        machine = json.loads((self.root / config_account_write.MACHINE_INVENTORY_PATH).read_text(encoding="utf-8"))
        self.assertEqual(machine["variables"][VARIABLE]["values"]["danaco-official/subagent-general"], "4001")
        self.assertEqual(git(self.root, "log", "-1", "--format=%an").strip(), "Danaco Config (agent)")
        self.assertEqual(outcome["result"]["szczegoly"]["kontrola_bramy"]["kod"], 0)
        commit = outcome["result"]["szczegoly"]["commit"]
        zapis.cofnij(self.k, self.u, {"commit": commit})
        self.assertEqual(self.environment("danaco-official/subagent-general")[VARIABLE], "4000")
        self.assertEqual(git(self.root, "diff", before, "HEAD", "--stat").strip(), "")

    def test_main_account_variable_updates_inventory_in_one_commit(self) -> None:
        outcome = self.save(MAIN, "4002")
        changed = set(git(self.root, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").split())
        self.assertEqual(changed, {"danaco-users-config/danaco-agent/environment.json", *config_account_write.COMPANION_PATHS})
        official = (self.root / config_account_write.INVENTORY_PATHS[0]).read_text(encoding="utf-8")
        self.assertEqual(official, (self.root / config_account_write.INVENTORY_PATHS[1]).read_text(encoding="utf-8"))
        machine = json.loads((self.root / config_account_write.MACHINE_INVENTORY_PATH).read_text(encoding="utf-8"))
        self.assertEqual(machine["variables"][VARIABLE]["values"]["danaco-agent"], "4002")
        self.assertEqual(machine["variables"][VARIABLE]["values"]["danaco-official"], "4000")
        check = subprocess.run(["/usr/bin/python3", "-I", str(self.root / "danaco-code-cli-config/variables/build_variables.py"), "--check"],
                               capture_output=True, text=True, check=False)
        self.assertEqual(check.returncode, 0, check.stderr)
        zapis.cofnij(self.k, self.u, {"commit": outcome["result"]["szczegoly"]["commit"]})
        self.assertEqual(self.environment("danaco-agent")[VARIABLE], "4000")
        self.assertEqual(json.loads((self.root / config_account_write.MACHINE_INVENTORY_PATH).read_text(encoding="utf-8"))["variables"][VARIABLE]["values"]["danaco-agent"], "4000")


if __name__ == "__main__":
    unittest.main()
