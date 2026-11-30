# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zapis atomowy plików stanu: plik tymczasowy powstaje pod nową nazwą i nie podąża za dowiązaniem podstawionym w jej miejscu."""

import os
import stat
from pathlib import Path
from typing import Any, cast

from danaco_diagnostic.files import zapisz_atomowo

from .base import PrzypadekZKatalogiem


class TestZapisuAtomowego(PrzypadekZKatalogiem):
    def test_zapis_tworzy_plik_z_prawami_i_katalogi_nadrzedne(self) -> None:
        cel = self.katalog / "a" / "b" / "plik.json"
        zapisz_atomowo(cel, "treść", 0o600)
        self.assertEqual(cel.read_text(encoding="utf-8"), "treść")
        self.assertEqual(stat.S_IMODE(cel.stat().st_mode), 0o600)
        zapisz_atomowo(cel, b"nowa", 0o640)
        self.assertEqual((cel.read_bytes(), stat.S_IMODE(cel.stat().st_mode)), (b"nowa", 0o640))
        self.assertEqual([p.name for p in cel.parent.iterdir()], ["plik.json"])

    def test_dowiazanie_pod_dawna_przewidywalna_nazwa_tymczasowa_nie_przekierowuje_zapisu(self) -> None:
        obcy = self.katalog / "obcy.txt"
        obcy.write_text("cudzy", encoding="utf-8")
        cel = self.katalog / "plik.json"
        os.symlink(obcy, self.katalog / f".plik.json.{os.getpid()}.tmp")
        zapisz_atomowo(cel, "moja treść", 0o600)
        self.assertEqual(obcy.read_text(encoding="utf-8"), "cudzy")
        self.assertEqual(cel.read_text(encoding="utf-8"), "moja treść")
        self.assertFalse(cel.is_symlink())

    def test_dowiazanie_w_miejscu_pliku_docelowego_jest_zastapione_a_nie_zapisane_przez(self) -> None:
        obcy = self.katalog / "obcy.txt"
        obcy.write_text("cudzy", encoding="utf-8")
        cel = self.katalog / "plik.json"
        os.symlink(obcy, cel)
        zapisz_atomowo(cel, "moja treść", 0o600)
        self.assertEqual(obcy.read_text(encoding="utf-8"), "cudzy")
        self.assertEqual((cel.read_text(encoding="utf-8"), cel.is_symlink()), ("moja treść", False))

    def test_nieudany_zapis_nie_zostawia_pliku_tymczasowego(self) -> None:
        cel = self.katalog / "plik.json"
        with self.assertRaises(TypeError):
            zapisz_atomowo(cel, cast(Any, 5), 0o600)
        self.assertEqual(list(Path(self.katalog).glob(".plik.json*")), [])
