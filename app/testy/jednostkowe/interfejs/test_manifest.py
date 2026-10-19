"""Manifest interfejsu: odczyt i sprawdzenie kształtu `manifest.json`, rozwiązanie nazw komponentów na pliki, błędy przy nieznanych komponentach."""

import json
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic.interfejs import manifest
from danaco_diagnostic.interfejs.manifest import BladManifestu

KATALOG_SZABLONU = Path(__file__).resolve().parents[3] / "szablon"


def _poprawny() -> dict:
    return {
        "wersja": 1, "arkusze": ["style/motyw.css", "komponent:przycisk", "komponent:dymek", "komponent:bez-arkusza"],
        "moduly": ["komponent:dymek", "komponent:bez-arkusza", "wspolne/uruchomienie.js"], "kontenery": ["dymek", "ogloszenie"],
        "pakiety_na_zadanie": {"narzedzia": ["bez-arkusza", "przycisk"]}, "zaleznosci_kaskady": [["dymek", "przycisk"]],
        "grupa": {"przycisk": "podstawa", "dymek": "podstawa", "bez-arkusza": "szkielet"},
    }


class TestManifestu(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.korzen = Path(self.tmp.name)
        (self.korzen / "style").mkdir()
        (self.korzen / "style" / "motyw.css").write_text("", encoding="utf-8")
        (self.korzen / "wspolne").mkdir()
        (self.korzen / "wspolne" / "uruchomienie.js").write_text("", encoding="utf-8")
        for nazwa, pliki in (("przycisk", (".css",)), ("dymek", (".css", ".js", ".html")), ("bez-arkusza", (".js",))):
            katalog = self.korzen / "komponenty" / nazwa
            katalog.mkdir(parents=True)
            (katalog / "README.md").write_text("#\n", encoding="utf-8")
            for rozszerzenie in pliki:
                (katalog / f"{nazwa}{rozszerzenie}").write_text("", encoding="utf-8")

    def zapisz(self, dane: dict) -> None:
        (self.korzen / manifest.NAZWA_MANIFESTU).write_text(json.dumps(dane), encoding="utf-8")

    def test_rozwiazanie_nazw_na_pliki_pomija_komponenty_bez_arkusza_albo_modulu(self) -> None:
        self.zapisz(_poprawny())
        rozwiazany = manifest.rozwiaz(self.korzen)
        self.assertEqual(rozwiazany.arkusze, ("style/motyw.css", "komponenty/przycisk/przycisk.css", "komponenty/dymek/dymek.css"))
        self.assertEqual(rozwiazany.moduly, ("komponenty/dymek/dymek.js", "komponenty/bez-arkusza/bez-arkusza.js", "wspolne/uruchomienie.js"))
        self.assertEqual(rozwiazany.pakiety, {"narzedzia": ("komponenty/bez-arkusza/bez-arkusza.js",)})
        self.assertEqual(rozwiazany.manifest.zaleznosci_kaskady, (("dymek", "przycisk"),))
        self.assertEqual(sorted(rozwiazany.komponenty), ["bez-arkusza", "dymek", "przycisk"])

    def test_komponenty_w_grupach_obejmuja_kazda_grupe_i_sa_posortowane(self) -> None:
        self.zapisz(_poprawny())
        w_grupach = manifest.rozwiaz(self.korzen).komponenty_w_grupach()
        self.assertEqual(tuple(w_grupach), manifest.GRUPY)
        self.assertEqual(w_grupach["podstawa"], ("dymek", "przycisk"))
        self.assertEqual(w_grupach["szkielet"], ("bez-arkusza",))
        self.assertEqual(w_grupach["narzedzia"], ())

    def test_grupa_spoza_dozwolonych_to_blad_przy_odczycie(self) -> None:
        self.zapisz({**_poprawny(), "grupa": {"przycisk": "podstawa", "dymek": "wymyslona"}})
        with self.assertRaisesRegex(BladManifestu, "nieznane grupy: wymyslona"):
            manifest.wczytaj(self.korzen)

    def test_komponent_bez_grupy_to_blad_z_nazwa_komponentu(self) -> None:
        self.zapisz({**_poprawny(), "grupa": {"przycisk": "podstawa", "dymek": "podstawa"}})
        with self.assertRaisesRegex(BladManifestu, "komponenty bez grupy w polu „grupa” manifestu: bez-arkusza"):
            manifest.rozwiaz(self.korzen)

    def test_komponent_w_katalogu_innej_grupy_niz_w_manifescie_to_blad(self) -> None:
        katalog = self.korzen / "komponenty" / "szkielet"
        katalog.mkdir()
        (self.korzen / "komponenty" / "bez-arkusza").rename(katalog / "bez-arkusza")
        self.zapisz(_poprawny())
        manifest.rozwiaz(self.korzen)  # katalog „szkielet” zgadza się z grupą z manifestu
        self.zapisz({**_poprawny(), "grupa": {**_poprawny()["grupa"], "bez-arkusza": "obszary"}})
        with self.assertRaisesRegex(BladManifestu, r"bez-arkusza \(katalog w grupie szkielet, manifest: obszary\)"):
            manifest.rozwiaz(self.korzen)

    def test_dozwolone_grupy_to_czternascie_nazw_bez_powtorzen(self) -> None:
        self.assertEqual(len(manifest.GRUPY), 14)
        self.assertEqual(len(set(manifest.GRUPY)), 14)

    def test_nieznany_komponent_w_arkuszach_modulach_pakietach_i_parach_to_blad(self) -> None:
        for pole, wartosc in (("arkusze", ["komponent:nie-ma"]), ("moduly", ["komponent:nie-ma"]), ("pakiety_na_zadanie", {"x": ["nie-ma"]}),
                              ("zaleznosci_kaskady", [["nie-ma", "dymek"]]), ("kontenery", ["nie-ma"]), ("grupa", {"nie-ma": "podstawa"})):
            with self.subTest(pole=pole):
                self.zapisz({**_poprawny(), pole: wartosc})
                with self.assertRaisesRegex(BladManifestu, "nie-ma"):
                    manifest.rozwiaz(self.korzen)

    def test_kontener_bez_komponentu_jest_dozwolony_tylko_z_listy_wyjatkow(self) -> None:
        self.assertIn("ogloszenie", manifest.KONTENERY_BEZ_KOMPONENTU)
        self.zapisz(_poprawny())
        manifest.rozwiaz(self.korzen)

    def test_sciezka_poza_komponentami_musi_istniec_i_miec_wlasciwe_rozszerzenie(self) -> None:
        for pole, wartosc in (("arkusze", ["style/nie-ma.css"]), ("arkusze", ["wspolne/uruchomienie.js"]), ("moduly", ["../poza.js"]), ("moduly", ["/etc/x.js"])):
            with self.subTest(pole=pole, wpis=wartosc[0]):
                self.zapisz({**_poprawny(), pole: wartosc})
                with self.assertRaisesRegex(BladManifestu, "nie wskazuje pliku"):
                    manifest.rozwiaz(self.korzen)

    def test_ksztalt_pliku(self) -> None:
        przypadki = {
            "inna kolejność pól": dict(reversed(list(_poprawny().items()))),
            "brak pola": {k: v for k, v in _poprawny().items() if k != "grupa"},
            "zła wersja": {**_poprawny(), "wersja": 2},
            "arkusze nie są listą tekstów": {**_poprawny(), "arkusze": [1]},
            "powtórzony arkusz": {**_poprawny(), "arkusze": ["komponent:dymek", "komponent:dymek"]},
            "powtórzony kontener": {**_poprawny(), "kontenery": ["dymek", "dymek"]},
            "para kaskady nie jest parą": {**_poprawny(), "zaleznosci_kaskady": [["dymek"]]},
            "pakiety nie są słownikiem": {**_poprawny(), "pakiety_na_zadanie": []},
            "grupa nie jest słownikiem": {**_poprawny(), "grupa": []},
        }
        for opis, dane in przypadki.items():
            with self.subTest(przypadek=opis):
                self.zapisz(dane)
                with self.assertRaises(BladManifestu):
                    manifest.wczytaj(self.korzen)

    def test_brak_pliku_i_zly_json(self) -> None:
        with self.assertRaisesRegex(BladManifestu, "brak pliku manifest.json"):
            manifest.wczytaj(self.korzen)
        (self.korzen / manifest.NAZWA_MANIFESTU).write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(BladManifestu, "nie jest poprawnym JSON"):
            manifest.wczytaj(self.korzen)

    def test_nazwa_komponentu_z_wpisu(self) -> None:
        self.assertEqual(manifest.nazwa_komponentu("komponent:tabela-plikow"), "tabela-plikow")
        self.assertIsNone(manifest.nazwa_komponentu("style/motyw.css"))


class TestManifestuSzablonuProgramu(unittest.TestCase):
    def test_manifest_programu_jest_poprawny_i_zna_wszystkie_komponenty_z_arkuszem_lub_modulem(self) -> None:
        rozwiazany = manifest.rozwiaz(KATALOG_SZABLONU)
        wymienione = {manifest.nazwa_komponentu(w) for w in (*rozwiazany.manifest.arkusze, *rozwiazany.manifest.moduly) if manifest.nazwa_komponentu(w)}
        w_pakietach = {n for lista in rozwiazany.manifest.pakiety_na_zadanie.values() for n in lista}
        for nazwa, komponent in rozwiazany.komponenty.items():
            with self.subTest(komponent=nazwa):
                if komponent.plik(".css") is not None:
                    self.assertIn(nazwa, wymienione, "komponent z arkuszem musi być w `arkusze` manifestu")
                if komponent.plik(".js") is not None and not nazwa.endswith("-ladowanie"):
                    self.assertTrue(nazwa in wymienione or nazwa in w_pakietach or komponent.plik(".js") is None,
                                    "komponent z modułem jest w `moduly` albo w pakiecie na żądanie (albo importuje go inny moduł)")
        self.assertEqual(sorted(rozwiazany.pakiety), ["config", "hooki", "narzedzia", "obszary"])
        grupy = rozwiazany.komponenty_w_grupach()
        self.assertEqual(sorted(rozwiazany.manifest.grupa), sorted(rozwiazany.komponenty), "każdy komponent ma dokładnie jedną grupę")
        self.assertEqual([g for g, nazwy in grupy.items() if not nazwy], [], "żadna z czternastu grup nie jest pusta")


if __name__ == "__main__":
    unittest.main()
