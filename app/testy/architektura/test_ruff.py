"""Bramka lintera: `ruff check app` z regułami z `pyproject.toml` w korzeniu repozytorium.

Zapadka fali 1: błędy wolno zgłaszać tylko plikom z zamrożonej listy `ruff-znane.json` (cudze pliki, które naprawiają ich
właściciele); każdy nowy błąd to porażka testu. Bez programu `ruff` w `PATH` test jest pomijany — drugą bramką jest krok 0
narzędzia `danaco-diagnostic-wydanie`, który bez `ruff` przerywa wydanie."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

REPOZYTORIUM = Path(__file__).resolve().parents[3]
ZNANE = Path(__file__).with_name("ruff-znane.json")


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
        znane = {(w["plik"], w["kod"]) for w in json.loads(ZNANE.read_text(encoding="utf-8"))["bledy"]}
        nowe = sorted(bledy_ruff(program) - znane)
        self.assertEqual(nowe, [], "Nowe błędy ruff (popraw je; w cudzym pliku — zgłoś właścicielowi):\n" + "\n".join(f"{plik}: {kod}" for plik, kod in nowe))

    def test_lista_znanych_bledow_wskazuje_istniejace_pliki(self) -> None:
        for wpis in json.loads(ZNANE.read_text(encoding="utf-8"))["bledy"]:
            with self.subTest(plik=wpis["plik"]):
                self.assertTrue((REPOZYTORIUM / wpis["plik"]).is_file(), "plik z listy znanych błędów już nie istnieje — usuń wpis")
