"""Podział README korzenia na dokumenty (projekt architektury, rozdz. E.2): mapa „nagłówek → dokument” obejmuje każdy nagłówek dawnego README
raz, a podział po nagłówkach nie gubi, nie dubluje i nie zmienia żadnego wiersza treści.

Dawne README czytane jest z gita (zatwierdzenie zapisane w `readme-przed-podzialem.sha256`), bo po podziale `README.md` w drzewie roboczym ma
już inną treść. Bez repozytorium git testy oparte na dawnym README są pomijane; reszta (narzędzie na tekstach próbnych) działa zawsze.
Zdania przepisane po podziale (zmiany stanu, nazw i decyzji) pokazuje `podziel_readme.py --roznice`; wymienia je raport pakietu dokumentacji.
"""

import subprocess
import unittest

from . import KORZEN_REPOZYTORIUM, wczytaj_narzedzie

podziel = wczytaj_narzedzie("podziel_readme")

TEKST_PROBNY = """# Tytuł

## Cel
Opis celu.

## Obsługa
Wstęp obsługi.

### Naprawy
Pierwszy   wiersz napraw.

```sh
# komentarz w bloku kodu nie jest nagłówkiem
echo gotowe
```

### Konta
Konta serwera.

## Kontrakt
Kontrakt zewnętrzny.
"""

MAPA_PROBNA = """Wstęp.
<!-- mapa-naglowkow: poczatek -->
| Nagłówek dawnego README | Dokument | Poziom |
|---|---|---|
| Tytuł | README.md | 1 |
| Cel | README.md | 2 |
| Obsługa | dokumentacja/obsluga.md | 1 |
| Obsługa › Naprawy | dokumentacja/obsluga.md | 2 |
| Obsługa › Konta | dokumentacja/konta.md | 1 |
| Kontrakt | dokumentacja/kontrakt.md | 1 |
<!-- mapa-naglowkow: koniec -->
"""


class TestNaglowkow(unittest.TestCase):
    def test_sciezki_nadrzedne_bez_tytulu_pierwszego_poziomu(self) -> None:
        sciezki = [f.sciezka for f in podziel.wyznacz_fragmenty(TEKST_PROBNY)]
        self.assertEqual(sciezki, ["Tytuł", "Cel", "Obsługa", "Obsługa › Naprawy", "Obsługa › Konta", "Kontrakt"])

    def test_wiersz_z_hashem_w_bloku_kodu_nie_jest_naglowkiem(self) -> None:
        naprawy = next(f for f in podziel.wyznacz_fragmenty(TEKST_PROBNY) if f.tytul == "Naprawy")
        self.assertIn("# komentarz w bloku kodu nie jest nagłówkiem", naprawy.tresc)
        self.assertEqual(len(podziel.wyznacz_fragmenty(TEKST_PROBNY)), 6)

    def test_tekst_przed_pierwszym_naglowkiem_to_blad(self) -> None:
        with self.assertRaises(podziel.BladPodzialu):
            podziel.wyznacz_fragmenty("Zabłąkany wiersz.\n\n# Tytuł\n")


class TestSkrotuTresci(unittest.TestCase):
    def test_naglowki_puste_wiersze_i_biale_znaki_nie_wchodza_do_skrotu(self) -> None:
        a = "# A\n\ntekst   jeden\n\n## B\ntekst dwa\n"
        b = "## Inny nagłówek\ntekst dwa\n\n\n# Inny\ntekst jeden\n"
        self.assertEqual(podziel.skrot_tresci(a), podziel.skrot_tresci(b))

    def test_zmiana_zgubienie_i_powtorzenie_wiersza_zmienia_skrot(self) -> None:
        baza = podziel.skrot_tresci("tekst jeden\ntekst dwa\n")
        for zmieniony in ("tekst jeden\ntekst trzy\n", "tekst jeden\n", "tekst jeden\ntekst dwa\ntekst dwa\n"):
            with self.subTest(zmieniony=zmieniony):
                self.assertNotEqual(podziel.skrot_tresci(zmieniony), baza)

    def test_naglowek_w_bloku_kodu_jest_trescia(self) -> None:
        self.assertEqual(podziel.normalizuj_tresc("```\n# komentarz\n```\n"), ["```", "# komentarz", "```"])


