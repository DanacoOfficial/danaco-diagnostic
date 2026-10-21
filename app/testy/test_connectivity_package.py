"""Pakiet na żądanie „connectivity” (strony „Tunel SSH” i „Terminale”): widoki, klient API i model poza stroną główną, trasy i arkusz w odpowiednich miejscach."""

import unittest
from pathlib import Path

from danaco_diagnostic import skladanie_interfejsu

INDEX = Path(__file__).resolve().parents[1] / "szablon" / "index.html"
PAKIET = "connectivity"


class TestPakietuLacznosci(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.strona = skladanie_interfejsu.zloz_szablon(INDEX)
        cls.pakiet = skladanie_interfejsu.zloz_pakiet(INDEX, PAKIET)
        cls.arkusz = skladanie_interfejsu.arkusz_pakietu(INDEX, PAKIET)

    def test_widoki_klient_i_model_sa_w_pakiecie_a_nie_w_stronie(self) -> None:
        for fragment in ("function tunnelView(", "function terminalsView(", "function connectivityApiClient(", "function connectivityTerminalState(", "function connectivityMultiplexerRows("):
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.strona)
                self.assertIn(fragment, self.pakiet)

    def test_pakiet_eksportuje_tylko_dwa_widoki_wskazane_przez_rejestr_tras(self) -> None:
        wynik = self.pakiet[self.pakiet.rindex("return {"):]
        self.assertIn("tunnelView", wynik)
        self.assertIn("terminalsView", wynik)
        self.assertIn('lazyPackage: "connectivity", loader: "tunnelView"', self.strona)
        self.assertIn('lazyPackage: "connectivity", loader: "terminalsView"', self.strona)
        self.assertIn('case "ssh-tunnel": case "terminals":', self.strona)

    def test_arkusz_idzie_z_pakietem(self) -> None:
        self.assertIn(".connectivity-tresc", self.arkusz)
        self.assertNotIn(".connectivity-tresc", self.strona)
        self.assertNotIn("/*", self.arkusz)

    def test_pakiet_nie_zawiera_sekretow_ani_akcji_poza_zamknieta_lista(self) -> None:
        for akcja in ("restart-uslugi", "uruchom-ponownie-tunel", "close-terminal"):
            self.assertIn('"' + akcja + '"', self.pakiet)
        for zabronione in ("/api/terminal/zamknij", "/api/akcje/wykonaj", "BEGIN OPENSSH PRIVATE KEY"):
            self.assertNotIn(zabronione, self.pakiet)

    def test_kazda_nazwa_najwyzszego_poziomu_ma_przedrostek_komponentu(self) -> None:
        import re
        nazwy = re.findall(r"^(?:async )?function ([A-Za-z_$][\w$]*)|^const ([A-Za-z_$][\w$]*)", self.pakiet, re.MULTILINE)
        wlasne = [a or b for a, b in nazwy if (a or b) not in ("S",)]
        for nazwa in wlasne:
            with self.subTest(nazwa=nazwa):
                self.assertTrue(nazwa.startswith(("connectivity", "tunnel", "terminals", "TUNNEL_", "TERMINAL_", "CONNECTIVITY_")), nazwa)
