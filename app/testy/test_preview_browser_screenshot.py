"""Zrzut strony na nexusie: stałe polecenie zdalne (tylko dozwolone szerokości i adres proxy), obsługa wyników i błędów SSH bez prawdziwego połączenia."""

import shlex
import subprocess
import unittest
from types import SimpleNamespace

from danaco_diagnostic import preview_browser_screenshot as z
from danaco_diagnostic.ustawienia import Sasiad

from .test_preview_browser_routes import png

BILET = "A" * 30 + "." + "B" * 43
ADRES = f"http://10.77.0.1:9180/api/przegladarka/ramka/{BILET}/strona?x=1"
SASIAD = Sasiad("danaco-nexus", ("http://10.77.0.2:9180",), "danaco-nexus", "danaco-diagnostic-remote")


class TestPolecenia(unittest.TestCase):
    def test_polecenie_jest_stale_a_szerokosc_i_adres_sa_zwalidowane(self) -> None:
        polecenie = z.polecenie_zdalne(ADRES, 1366)
        czesci = shlex.split(polecenie)
        self.assertEqual(czesci[:3], ["flock", "-w", "20"])
        wewnetrzne = czesci[-1]
        self.assertIn("--window-size=1366,900", wewnetrzne)
        self.assertIn("--no-sandbox", wewnetrzne)
        self.assertIn(shlex.quote(ADRES), wewnetrzne)
        self.assertIn("--window-size=400,800", z.polecenie_zdalne(ADRES, 400))

    def test_odrzuca_niedozwolone_szerokosci_i_adresy(self) -> None:
        for szerokosc in (0, 399, 500, 1920, -1):
            with self.subTest(szerokosc=szerokosc), self.assertRaises(z.BladZrzutu):
                z.polecenie_zdalne(ADRES, szerokosc)
        for zly in ("https://test.example.pl/", "http://10.77.0.1:9180/api/stan", f"http://10.77.0.1:9180/api/przegladarka/ramka/{BILET}/a;rm -rf /",
                    f"http://10.77.0.1:9180/api/przegladarka/ramka/{BILET}/a'b", f"http://10.77.0.1:9180/api/przegladarka/ramka/{BILET}/a\nb", f"http://10.77.0.1:9180/api/przegladarka/ramka/{BILET}/a`id`",
                    "http://10.77.0.1:9180/api/przegladarka/ramka/zly/x", "file:///etc/passwd", f"http://x$(id):9180/api/przegladarka/ramka/{BILET}/"):
            with self.subTest(zly=zly[:50]), self.assertRaises(z.BladZrzutu):
                z.polecenie_zdalne(zly, 400)

    def test_adres_bazowy_preferuje_tunel_a_potem_adres_publiczny(self) -> None:
        u = SimpleNamespace(nasluch=("127.0.0.1", "10.77.0.1"), port=9180, adres_publiczny="https://diagnostyka.example.pl/")
        self.assertEqual(z.adres_bazowy_diagnostic(u), "http://10.77.0.1:9180")
        u = SimpleNamespace(nasluch=("127.0.0.1",), port=9180, adres_publiczny="https://diagnostyka.example.pl/")
        self.assertEqual(z.adres_bazowy_diagnostic(u), "https://diagnostyka.example.pl")
        self.assertIsNone(z.adres_bazowy_diagnostic(SimpleNamespace(nasluch=("127.0.0.1",), port=9180, adres_publiczny=None)))

    def test_sasiad_wylaczony_albo_bez_ssh_nie_nadaje_sie(self) -> None:
        u = SimpleNamespace(sasiad=lambda nazwa: Sasiad("danaco-nexus", (), None, "x"))
        self.assertIsNone(z.sasiad_z_przegladarka(u))
        u = SimpleNamespace(sasiad=lambda nazwa: Sasiad("danaco-nexus", (), "danaco-nexus", "x", wylaczony=True))
        self.assertIsNone(z.sasiad_z_przegladarka(u))
        self.assertIsNone(z.sasiad_z_przegladarka(SimpleNamespace(sasiad=lambda nazwa: None)))


class TestWykonanie(unittest.TestCase):
    def uruchom(self, kod: int = 0, wyjscie: bytes = b"", wyjatek: Exception | None = None):
        wywolania = []

        def f(argv, **nazwane):
            wywolania.append((argv, nazwane))
            if wyjatek is not None:
                raise wyjatek
            return SimpleNamespace(returncode=kod, stdout=wyjscie, stderr=b"")
        f.wywolania = wywolania
        return f

    def test_poprawny_zrzut(self) -> None:
        f = self.uruchom(0, png(1366, 900))
        wynik = z.zrob_zrzut(SASIAD, ADRES, 1366, f)
        self.assertEqual((wynik.szerokosc, wynik.wysokosc), (1366, 900))
        argv, nazwane = f.wywolania[0]
        self.assertIn("ssh", argv)
        self.assertEqual(argv[-2], "danaco-nexus")
        self.assertIn("flock", argv[-1])
        self.assertEqual(nazwane["timeout"], z.LIMIT_ZRZUTU_S)
        self.assertEqual(wynik.jako_dane()["obraz"][:22], "data:image/png;base64,")

    def test_bledy_ssh_i_narzedzi(self) -> None:
        for kod, oczekiwany in ((255, "serwer-niedostepny"), (127, "narzedzie-niedostepne")):
            with self.subTest(kod=kod), self.assertRaises(z.BladZrzutu) as blad:
                z.zrob_zrzut(SASIAD, ADRES, 400, self.uruchom(kod))
            self.assertEqual(blad.exception.kod, oczekiwany)
        with self.assertRaises(z.BladZrzutu) as blad:
            z.zrob_zrzut(SASIAD, ADRES, 400, self.uruchom(0, b""))
        self.assertEqual(blad.exception.kod, "blad-wykonania")
        with self.assertRaises(z.BladZrzutu) as blad:
            z.zrob_zrzut(SASIAD, ADRES, 400, self.uruchom(0, b"to nie jest obraz, tylko tekst bledu"))
        self.assertEqual(blad.exception.kod, "blad-wykonania")
        with self.assertRaises(z.BladZrzutu) as blad:
            z.zrob_zrzut(SASIAD, ADRES, 400, self.uruchom(wyjatek=subprocess.TimeoutExpired("ssh", 60)))
        self.assertEqual(blad.exception.kod, "limit-czasu")
        with self.assertRaises(z.BladZrzutu) as blad:
            z.zrob_zrzut(SASIAD, ADRES, 400, self.uruchom(wyjatek=FileNotFoundError("ssh")))
        self.assertEqual(blad.exception.kod, "serwer-niedostepny")

    def test_zbyt_duzy_obraz(self) -> None:
        with self.assertRaises(z.BladZrzutu) as blad:
            z.zrob_zrzut(SASIAD, ADRES, 400, self.uruchom(0, png() + b"\x00" * z.MAKS_ZRZUT_B))
        self.assertEqual(blad.exception.kod, "za-duzy")

    def test_limit_rownoleglych_zrzutow(self) -> None:
        for _ in range(2):
            self.assertTrue(z._wspolbieznosc.acquire(blocking=False))
        try:
            with self.assertRaises(z.BladZrzutu) as blad:
                z.zrob_zrzut(SASIAD, ADRES, 400, self.uruchom(0, png()))
            self.assertEqual(blad.exception.kod, "terminal-limit")
        finally:
            z._wspolbieznosc.release()
            z._wspolbieznosc.release()


if __name__ == "__main__":
    unittest.main()
