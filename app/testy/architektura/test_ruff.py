"""Bramka lintera: `ruff check app` z regułami z `pyproject.toml` w korzeniu repozytorium.

Zapadka fali 1: błędy wolno zgłaszać tylko plikom z zamrożonej listy poniżej (cudze pliki, które naprawiają ich właściciele; po scaleniu
fali 1 lista ma być pusta); każdy nowy błąd to porażka testu. Bez programu `ruff` w `PATH` test jest pomijany — drugą bramką jest krok 0
narzędzia `danaco-diagnostic-wydanie`, który bez `ruff` przerywa wydanie."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

REPOZYTORIUM = Path(__file__).resolve().parents[3]
# (plik, reguła, właściciel naprawy): błędy `ruff check app` z początku fali 1 w plikach innych pakietów prac.
ZNANE_BLEDY = (
    ("app/danaco_diagnostic/config_mcp.py", "E741", "W07"),
    ("app/danaco_diagnostic/config_nowe_miejsce.py", "E741", "W07"),
    ("app/danaco_diagnostic/config_zapis.py", "F401", "W07"),
    ("app/danaco_diagnostic/danaco_too.py", "RUF100", "W08"),
    ("app/testy/test_config_code_cli_zapis.py", "F401", "W07"),
    ("app/testy/test_config_uklad_kont.py", "B017", "W07"),
    ("app/testy/test_danaco_too.py", "F401", "W08"),
    ("app/testy/test_danaco_too.py", "RUF100", "W08"),
    ("app/testy/test_serwer.py", "RUF100", "W03"),  # zbędny `noqa: N805` po dodaniu `per-file-ignores` dla testów
)


def bledy_ruff(program: str) -> set[tuple[str, str]]:
    wynik = subprocess.run([program, "check", "app", "--output-format", "json"], cwd=REPOZYTORIUM, capture_output=True, text=True, check=False)
    if wynik.returncode not in (0, 1):
        raise RuntimeError(f"ruff zakończył się kodem {wynik.returncode}: {wynik.stderr[-2000:]}")
    return {(Path(b["filename"]).resolve().relative_to(REPOZYTORIUM).as_posix(), b["code"]) for b in json.loads(wynik.stdout or "[]")}


class TestRuff(unittest.TestCase):
    def test_ruff_check_app_bez_nowych_bledow(self) -> None:
        program = shutil.which("ruff")
        if program is None:
            self.skipTest("Brak programu ruff w PATH.")
        znane = {(plik, kod) for plik, kod, _ in ZNANE_BLEDY}
        nowe = sorted(bledy_ruff(program) - znane)
        self.assertEqual(nowe, [], "Nowe błędy ruff (popraw je; w cudzym pliku — zgłoś właścicielowi):\n" + "\n".join(f"{plik}: {kod}" for plik, kod in nowe))

    def test_lista_znanych_bledow_wskazuje_istniejace_pliki(self) -> None:
        for plik, kod, wlasciciel in ZNANE_BLEDY:
            with self.subTest(plik=plik, kod=kod):
                self.assertTrue((REPOZYTORIUM / plik).is_file(), "plik z listy znanych błędów już nie istnieje — usuń wpis")
                self.assertRegex(wlasciciel, r"^W\d\d$")


if __name__ == "__main__":
    unittest.main()
