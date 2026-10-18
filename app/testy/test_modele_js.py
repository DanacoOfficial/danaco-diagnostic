"""Logika widoków Danaco Config i repozytorium konfiguracji bez DOM (moduły `config-model`, `konfiguracja-model`, `roznice-model`): testy w Node (`node --test`)."""

import shutil
import subprocess
import unittest
from pathlib import Path

KATALOG_TESTOW_JS = Path(__file__).resolve().parent / "modele_js"
LIMIT_S = 120


class TestModeliJs(unittest.TestCase):
    def test_modele_widokow_w_node(self) -> None:
        wezel = shutil.which("node")
        if wezel is None:
            self.skipTest("Brak programu node.")
        # Node 22 traktuje argumenty `--test` jako wzorce plików (katalog nie jest rozwijany), a bez terminala wybiera reporter TAP,
        # więc pliki są wyliczane tu, a reporter `spec` wymuszany — to samo wyjście w Node 20 i 22.
        pliki = sorted(str(p) for p in KATALOG_TESTOW_JS.glob("*.test.mjs"))
        self.assertGreater(len(pliki), 0)
        wynik = subprocess.run([wezel, "--test", "--test-reporter=spec", *pliki], capture_output=True, text=True, timeout=LIMIT_S, check=False)
        self.assertEqual(wynik.returncode, 0, wynik.stdout[-4000:] + wynik.stderr[-2000:])
        self.assertRegex(wynik.stdout, r"ℹ fail 0")
        self.assertRegex(wynik.stdout, r"ℹ pass [1-9]\d*")


if __name__ == "__main__":
    unittest.main()
