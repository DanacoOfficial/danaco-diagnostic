"""Narzędzie zrzutów ekranu w prawdziwej przeglądarce: dwa przebiegi na tym samym kodzie dają identyczne zrzuty."""

import tempfile
import unittest
from pathlib import Path

from . import zrzuty_ekranu as z
from .pomoce import przegladarka

WIDOKI_PROBNE = "widok-pulpit,widok-serwer-danaco-nexus-trend,stan-okno-naprawy,stan-nawigacja-serwery,stan-asystent-panel,stan-okno-wlasciwosci,stan-okno-edytora-niezapisane,stan-okno-ustawien-asystenta"


class TestZrzutowEkranuWPrzegladarce(unittest.TestCase):
    def test_dwa_przebiegi_daja_identyczne_zrzuty(self) -> None:
        przegladarka.wymagaj_przegladarki(self)
        with tempfile.TemporaryDirectory() as tmp:
            przebiegi = [Path(tmp) / "pierwszy", Path(tmp) / "drugi"]
            for przebieg in przebiegi:
                raport = z.zrob_zrzuty(przebieg, procesy=2, widoki=WIDOKI_PROBNE)
                if raport.brak_przegladarki:
                    przegladarka.pomin_bez_chromium(self)
                self.assertTrue(z.zrzuty_poprawne(raport), z.opisz_zrzuty(raport))
                self.assertEqual(raport.plikow, 8 * 3)
            zestawienie = z.porownaj_katalogi(przebiegi[0], przebiegi[1], procesy=2)
            self.assertTrue(zestawienie.zgodnosc_pelna, z.opisz_raport(zestawienie))

    def test_ramka_tresci_wiadomosci_nie_zglasza_wyjatku_strony(self) -> None:
        # Ramka z sandbox bez allow-same-origin: skrypty wstrzykiwane przez narzędzie nie mogą w niej czytać navigator.serviceWorker.
        przegladarka.wymagaj_przegladarki(self)
        with tempfile.TemporaryDirectory() as tmp:
            raport = z.zrob_zrzuty(Path(tmp) / "wynik", procesy=1, widoki="widok-poczta-skrzynka-j-i1-m1", warianty="jasny-komputer")
            if raport.brak_przegladarki:
                przegladarka.pomin_bez_chromium(self)
            self.assertTrue(z.zrzuty_poprawne(raport), z.opisz_zrzuty(raport))
            self.assertEqual(raport.plikow, 1)
            self.assertEqual(raport.bledy_strony, {})