class TestMapy(unittest.TestCase):
    def test_wczytanie_tabeli_mapy_z_pominieciem_naglowka_i_kresek(self) -> None:
        mapa = podziel.wczytaj_mape(MAPA_PROBNA)
        self.assertEqual(len(mapa), 6)
        self.assertEqual(mapa[3], podziel.WpisMapy("Obsługa › Naprawy", "dokumentacja/obsluga.md", 2))

    def test_brak_znacznikow_to_blad(self) -> None:
        with self.assertRaises(podziel.BladPodzialu):
            podziel.wczytaj_mape("| a | b | 1 |\n")

    def test_nieobjety_i_zbedny_naglowek_to_blad(self) -> None:
        fragmenty = podziel.wyznacz_fragmenty(TEKST_PROBNY)
        mapa = podziel.wczytaj_mape(MAPA_PROBNA)
        podziel.sprawdz_mape(fragmenty, mapa)
        with self.assertRaisesRegex(podziel.BladPodzialu, "nagłówek bez wiersza mapy: Kontrakt"):
            podziel.sprawdz_mape(fragmenty, mapa[:-1])
        with self.assertRaisesRegex(podziel.BladPodzialu, "wiersz mapy bez nagłówka w README: Nieznany"):
            podziel.sprawdz_mape(fragmenty, [*mapa, podziel.WpisMapy("Nieznany", "dokumentacja/x.md", 1)])
        with self.assertRaisesRegex(podziel.BladPodzialu, "powtórzony wiersz mapy: Cel"):
            podziel.sprawdz_mape(fragmenty, [*mapa, podziel.WpisMapy("Cel", "README.md", 2)])

    def test_dokument_musi_zaczynac_sie_tytulem(self) -> None:
        mapa = [podziel.WpisMapy("Tytuł", "README.md", 1), podziel.WpisMapy("Cel", "README.md", 2), podziel.WpisMapy("Obsługa", "a.md", 2),
                podziel.WpisMapy("Obsługa › Naprawy", "a.md", 3), podziel.WpisMapy("Obsługa › Konta", "a.md", 3), podziel.WpisMapy("Kontrakt", "b.md", 1)]
        with self.assertRaisesRegex(podziel.BladPodzialu, "nie zaczyna się nagłówkiem pierwszego poziomu"):
            podziel.sprawdz_mape(podziel.wyznacz_fragmenty(TEKST_PROBNY), mapa)


class TestZlozenia(unittest.TestCase):
    def setUp(self) -> None:
        self.dokumenty = podziel.zloz_dokumenty(podziel.wyznacz_fragmenty(TEKST_PROBNY), podziel.wczytaj_mape(MAPA_PROBNA))

    def test_dokumenty_dostaja_fragmenty_na_poziomach_z_mapy(self) -> None:
        self.assertEqual(sorted(self.dokumenty), ["README.md", "dokumentacja/konta.md", "dokumentacja/kontrakt.md", "dokumentacja/obsluga.md"])
        self.assertTrue(self.dokumenty["dokumentacja/obsluga.md"].startswith("# Obsługa\nWstęp obsługi.\n\n## Naprawy\nPierwszy   wiersz napraw."))
        self.assertTrue(self.dokumenty["dokumentacja/konta.md"].startswith("# Konta\nKonta serwera."))

    def test_suma_tresci_dokumentow_rowna_tekstowi_zrodlowemu(self) -> None:
        self.assertEqual(podziel.skrot_tresci(*self.dokumenty.values()), podziel.skrot_tresci(TEKST_PROBNY))

    def test_blok_kodu_zostaje_nietkniety(self) -> None:
        self.assertIn("```sh\n# komentarz w bloku kodu nie jest nagłówkiem\necho gotowe\n```", self.dokumenty["dokumentacja/obsluga.md"])


