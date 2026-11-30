# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Składanie interfejsu: zwężanie arkuszy komponentów w jednej stronie."""

import os
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic.interface_assembly import _odciski, zwez_css


class TestZwezaniaCss(unittest.TestCase):
    def test_usuwa_komentarze_wciecia_i_puste_wiersze(self) -> None:
        css = "a {\n  color: red; /* uwaga */\n\n  margin: 0;\n}\n\n/* blok\n   wielowierszowy */\nb { x: y }\n"
        self.assertEqual(zwez_css(css), "a {\ncolor: red;\nmargin: 0;\n}\nb { x: y }")

    def test_zostawia_tekst_w_cudzyslowie_z_znacznikiem_komentarza(self) -> None:
        css = '.a::before { content: "/* nie komentarz */"; }\n.b::after { content: \'/*\'; }\n'
        self.assertEqual(zwez_css(css), css.strip("\n"))

    def test_wynik_jest_krotszy_od_wejscia_i_idempotentny(self) -> None:
        css = "@layer x {\n  .a { color: red; }\n  /* k */\n  .b { margin: 0; }\n}\n"
        wynik = zwez_css(css)
        self.assertLess(len(wynik), len(css))
        self.assertEqual(zwez_css(wynik), wynik)


class TestOdciskowInterfejsu(unittest.TestCase):
    def test_plik_znikajacy_w_trakcie_nie_przerywa_liczenia_odciskow(self) -> None:
        with tempfile.TemporaryDirectory() as katalog:
            korzen = Path(katalog)
            (korzen / "a.css").write_text("a{}", encoding="utf-8")
            os.symlink(korzen / "nie-ma.js", korzen / "b.js")
            self.assertEqual([wpis[0] for wpis in _odciski(korzen)], [str(korzen / "a.css")])


if __name__ == "__main__":
    unittest.main()
