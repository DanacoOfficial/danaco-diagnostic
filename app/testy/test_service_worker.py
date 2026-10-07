"""Skrypt service workera aplikacji (push, kliknięcie w powiadomienie, strona braku połączenia) w Node.js, bez przeglądarki."""

import shutil
import subprocess
import unittest
from pathlib import Path

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
SKRYPT = KATALOG_APLIKACJI / "szablon" / "aplikacja" / "service-worker.js"
SCENARIUSZ = Path(__file__).resolve().parent / "przegladarka" / "service-worker.cjs"


class TestSkryptuServiceWorkera(unittest.TestCase):
    def test_obsluga_zdarzen_workera(self) -> None:
        wezel = shutil.which("node")
        if wezel is None:
            self.skipTest("Brak programu node.")
        wynik = subprocess.run([wezel, str(SCENARIUSZ), str(SKRYPT)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)


if __name__ == "__main__":
    unittest.main()
