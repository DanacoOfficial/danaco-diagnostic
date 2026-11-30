# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Pakiet na żądanie „platforms” (widoki Platformy i Usługi firmy): kod i style są w pakiecie, a w stronie głównej tylko trasy; dopisek do programu głównego jest mały."""

import unittest
from pathlib import Path

from danaco_diagnostic import interface_assembly

INDEX = Path(__file__).resolve().parents[1] / "template" / "index.html"
MAKS_DOPISEK_PROGRAMU_B = 2200  # plus wejścia widoków Stron i usług oraz obszaru Witryny Caddy, które też idą z tym pakietem


class TestPakietuPlatform(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.strona = interface_assembly.zloz_szablon(INDEX)
        cls.pakiet = interface_assembly.zloz_pakiet(INDEX, "platforms")
        cls.arkusz = interface_assembly.arkusz_pakietu(INDEX, "platforms")

    def test_widoki_sa_w_pakiecie_a_nie_w_stronie(self) -> None:
        for fragment in ("function platformsView(", "function platformView(", "function companyServicesView(", "function platformDetailsView(", "function platformsContent("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiet)

    def test_strony_i_witryny_caddy_sa_w_pakiecie_a_dane_i_kafelek_w_stronie(self) -> None:
        """Widoki „Strony i usługi” (lista i szczegóły) oraz obszar „Witryny Caddy” idą z pakietem; w stronie zostają dane celów, ocena i kafelek Pulpitu."""
        for fragment in ("function stronyListaView(", "function stronyCelView(", "function witrynyObszarView(", "function sitesPanel(", "function caddyTable("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiet)
        for fragment in ("function celeStron(", "function kafelekStron(", "function ocenaObszaruWitryny(", "function trescWitryny(", "function witrynyLinkiAkcjaTeraz("):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.strona)
                self.assertNotIn(fragment, self.pakiet)

    def test_trasy_wskazuja_pakiet_i_funkcje_widoku(self) -> None:
        for fragment in ('lazyPackage: "platforms", loader: "platformsView"', 'loader: "platformView"', 'loader: "companyServicesView"'):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.strona)

    def test_style_komponentu_ida_z_pakietem(self) -> None:
        self.assertNotIn(".platforms-metrics", self.strona)
        self.assertIn(".platforms-metrics", self.arkusz)

    def test_dopisek_do_programu_glownego_jest_maly(self) -> None:
        """W programie głównym zostają tylko trasy, opisy wprowadzające, przełącznik widoków i parametry adresu platform (wiersze z nazwami platform); reszta idzie z pakietem."""
        wiersze = [w for w in self.strona.splitlines() if any(s in w for s in ('"platforms"', '"platform"', "company-services", "PLATFORMS_OFFLINE", 'stan: "karta", serwer: "karta"'))]
        rozmiar = sum(len(w.encode()) + 1 for w in wiersze)
        self.assertLessEqual(rozmiar, MAKS_DOPISEK_PROGRAMU_B, f"dopisek platform w programie głównym ma {rozmiar} B")


if __name__ == "__main__":
    unittest.main()