class TestDawnegoReadme(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            cls.skrot_zapisany, cls.dawne = podziel.dawne_readme()
        except (podziel.BladPodzialu, OSError) as blad:
            raise unittest.SkipTest(f"Dawne README niedostępne w gicie ({blad}).") from blad
        cls.mapa = podziel.wczytaj_mape(podziel.PLIK_MAPY.read_text(encoding="utf-8"))
        cls.fragmenty = podziel.wyznacz_fragmenty(cls.dawne)

    def test_skrot_dawnego_readme_zgodny_z_plikiem_sha256(self) -> None:
        self.assertEqual(podziel.skrot_tresci(self.dawne), self.skrot_zapisany)

    def test_mapa_obejmuje_kazdy_naglowek_dawnego_readme_raz(self) -> None:
        self.assertEqual(len(self.fragmenty), 39)
        podziel.sprawdz_mape(self.fragmenty, self.mapa)
        self.assertEqual(sorted(w.sciezka for w in self.mapa), sorted(f.sciezka for f in self.fragmenty))

    def test_podzial_nie_gubi_ani_nie_zmienia_tresci(self) -> None:
        dokumenty = podziel.zloz_dokumenty(self.fragmenty, self.mapa)
        self.assertEqual(podziel.skrot_tresci(*dokumenty.values()), self.skrot_zapisany)
        self.assertEqual(sorted(dokumenty), sorted({w.dokument for w in self.mapa}))

    def test_zatwierdzenie_ze_skrotu_istnieje_w_repozytorium(self) -> None:
        zatwierdzenie = podziel.PLIK_SKROTU.read_text(encoding="utf-8").split()[1].split(":")[0]
        wynik = subprocess.run(["git", "cat-file", "-t", zatwierdzenie], cwd=KORZEN_REPOZYTORIUM, capture_output=True, text=True, check=False)
        self.assertEqual(wynik.stdout.strip(), "commit")


class TestDokumentowZPodzialu(unittest.TestCase):
    """Stan repozytorium po podziale: dokumenty z mapy istnieją, każdy zaczyna się tytułem, a README korzenia jest krótkie."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.mapa = podziel.wczytaj_mape(podziel.PLIK_MAPY.read_text(encoding="utf-8"))
        cls.dokumenty = list(dict.fromkeys(w.dokument for w in cls.mapa))

    def test_dokumenty_z_mapy_istnieja_i_zaczynaja_sie_tytulem(self) -> None:
        self.assertEqual(len(self.dokumenty), 15)
        for dokument in self.dokumenty:
            with self.subTest(dokument=dokument):
                plik = KORZEN_REPOZYTORIUM / dokument
                self.assertTrue(plik.is_file(), f"{dokument} z mapy nagłówków nie istnieje")
                pierwszy = plik.read_text(encoding="utf-8").split("\n", 1)[0]
                self.assertTrue(pierwszy.startswith("# "), f"{dokument} nie zaczyna się tytułem pierwszego poziomu")

    def test_readme_korzenia_ma_najwyzej_150_wierszy(self) -> None:
        wiersze = (KORZEN_REPOZYTORIUM / "README.md").read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(wiersze), 150, "README korzenia to cel, odbiorcy, wykaz, sprzątanie i mapa dokumentów; reszta należy do dokumentacja/")

    def test_readme_korzenia_ma_cztery_obowiazkowe_sekcje_i_mape_dokumentow(self) -> None:
        wiersze = (KORZEN_REPOZYTORIUM / "README.md").read_text(encoding="utf-8").splitlines()
        for naglowek in ("## Cel", "## Kto korzysta", "## Wykaz", "## Sprzątanie"):
            self.assertIn(naglowek, wiersze)


if __name__ == "__main__":
    unittest.main()
