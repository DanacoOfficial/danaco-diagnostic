"""Bramki narzędzia wydań: lint ruff (krok 0) oraz walidator interfejsu — błąd lintera, brak programu `ruff`, naruszenie standardu,
brak walidatora i brak rewizji bazowej blokują wydanie."""

import contextlib
import io
import stat
import unittest
from unittest import mock
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from tempfile import TemporaryDirectory

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]


def _wydanie():
    loader = SourceFileLoader("danaco_diagnostic_wydanie_walidator", str(KATALOG_APLIKACJI / "danaco-diagnostic-wydanie"))
    modul = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(modul)
    return modul


class TestKontroliInterfejsu(unittest.TestCase):
    def setUp(self) -> None:
        self.wydanie = _wydanie()
        self.katalog = TemporaryDirectory()
        self.addCleanup(self.katalog.cleanup)
        self.dziennik = Path(self.katalog.name) / "wywolania.txt"
        self.wydanie.rejestr = lambda: [{"wersja": "abc1234", "commit": "abc1234def", "produkcja_od": "2026-10-10T12:00:00Z"}]

    def walidator(self, kod: int, komunikat: str = "") -> Path:
        plik = Path(self.katalog.name) / "walidator"
        plik.write_text(f'#!/bin/sh\necho "$@" > {self.dziennik}\n[ {kod} -eq 0 ] || echo "{komunikat}"\nexit {kod}\n', encoding="utf-8")
        plik.chmod(plik.stat().st_mode | stat.S_IXUSR)
        return plik

    def uruchom(self) -> None:
        self.bledy = io.StringIO()
        with contextlib.redirect_stderr(self.bledy), contextlib.redirect_stdout(io.StringIO()):
            self.wydanie.kontrola_interfejsu()

    def test_bez_naruszen_przechodzi_i_dostaje_korzen_drzewa_oraz_commit_z_produkcji(self) -> None:
        self.wydanie.WALIDATOR_INTERFEJSU = self.walidator(0)
        self.uruchom()
        self.assertEqual(self.dziennik.read_text(encoding="utf-8").split(), ["wydanie", str(self.wydanie.REPOZYTORIUM), "abc1234def"])

    def test_wpis_bez_pola_commit_uzywa_nazwy_wersji(self) -> None:
        self.wydanie.rejestr = lambda: [{"wersja": "abc1234", "produkcja_od": "2026-10-10T12:00:00Z"}]
        self.wydanie.WALIDATOR_INTERFEJSU = self.walidator(0)
        self.uruchom()
        self.assertEqual(self.dziennik.read_text(encoding="utf-8").split()[-1], "abc1234")

    def test_naruszenie_blokuje_wydanie_i_pokazuje_zgloszenie(self) -> None:
        self.wydanie.WALIDATOR_INTERFEJSU = self.walidator(1, "[BLOKUJACE] a.css:3: interfejs-important: color: red !important")
        with self.assertRaises(SystemExit) as wyjatek:
            self.uruchom()
        self.assertEqual(wyjatek.exception.code, 1)
        self.assertIn("interfejs-important", self.bledy.getvalue())

    def test_blad_wywolania_walidatora_tez_blokuje_wydanie(self) -> None:
        self.wydanie.WALIDATOR_INTERFEJSU = self.walidator(2)
        with self.assertRaises(SystemExit):
            self.uruchom()

    def test_brak_walidatora_blokuje_wydanie(self) -> None:
        self.wydanie.WALIDATOR_INTERFEJSU = Path(self.katalog.name) / "nie-ma"
        with self.assertRaises(SystemExit):
            self.uruchom()

    def test_brak_wersji_na_produkcji_blokuje_wydanie(self) -> None:
        self.wydanie.rejestr = list
        self.wydanie.WALIDATOR_INTERFEJSU = self.walidator(0)
        with self.assertRaises(SystemExit):
            self.uruchom()


class TestKontroliRuff(unittest.TestCase):
    """Krok 0 wydania: `ruff check app` jest bramką — bez programu `ruff` i przy błędach lintera wydanie się przerywa."""

    def setUp(self) -> None:
        self.wydanie = _wydanie()
        self.katalog = TemporaryDirectory()
        self.addCleanup(self.katalog.cleanup)

    def program(self, kod: int, komunikat: str = "") -> str:
        plik = Path(self.katalog.name) / "ruff"
        plik.write_text(f'#!/bin/sh\necho "$@" > {Path(self.katalog.name) / "wywolanie.txt"}\n[ {kod} -eq 0 ] || echo "{komunikat}"\nexit {kod}\n', encoding="utf-8")
        plik.chmod(plik.stat().st_mode | stat.S_IXUSR)
        return str(plik)

    def uruchom(self, program: str | None) -> str:
        bledy = io.StringIO()
        with mock.patch.object(self.wydanie.shutil, "which", return_value=program), contextlib.redirect_stderr(bledy), contextlib.redirect_stdout(io.StringIO()):
            self.wydanie.kontrola_ruff()
        return bledy.getvalue()

    def test_czysty_lint_przechodzi_i_sprawdza_katalog_app_repozytorium(self) -> None:
        self.uruchom(self.program(0))
        wywolanie = (Path(self.katalog.name) / "wywolanie.txt").read_text(encoding="utf-8").split()
        self.assertEqual(wywolanie, ["check", str(self.wydanie.REPOZYTORIUM / "app")])

    def test_bledy_lintera_blokuja_wydanie_i_pokazuja_zgloszenie(self) -> None:
        with self.assertRaises(SystemExit) as wyjatek:
            self.uruchom(self.program(1, "danaco_diagnostic/x.py:1:1: F401 nieużywany import"))
        self.assertEqual(wyjatek.exception.code, 1)

    def test_brak_programu_ruff_blokuje_wydanie_zamiast_pomijac_lint(self) -> None:
        with self.assertRaises(SystemExit):
            self.uruchom(None)

    def test_krok_lintera_poprzedza_walidator_interfejsu(self) -> None:
        kolejnosc: list[str] = []
        argumenty = mock.Mock(require_main=False, bez_testow=True, bez_przegladarki=True)
        w = self.wydanie
        with mock.patch.object(w, "git", side_effect=lambda *a: "" if a[0] == "status" else "abc1234"), \
                mock.patch.object(w, "kontrola_ruff", side_effect=lambda: kolejnosc.append("ruff")), \
                mock.patch.object(w, "kontrola_interfejsu", side_effect=lambda: kolejnosc.append("walidator")), \
                mock.patch.object(w, "utworz_wersje", return_value=Path(self.katalog.name) / "abc1234"), mock.patch.object(w, "staging", return_value=True), \
                contextlib.redirect_stdout(io.StringIO()):
            w.przygotuj_wersje(argumenty)
        self.assertEqual(kolejnosc, ["ruff", "walidator"])


if __name__ == "__main__":
    unittest.main()
