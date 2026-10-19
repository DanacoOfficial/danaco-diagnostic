"""Porównanie zrzutów ekranu i lista widoków narzędzia testy.zrzuty_ekranu: PNG bez zależności, próg, tolerancja, różne rozmiary, brakujące pliki."""

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic.skladanie_interfejsu import zloz_szablon

from . import zrzuty_ekranu as z


def _obraz(szerokosc: int, wysokosc: int, kolor=(10, 20, 30), zmiany: dict | None = None) -> bytes:
    """PNG RGB zapisany przez narzędzie, z wybranymi pikselami {(x, y): (r, g, b)}."""
    zmiany = zmiany or {}
    wiersze = []
    for y in range(wysokosc):
        wiersz = bytearray(bytes(kolor) * szerokosc)
        for (px, py), piksel in zmiany.items():
            if py == y:
                wiersz[px * 3:px * 3 + 3] = bytes(piksel)
        wiersze.append(bytes(wiersz))
    with tempfile.TemporaryDirectory() as tmp:
        sciezka = Path(tmp) / "a.png"
        z.zapisz_png_rgb(sciezka, szerokosc, wysokosc, wiersze)
        return sciezka.read_bytes()


def _zapisz(katalog: Path, nazwa: str, dane: bytes) -> None:
    (katalog / nazwa).write_bytes(dane)


class TestOdczytuPng(unittest.TestCase):
    def test_zapis_i_odczyt_zachowuje_piksele(self) -> None:
        obraz = z.wczytaj_png(_obraz(3, 2, zmiany={(1, 1): (1, 2, 3)}))
        self.assertEqual((obraz.szerokosc, obraz.wysokosc, obraz.kanaly), (3, 2, 3))
        self.assertEqual(obraz.wiersze[1][3:6], bytes([1, 2, 3]))
        self.assertEqual(obraz.wiersze[0][0:3], bytes([10, 20, 30]))

    def test_wszystkie_filtry_wierszy_sa_cofane(self) -> None:
        szerokosc, wysokosc = 5, 4
        wiersze = [bytes((x * 7 + y * 13 + k) % 256 for x in range(szerokosc) for k in range(3)) for y in range(wysokosc)]
        poprzedni = bytes(szerokosc * 3)
        surowe = bytearray()
        for filtr, wiersz in enumerate(wiersze, start=1):
            surowe.append(filtr)
            for i, bajt in enumerate(wiersz):
                lewy = wiersz[i - 3] if i >= 3 else 0
                gorny = poprzedni[i]
                lewy_gorny = poprzedni[i - 3] if i >= 3 else 0
                przewidywanie = {1: lewy, 2: gorny, 3: (lewy + gorny) >> 1, 4: z._paeth(lewy, gorny, lewy_gorny)}[filtr]
                surowe.append((bajt - przewidywanie) & 255)
            poprzedni = wiersz
        naglowek = szerokosc.to_bytes(4, "big") + wysokosc.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0])
        dane = z.PODPIS_PNG + z._kawalek(b"IHDR", naglowek) + z._kawalek(b"IDAT", z.zlib.compress(bytes(surowe))) + z._kawalek(b"IEND", b"")
        self.assertEqual(z.wczytaj_png(dane).wiersze, wiersze)

    def test_plik_niebedacy_png_jest_odrzucony(self) -> None:
        with self.assertRaises(z.BladZrzutow):
            z.wczytaj_png(b"to nie jest obraz")


class TestPorownaniaObrazow(unittest.TestCase):
    def test_identyczne_obrazy_nie_roznia_sie(self) -> None:
        a = z.wczytaj_png(_obraz(4, 3))
        wynik = z.porownaj_obrazy(a, z.wczytaj_png(_obraz(4, 3)))
        self.assertEqual((wynik.rozne, wynik.razem, wynik.ramka), (0, 12, None))

    def test_liczy_rozne_piksele_i_ramke(self) -> None:
        a = z.wczytaj_png(_obraz(6, 5))
        b = z.wczytaj_png(_obraz(6, 5, zmiany={(1, 1): (255, 0, 0), (4, 3): (0, 0, 0), (2, 3): (11, 20, 30)}))
        wynik = z.porownaj_obrazy(a, b)
        self.assertEqual(wynik.rozne, 3)
        self.assertEqual(wynik.ramka, (1, 1, 4, 3))

    def test_tolerancja_kanalu_pomija_drobne_odchylki(self) -> None:
        a = z.wczytaj_png(_obraz(3, 1))
        b = z.wczytaj_png(_obraz(3, 1, zmiany={(0, 0): (12, 20, 30), (1, 0): (10, 40, 30)}))
        self.assertEqual(z.porownaj_obrazy(a, b, tolerancja=0).rozne, 2)
        self.assertEqual(z.porownaj_obrazy(a, b, tolerancja=2).rozne, 1)
        self.assertEqual(z.porownaj_obrazy(a, b, tolerancja=20).rozne, 0)

    def test_inny_rozmiar_liczy_obszar_poza_wspolna_czescia(self) -> None:
        wynik = z.porownaj_obrazy(z.wczytaj_png(_obraz(4, 3)), z.wczytaj_png(_obraz(4, 5)))
        self.assertEqual(wynik.rozne, 8)
        self.assertEqual(wynik.inny_rozmiar, ((4, 3), (4, 5)))
        wynik = z.porownaj_obrazy(z.wczytaj_png(_obraz(4, 3)), z.wczytaj_png(_obraz(6, 3)))
        self.assertEqual(wynik.rozne, 6)

    def test_obraz_roznicy_oznacza_rozne_piksele_na_czerwono(self) -> None:
        wynik = z.porownaj_obrazy(z.wczytaj_png(_obraz(3, 2)), z.wczytaj_png(_obraz(3, 2, zmiany={(2, 1): (0, 0, 0)})))
        self.assertEqual(wynik.roznica[1][6:9], z.CZERWIEN_ROZNICY)
        self.assertNotEqual(wynik.roznica[0][0:3], z.CZERWIEN_ROZNICY)

    def test_obraz_z_alfa_i_bez_alfa_sa_porownywalne(self) -> None:
        rgb = z.wczytaj_png(_obraz(2, 1))
        rgba = z.Obraz(2, 1, 4, [bytes([10, 20, 30, 255] * 2)])
        self.assertEqual(z.porownaj_obrazy(rgb, rgba).rozne, 0)


