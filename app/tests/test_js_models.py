# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Logika widoków Danaco Config i repozytorium konfiguracji bez DOM (moduły `config-model`, `konfiguracja-model`, `roznice-model`): testy w Node (`node --test`)."""

import shutil
import subprocess
import unittest
from pathlib import Path

KATALOG_TESTOW_JS = Path(__file__).resolve().parent / "js_models"
LIMIT_S = 120


class TestModeliJs(unittest.TestCase):
    def test_modele_widokow_w_node(self) -> None:
        wezel = shutil.which("node")
        if wezel is None:
            self.skipTest("Brak programu node.")
        wynik = subprocess.run([wezel, "--test", str(KATALOG_TESTOW_JS)], capture_output=True, text=True, timeout=LIMIT_S, check=False)
        self.assertEqual(wynik.returncode, 0, wynik.stdout[-4000:] + wynik.stderr[-2000:])
        self.assertRegex(wynik.stdout, r"ℹ fail 0")
        self.assertRegex(wynik.stdout, r"ℹ pass [1-9]\d*")


if __name__ == "__main__":
    unittest.main()
