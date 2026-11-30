# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Strona Przywracanie jako pakiet na żądanie: widok i bloki obszaru Kopie poza stroną główną, trasa i hak w stronie, arkusz z pakietem."""

import re
import unittest
from pathlib import Path

from danaco_diagnostic import interface_assembly

INDEX = Path(__file__).resolve().parents[1] / "template" / "index.html"
POMOC_MODEL = INDEX.parent / "components" / "backup-restore" / "backup-restore-model.js"


class TestStronyPrzywracania(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.strona = interface_assembly.zloz_szablon(INDEX)
        cls.pakiet = interface_assembly.zloz_pakiet(INDEX, "backup-restore")
        cls.arkusz = interface_assembly.arkusz_pakietu(INDEX, "backup-restore")

    def test_widok_i_bloki_obszaru_sa_w_pakiecie_a_trasa_i_hak_w_stronie(self) -> None:
        for fragment in ("function widokPrzywracania(", "function blokiKopii(", "function brFilterPoints(", "function brRestoreTarget(", "function brOpenRestore("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiet)
        self.assertIn('lazyPackage: "backup-restore", loader: "widokPrzywracania"', self.strona)
        self.assertIn('pattern: "/przywracanie"', self.strona)
        self.assertIn('topic: "maintenance"', self.strona)
        # Bloki obszaru Kopie ładuje widok kopii w pakiecie „obszary”.
        self.assertIn('pakietNaZadanieGotowy("backup-restore")', interface_assembly.zloz_pakiet(INDEX, "obszary"))
        self.assertIn('case "przywracanie":', self.strona)

    def test_pakiet_zwraca_widok_i_bloki(self) -> None:
        self.assertRegex(self.pakiet, r"return \{[^}]*widokPrzywracania[^}]*\};")
        self.assertRegex(self.pakiet, r"return \{[^}]*blokiKopii[^}]*\};")

    def test_arkusz_komponentu_idzie_z_pakietem(self) -> None:
        self.assertIn(".backup-restore-serwery", self.arkusz)
        self.assertNotIn(".backup-restore-serwery", self.strona)
        self.assertNotIn("/*", self.arkusz)

    def test_nazwy_najwyzszego_poziomu_maja_przedrostek_br(self) -> None:
        deklaracje = re.findall(r"^(?:async\s+)?(?:function\*?|const|let|class)\s+([A-Za-z_$][\w$]*)", POMOC_MODEL.read_text(encoding="utf-8").replace("export ", ""), re.M)
        self.assertTrue(deklaracje)
        for nazwa in deklaracje:
            self.assertRegex(nazwa, r"^(br[A-Z]|BR_)", nazwa)

    def test_model_nie_zalezy_od_dom_ani_importow(self) -> None:
        tekst = POMOC_MODEL.read_text(encoding="utf-8")
        self.assertNotRegex(tekst, r"(?m)^import ")
        for slowo in ("document.", "window.", "createElement", "innerHTML"):
            self.assertNotIn(slowo, tekst)

    def test_widok_nie_wstawia_danych_jako_html(self) -> None:
        tekst = (INDEX.parent / "components" / "backup-restore" / "backup-restore.js").read_text(encoding="utf-8")
        for zakazane in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write", "eval("):
            self.assertNotIn(zakazane, tekst)

    def test_strona_glowna_miesci_sie_w_limicie(self) -> None:
        self.assertLess(len(self.strona.encode("utf-8")), 1_750_000)


if __name__ == "__main__":
    unittest.main()