class TestPorownaniaKatalogow(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.wzorzec, self.nowy = Path(self.tmp.name, "wzorzec"), Path(self.tmp.name, "nowy")
        self.wzorzec.mkdir()
        self.nowy.mkdir()

    def test_pelna_zgodnosc(self) -> None:
        for katalog in (self.wzorzec, self.nowy):
            _zapisz(katalog, "a--telefon.png", _obraz(4, 4))
        raport = z.porownaj_katalogi(self.wzorzec, self.nowy)
        self.assertTrue(raport.zgodnosc_pelna)
        self.assertEqual(raport.zgodne, 1)

    def test_roznica_trafia_do_raportu_z_obrazem(self) -> None:
        _zapisz(self.wzorzec, "a--telefon.png", _obraz(4, 4))
        _zapisz(self.nowy, "a--telefon.png", _obraz(4, 4, zmiany={(0, 0): (0, 0, 0), (1, 0): (0, 0, 0)}))
        roznice = Path(self.tmp.name, "roznice")
        raport = z.porownaj_katalogi(self.wzorzec, self.nowy, katalog_roznic=roznice)
        self.assertFalse(raport.zgodnosc_pelna)
        self.assertEqual([(w.plik, w.rozne) for w in raport.rozniace_sie], [("a--telefon.png", 2)])
        self.assertTrue((roznice / "a--telefon.png").is_file())
        z.wczytaj_png((roznice / "a--telefon.png").read_bytes())

    def test_prog_dopuszcza_okreslona_liczbe_pikseli(self) -> None:
        _zapisz(self.wzorzec, "a.png", _obraz(4, 4))
        _zapisz(self.nowy, "a.png", _obraz(4, 4, zmiany={(0, 0): (0, 0, 0), (1, 0): (0, 0, 0)}))
        self.assertTrue(z.porownaj_katalogi(self.wzorzec, self.nowy, prog=2).zgodnosc_pelna)
        self.assertFalse(z.porownaj_katalogi(self.wzorzec, self.nowy, prog=1).zgodnosc_pelna)

    def test_brakujace_i_nadmiarowe_zrzuty_psuja_zgodnosc(self) -> None:
        _zapisz(self.wzorzec, "a.png", _obraz(2, 2))
        _zapisz(self.wzorzec, "b.png", _obraz(2, 2))
        _zapisz(self.nowy, "a.png", _obraz(2, 2))
        _zapisz(self.nowy, "c.png", _obraz(2, 2))
        raport = z.porownaj_katalogi(self.wzorzec, self.nowy)
        self.assertEqual((raport.tylko_we_wzorcu, raport.tylko_w_nowym), (["b.png"], ["c.png"]))
        self.assertFalse(raport.zgodnosc_pelna)

    def test_uszkodzony_plik_jest_bledem_a_nie_zgodnoscia(self) -> None:
        _zapisz(self.wzorzec, "a.png", _obraz(2, 2))
        _zapisz(self.nowy, "a.png", b"uszkodzony")
        raport = z.porownaj_katalogi(self.wzorzec, self.nowy)
        self.assertEqual(len(raport.bledy), 1)
        self.assertFalse(raport.zgodnosc_pelna)

    def test_pusty_katalog_wzorca_jest_bledem_uzycia(self) -> None:
        with self.assertRaises(z.BladZrzutow):
            z.porownaj_katalogi(self.wzorzec, self.nowy)

    def test_kod_wyjscia_wiersza_polecen(self) -> None:
        _zapisz(self.wzorzec, "a.png", _obraz(3, 3))
        _zapisz(self.nowy, "a.png", _obraz(3, 3))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(z.main(["porownaj", str(self.wzorzec), str(self.nowy), "--procesy", "1"]), 0)
        _zapisz(self.nowy, "a.png", _obraz(3, 3, zmiany={(1, 1): (0, 0, 0)}))
        with contextlib.redirect_stdout(io.StringIO()) as wyjscie:
            self.assertEqual(z.main(["porownaj", str(self.wzorzec), str(self.nowy), "--procesy", "1"]), 1)
            self.assertIn("1 z 9 pikseli", wyjscie.getvalue())
            self.assertEqual(z.main(["porownaj", str(self.wzorzec), str(self.nowy), "--prog", "1", "--procesy", "1"]), 0)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(z.main(["porownaj", str(self.wzorzec), str(Path(self.tmp.name, "nie-ma"))]), z.KOD_BLEDU_UZYCIA)

    def test_porownanie_rownolegle_daje_ten_sam_wynik(self) -> None:
        for numer in range(4):
            _zapisz(self.wzorzec, f"{numer}.png", _obraz(3, 3))
            _zapisz(self.nowy, f"{numer}.png", _obraz(3, 3, zmiany={(0, 0): (0, 0, numer)} if numer % 2 else None))
        raport = z.porownaj_katalogi(self.wzorzec, self.nowy, procesy=2)
        self.assertEqual(sorted(w.plik for w in raport.rozniace_sie), ["1.png", "3.png"])


class TestListyWidokow(unittest.TestCase):
    def test_identyfikatory_tras_sa_nazwami_plikow(self) -> None:
        self.assertEqual(z.identyfikator_trasy("#/"), "pulpit")
        self.assertEqual(z.identyfikator_trasy("#/serwer/danaco-nexus/pliki/%2Fsrv%2Fdane?plik=a.txt"), "serwer-danaco-nexus-pliki-srv-dane-plik-a-txt")

    def test_widoki_obejmuja_obszary_tematy_i_maja_unikalne_identyfikatory(self) -> None:
        widoki = z.zbierz_widoki()
        identyfikatory = [w["id"] for w in widoki]
        self.assertEqual(len(identyfikatory), len(set(identyfikatory)))
        zrodlo = z.odczytaj_zrodla_interfejsu()
        for obszar in z.wartosci_stalej(zrodlo, "ID_OBSZAROW", r'"([a-z0-9-]+)"'):
            self.assertIn(f"widok-serwer-danaco-nexus-{obszar}", identyfikatory)
        for temat in z.wartosci_stalej(zrodlo, "TEMATY_NAWIGACJI", r'\bid:\s*"([a-z0-9-]+)"'):
            self.assertIn(f"stan-nawigacja-{temat}", identyfikatory)

    def test_widoki_obejmuja_ekrany_narzedzi_i_wszystkie_karty_danaco_config(self) -> None:
        """Ekrany narzędzi (wydania, zlecenia, koszty, konta modelu, dostępy) i każda karta Danaco Config mają zrzut, więc zmianę nazwy komponentu da się sprawdzić porównaniem."""
        identyfikatory = {w["id"] for w in z.zbierz_widoki()}
        for ekran in ("wydania", "zlecenia", "koszty", "konta-modelu", "dostepy"):
            self.assertIn(f"widok-{ekran}", identyfikatory)
        karty = z.wartosci_stalej(z.odczytaj_zrodla_interfejsu(), "KARTY_CONFIG", r'\bid:\s*"([a-z0-9-]+)"')
        self.assertIn("hooki", karty)
        for karta in karty:
            self.assertIn("widok-danaco-config" if karta == "uruchomienia" else f"widok-danaco-config-{karta}", identyfikatory)

    def test_kazde_okno_dialogowe_ma_stan_w_zrzutach(self) -> None:
        # Okna, których stan wymaga dłuższego scenariusza mocka (konflikt nazw w koszu, zamontowana kopia, maszyna w strefie), są na razie
        # świadomie pominięte.
        pominiete = {"okno-kosza", "okno-przywracania", "okno-wynikow-maszyny"}
        okna = set(re.findall(r'<dialog\b[^>]*\bid="([a-z0-9-]+)"', zloz_szablon(z.SZABLON)))
        stany = (Path(z.__file__).parent / "przegladarka" / "zrzuty-stany.cjs").read_text(encoding="utf-8")
        self.assertTrue(okna)
        for okno in sorted(okna - pominiete):
            self.assertIn(f"#{okno}", stany, f"okno {okno} nie ma stanu w zrzuty-stany.cjs")

    def test_brak_stalej_w_zrodlach_jest_bledem_z_opisem(self) -> None:
        with self.assertRaisesRegex(z.BladZrzutow, "ID_OBSZAROW"):
            z.wartosci_stalej("const INNA = [];", "ID_OBSZAROW", r'"(\w+)"')


if __name__ == "__main__":
    unittest.main()
