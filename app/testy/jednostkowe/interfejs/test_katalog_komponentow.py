"""Katalog komponentów interfejsu: odwzorowanie nazwa → katalog dla układu płaskiego i pogrupowanego, błędy przy powtórzonej nazwie i braku README."""

import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic.interfejs import katalog_komponentow
from danaco_diagnostic.interfejs.katalog_komponentow import BladKatalogu, Komponent

KATALOG_SZABLONU = Path(__file__).resolve().parents[3] / "szablon"


def _komponent(korzen: Path, sciezka: str, pliki: tuple[str, ...] = (".css", ".js"), readme: bool = True) -> Path:
    katalog = korzen / "komponenty" / sciezka
    katalog.mkdir(parents=True)
    nazwa = katalog.name
    for rozszerzenie in pliki:
        (katalog / f"{nazwa}{rozszerzenie}").write_text("", encoding="utf-8")
    if readme:
        (katalog / "README.md").write_text(f"# {nazwa}\n", encoding="utf-8")
    return katalog


class TestKataloguKomponentow(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.korzen = Path(self.tmp.name)

    def test_uklad_plaski_i_pogrupowany(self) -> None:
        _komponent(self.korzen, "przycisk")
        _komponent(self.korzen, "obszary/dyski", (".js",))
        _komponent(self.korzen, "obszary/alarm", (".css", ".html"))
        komponenty = katalog_komponentow.zbuduj(self.korzen)
        self.assertEqual(sorted(komponenty), ["alarm", "dyski", "przycisk"])
        self.assertEqual(komponenty["dyski"].katalog, self.korzen / "komponenty" / "obszary" / "dyski")
        self.assertEqual(komponenty["przycisk"].sciezka_wzgledna(self.korzen, ".css"), "komponenty/przycisk/przycisk.css")
        self.assertEqual(komponenty["alarm"].sciezka_wzgledna(self.korzen, ".css"), "komponenty/obszary/alarm/alarm.css")
        self.assertIsNone(komponenty["dyski"].sciezka_wzgledna(self.korzen, ".css"))
        self.assertIsNone(komponenty["dyski"].plik(".html"))
        self.assertEqual(komponenty["alarm"].plik(".html"), self.korzen / "komponenty" / "obszary" / "alarm" / "alarm.html")

    def test_dwa_katalogi_o_tej_samej_nazwie_to_blad(self) -> None:
        _komponent(self.korzen, "tabela")
        _komponent(self.korzen, "podstawa/tabela")
        with self.assertRaisesRegex(BladKatalogu, "dwa katalogi komponentu „tabela”"):
            katalog_komponentow.zbuduj(self.korzen)

    def test_komponent_bez_readme_to_blad_bez_wyjatkow(self) -> None:
        _komponent(self.korzen, "pole", readme=False)
        with self.assertRaisesRegex(BladKatalogu, "komponent „pole” nie ma README.md"):
            katalog_komponentow.zbuduj(self.korzen)
        self.assertFalse(hasattr(katalog_komponentow, "BEZ_README_DO_CZASU_SCALENIA"), "wyjątek dla komponentu bez README zniknął po dopisaniu README uwierzytelnień")

    def test_grupa_katalogu_to_nazwa_katalogu_nadrzednego_albo_brak_w_ukladzie_plaskim(self) -> None:
        _komponent(self.korzen, "przycisk")
        _komponent(self.korzen, "obszary/dyski")
        komponenty = katalog_komponentow.zbuduj(self.korzen)
        self.assertIsNone(komponenty["przycisk"].grupa_katalogu)
        self.assertEqual(komponenty["dyski"].grupa_katalogu, "obszary")

    def test_katalog_bez_plikow_komponentu_i_bez_podkatalogow_to_blad(self) -> None:
        (self.korzen / "komponenty" / "smieci").mkdir(parents=True)
        (self.korzen / "komponenty" / "smieci" / "notatka.txt").write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(BladKatalogu, "nie jest ani komponentem, ani grupą"):
            katalog_komponentow.zbuduj(self.korzen)

    def test_brak_katalogu_komponentow_to_blad(self) -> None:
        with self.assertRaisesRegex(BladKatalogu, "brak katalogu komponenty/"):
            katalog_komponentow.zbuduj(self.korzen)

    def test_pliki_z_readme_w_katalogu_komponentow_nie_sa_komponentami(self) -> None:
        _komponent(self.korzen, "blok")
        (self.korzen / "komponenty" / "README.md").write_text("# komponenty\n", encoding="utf-8")
        self.assertEqual(sorted(katalog_komponentow.zbuduj(self.korzen)), ["blok"])


class TestKataloguSzablonuProgramu(unittest.TestCase):
    def test_kazdy_katalog_komponentu_jest_w_katalogu_pod_swoja_nazwa(self) -> None:
        komponenty = katalog_komponentow.zbuduj(KATALOG_SZABLONU)
        katalogi = sorted(p.name for p in (KATALOG_SZABLONU / "komponenty").iterdir() if p.is_dir())
        self.assertEqual(sorted(komponenty), katalogi)
        for nazwa, komponent in komponenty.items():
            with self.subTest(komponent=nazwa):
                self.assertIsInstance(komponent, Komponent)
                self.assertEqual(komponent.katalog.name, nazwa)
                self.assertTrue(any(komponent.plik(r) is not None for r in katalog_komponentow.ROZSZERZENIA_KOMPONENTU))


if __name__ == "__main__":
    unittest.main()
