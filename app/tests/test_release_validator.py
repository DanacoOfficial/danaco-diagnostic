# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Walidator interfejsu w narzędziu wydań: naruszenie standardu, brak walidatora i brak rewizji bazowej blokują wydanie."""

import contextlib
import io
import stat
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from tempfile import TemporaryDirectory

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]


def _wydanie():
    loader = SourceFileLoader("danaco_diagnostic_wydanie_walidator", str(KATALOG_APLIKACJI / "danaco-diagnostic-release"))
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


if __name__ == "__main__":
    unittest.main()
