"""Składanie interfejsu: zwężanie arkuszy komponentów, odciski plików interfejsu i pamięć składania (sprawdzana co kilka sekund, pod jedną blokadą)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic.interfejs import skladanie
from danaco_diagnostic.skladanie_interfejsu import _odciski, zwez_css

SZABLON = Path(__file__).resolve().parents[1] / "szablon" / "index.html"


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


class TestPamieciSkladania(unittest.TestCase):
    """Wynik składania jest pamiętany; odciski plików są liczone najwyżej co `ODSTEP_ODCISKOW_S`, a zmiana pliku po tym czasie składa od nowa."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        korzen = Path(self.tmp.name)
        (korzen / "komponenty" / "blok").mkdir(parents=True)
        (korzen / "komponenty" / "blok" / "README.md").write_text("#\n", encoding="utf-8")
        (korzen / "komponenty" / "blok" / "blok.html").write_text("<p>pierwsza</p>", encoding="utf-8")
        self.index = korzen / "index.html"
        self.index.write_text('<!doctype html>\n<div data-komponent="blok" class="blok"></div>\n', encoding="utf-8")
        self.czas = 0.0
        zegar = mock.patch.object(skladanie, "_zegar", lambda: self.czas)
        zegar.start()
        self.addCleanup(zegar.stop)

    def test_odciski_najwyzej_co_odstep_i_sklad_od_nowa_po_zmianie(self) -> None:
        with mock.patch.object(skladanie, "_odciski", wraps=skladanie._odciski) as odciski, mock.patch.object(skladanie, "_zloz", wraps=skladanie._zloz) as zloz:
            self.assertIn("<p>pierwsza</p>", skladanie.zloz_szablon(self.index))
            self.czas = 1.0
            skladanie.zloz_szablon(self.index)
            self.assertEqual((odciski.call_count, zloz.call_count), (1, 1), "wpis młodszy niż odstęp wraca bez sprawdzania plików")
            (self.index.parent / "komponenty" / "blok" / "blok.html").write_text("<p>druga</p>", encoding="utf-8")
            self.czas = 3.0
            self.assertIn("<p>pierwsza</p>", skladanie.zloz_szablon(self.index), "zmiana pliku widoczna dopiero po upływie odstępu odcisków")
            self.czas = skladanie.ODSTEP_ODCISKOW_S + 1.0
            self.assertIn("<p>druga</p>", skladanie.zloz_szablon(self.index))
            self.assertEqual((odciski.call_count, zloz.call_count), (2, 2))
            self.czas += skladanie.ODSTEP_ODCISKOW_S + 1.0
            skladanie.zloz_szablon(self.index)
            self.assertEqual((odciski.call_count, zloz.call_count), (3, 2), "te same odciski po odstępie: sprawdzenie bez składania")

    def test_skladanie_odbywa_sie_pod_jedna_blokada(self) -> None:
        pod_blokada: list[bool] = []
        pierwotne = skladanie._zloz

        def zloz(index: Path) -> str:
            pod_blokada.append(skladanie._blokada.locked())
            return pierwotne(index)
        with mock.patch.object(skladanie, "_zloz", zloz):
            skladanie.zloz_szablon(self.index)
        self.assertEqual(pod_blokada, [True])
        self.assertFalse(skladanie._blokada.locked())

    def test_pakiet_nieznany_to_keyerror_a_znany_ten_sam_obiekt(self) -> None:
        with self.assertRaises(KeyError):
            skladanie.zloz_pakiet(SZABLON, "nie-ma")
        self.assertIs(skladanie.zloz_pakiet(SZABLON, "hooki"), skladanie.zloz_pakiet(SZABLON, "hooki"))

    def test_szablon_bez_wpisow_montujacych_wraca_bez_zmian(self) -> None:
        self.index.write_text("<!doctype html>\n<p>nic</p>\n", encoding="utf-8")
        self.assertEqual(skladanie.zloz_szablon(self.index), "<!doctype html>\n<p>nic</p>\n")

    def test_szablon_z_wpisami_bez_manifestu_to_blad(self) -> None:
        self.index.write_text('<link rel="stylesheet" href="style/motyw.css">\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "brak pliku manifest.json"):
            skladanie.zloz_szablon(self.index)


if __name__ == "__main__":
    unittest.main()
