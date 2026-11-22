# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pobranie wyników maszyny: archiwum zapisane na chwilę w katalogu danych i oddane jednorazowym linkiem."""

import os
import threading
import time
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import vms, vm_results
from danaco_diagnostic.authentication import BladAkcji
from danaco_diagnostic.vm_results import WynikiMaszyn

from .base import LIMIT_AWARYJNY_S, PrzypadekZKatalogiem, ustawienia_probne

SESJA_STRONY = {"konto": "root", "zadanie": vms.IDENTYFIKATOR_ZADANIA, "rola": "admin", "tryb": "praca", "gniazdo": 2, "gotowa": True, "trwa_s": 300, "bezczynna_s": 20, "operacji_w_toku": 0}
SESJA_CUDZA = {**SESJA_STRONY, "konto": "admin", "zadanie": "admin-cli", "gniazdo": 1}


class Zegar:
    def __init__(self) -> None:
        self.teraz = 1000.0

    def __call__(self) -> float:
        return self.teraz


class PodstawaWynikow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.ustawienia = ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog))
        self.zegar = Zegar()
        self.wyniki = WynikiMaszyn(lambda: self.ustawienia, self.zegar, self.zegar)
        self.strefy = {"linux": {"strefa": "linux", "gniazda": 2, "wolne_gb": 20.0, "kolejka": [], "sesje": [SESJA_CUDZA, SESJA_STRONY], "maszyny": {"1": "działa", "2": "działa"}}}
        self.pobrania: list[tuple[str, list[str]]] = []
        self.blad_pobierania: Exception | None = None
        self.na_pobieraniu = None

        def pobierz(k: Any, strefa: str, sciezki: list[str], archiwum: Any) -> dict[str, Any]:
            if self.na_pobieraniu is not None:
                self.na_pobieraniu()
            if self.blad_pobierania is not None:
                archiwum.write(b"czesc")
                raise self.blad_pobierania
            self.pobrania.append((strefa, sciezki))
            archiwum.write(b"\x1f\x8barchiwum")
            return {"plikow": 2, "bajtow": 100, "pominiete": ["x"]}

        for nazwa, wartosc in (("odczytaj_strefy", mock.Mock(side_effect=lambda k: self.strefy)), ("pobierz_wyniki", mock.Mock(side_effect=pobierz))):
            zalozenie = mock.patch.object(vms, nazwa, wartosc)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    @property
    def katalog_wynikow(self):
        return self.ustawienia.katalog_danych / vm_results.KATALOG_WYNIKOW

    def pliki(self) -> list[str]:
        return sorted(p.name for p in self.katalog_wynikow.glob("*")) if self.katalog_wynikow.is_dir() else []


class TestPrzygotowaniaWynikow(PodstawaWynikow):
    def test_archiwum_i_jednorazowy_link(self) -> None:
        wynik = self.wyniki.przygotuj("linux", 2, ["wyniki", " raport.txt "], "10.0.0.1")
        self.assertEqual((wynik["nazwa"], wynik["plikow"], wynik["bajtow"], wynik["pominiete"], wynik["wazny_s"]), ("linux-gniazdo-2-wyniki.tar.gz", 2, 100, ["x"], vm_results.WAZNOSC_LINKU_S))
        self.assertEqual(self.pobrania, [("linux", ["wyniki", "raport.txt"])])
        self.assertEqual(len(self.pliki()), 1)
        odebrany = self.wyniki.odbierz(wynik["token"], "10.0.0.1")
        self.assertEqual((odebrany.nazwa, odebrany.rozmiar, odebrany.plik.read_bytes()), ("linux-gniazdo-2-wyniki.tar.gz", wynik["rozmiar"], b"\x1f\x8barchiwum"))
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyniki.odbierz(wynik["token"], "10.0.0.1")
        self.assertEqual(kontekst.exception.kod, "token-niewazny")

    def test_link_z_innego_zrodla_jest_niewazny_i_kasuje_archiwum(self) -> None:
        wynik = self.wyniki.przygotuj("linux", 2, ["wyniki"], "10.0.0.1")
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyniki.odbierz(wynik["token"], "10.0.0.9")
        self.assertEqual(kontekst.exception.kod, "token-niewazny")
        self.assertEqual(self.pliki(), [])

    def test_wygasniecie_linku_usuwa_plik_przy_nastepnym_pobraniu(self) -> None:
        pierwszy = self.wyniki.przygotuj("linux", 2, ["a"], "10.0.0.1")
        self.zegar.teraz += vm_results.WAZNOSC_LINKU_S + 1
        with self.assertRaises(BladAkcji):
            self.wyniki.odbierz(pierwszy["token"], "10.0.0.1")
        drugi = self.wyniki.przygotuj("linux", 2, ["b"], "10.0.0.1")
        self.assertEqual(len(self.pliki()), 1)
        self.zegar.teraz += vm_results.WAZNOSC_LINKU_S + 1
        self.wyniki.przygotuj("linux", 2, ["c"], "10.0.0.1")
        self.assertEqual(len(self.pliki()), 1)
        with self.assertRaises(BladAkcji):
            self.wyniki.odbierz(drugi["token"], "10.0.0.1")

    def test_wygasle_archiwum_znika_przy_sprzataniu_bez_nastepnego_pobrania(self) -> None:
        wynik = self.wyniki.przygotuj("linux", 2, ["a"], "10.0.0.1")
        self.wyniki.sprzatnij()
        self.assertEqual(len(self.pliki()), 1)
        self.zegar.teraz += vm_results.WAZNOSC_LINKU_S + 1
        self.wyniki.sprzatnij()
        self.assertEqual(self.pliki(), [])
        with self.assertRaises(BladAkcji):
            self.wyniki.odbierz(wynik["token"], "10.0.0.1")

    def test_sprzatanie_w_trakcie_pobierania_nie_rusza_zapisywanego_archiwum(self) -> None:
        stary_czas = time.time() - vm_results.WIEK_OSIEROCONEGO_PLIKU_S - 60

        def postarz_i_sprzatnij() -> None:
            for plik in self.katalog_wynikow.glob("wyniki-*.tar.gz"):
                os.utime(plik, (stary_czas, stary_czas))
            self.wyniki.sprzatnij()

        self.na_pobieraniu = postarz_i_sprzatnij
        wynik = self.wyniki.przygotuj("linux", 2, ["a"], "10.0.0.1")
        self.assertEqual(self.wyniki.odbierz(wynik["token"], "10.0.0.1").plik.read_bytes(), b"\x1f\x8barchiwum")

    def test_pliki_po_przerwanym_pobieraniu_sa_sprzatane_dopiero_po_czasie(self) -> None:
        self.katalog_wynikow.mkdir(parents=True)
        osierocony = self.katalog_wynikow / "wyniki-stary.tar.gz"
        osierocony.write_bytes(b"x")
        swiezy = self.katalog_wynikow / "wyniki-swiezy.tar.gz"
        swiezy.write_bytes(b"x")
        innyplik = self.katalog_wynikow / "notatka.txt"
        innyplik.write_bytes(b"x")
        stary_czas = time.time() - vm_results.WIEK_OSIEROCONEGO_PLIKU_S - 60
        os.utime(osierocony, (stary_czas, stary_czas))
        wyniki = WynikiMaszyn(lambda: self.ustawienia)
        wyniki.przygotuj("linux", 2, ["a"], "10.0.0.1")
        self.assertFalse(osierocony.exists())
        self.assertTrue(swiezy.exists() and innyplik.exists())

    def test_cudza_maszyna_odsyla_do_polecenia(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyniki.przygotuj("linux", 1, ["wyniki"], "10.0.0.1")
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("należy do sesji admin-cli konta admin", kontekst.exception.komunikat)
        self.assertIn("danaco-srodowisko linux pobierz", kontekst.exception.komunikat)
        self.assertEqual((self.pobrania, self.pliki()), ([], []))

    def test_brak_sesji_maszyna_w_starcie_i_zly_adres_maszyny(self) -> None:
        self.strefy["linux"]["sesje"] = [{**SESJA_STRONY, "gotowa": False}]
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyniki.przygotuj("linux", 2, ["a"], "10.0.0.1")
        self.assertIn("jeszcze się uruchamia", kontekst.exception.komunikat)
        self.strefy["linux"]["sesje"] = []
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyniki.przygotuj("linux", 2, ["a"], "10.0.0.1")
        self.assertEqual((kontekst.exception.kod, "nie ma już sesji" in kontekst.exception.komunikat), ("cel-zmienil-sie", True))
        for strefa, gniazdo, fragment in (("linux", 3, "nie ma gniazda numer 3"), ("linux", 0, "nie ma gniazda numer 0"), ("android", 1, "Nie ma strefy maszyn o nazwie android")):
            with self.subTest(strefa=strefa, gniazdo=gniazdo), self.assertRaises(BladAkcji) as kontekst:
                self.wyniki.przygotuj(strefa, gniazdo, ["a"], "10.0.0.1")
            self.assertIn(fragment, kontekst.exception.komunikat)
        self.assertEqual(self.pobrania, [])

    def test_serwer_bez_stref(self) -> None:
        self.ustawienia = ustawienia_probne(self.katalog)
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyniki.przygotuj("linux", 2, ["a"], "10.0.0.1")
        self.assertEqual(kontekst.exception.komunikat, vms.BRAK_STREF)

    def test_zle_sciezki_to_zle_zadanie_bez_zapytania_do_brokera(self) -> None:
        for sciezki in (None, [], ["../x"], ["x;y"]):
            with self.subTest(sciezki=sciezki), self.assertRaises(BladAkcji) as kontekst:
                self.wyniki.przygotuj("linux", 2, sciezki, "10.0.0.1")
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        self.assertEqual(self.pobrania, [])

    def test_blad_pobierania_nie_zostawia_pliku(self) -> None:
        self.blad_pobierania = vms.BladMaszyn("nie znaleziono żadnej ze wskazanych ścieżek w /home/danaco/praca")
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyniki.przygotuj("linux", 2, ["brak"], "10.0.0.1")
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("blad-wykonania", "nie znaleziono żadnej ze wskazanych ścieżek w /home/danaco/praca"))
        self.assertEqual(self.pliki(), [])
        self.blad_pobierania = None
        self.wyniki.przygotuj("linux", 2, ["ok"], "10.0.0.1")

    def test_blad_zapisu_na_dysku_ma_czytelny_komunikat(self) -> None:
        with mock.patch.object(vm_results.tempfile, "NamedTemporaryFile", side_effect=OSError("brak miejsca")):
            with self.assertRaises(BladAkcji) as kontekst:
                self.wyniki.przygotuj("linux", 2, ["a"], "10.0.0.1")
        self.assertEqual(kontekst.exception.komunikat, "Nie udało się zapisać pobranych wyników na serwerze.")

    def test_limit_niepobranych_archiwow(self) -> None:
        for numer in range(vm_results.MAKS_LINKOW):
            self.wyniki.przygotuj("linux", 2, [f"a{numer}"], "10.0.0.1")
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyniki.przygotuj("linux", 2, ["x"], "10.0.0.1")
        self.assertIn("za dużo niepobranych archiwów", kontekst.exception.komunikat)
        self.assertEqual(len(self.pliki()), vm_results.MAKS_LINKOW)

    def test_jedno_pobieranie_naraz(self) -> None:
        zaczete, zwolnij = threading.Event(), threading.Event()

        def czekaj() -> None:
            zaczete.set()
            zwolnij.wait(LIMIT_AWARYJNY_S)

        self.na_pobieraniu = czekaj
        watek = threading.Thread(target=lambda: self.wyniki.przygotuj("linux", 2, ["a"], "10.0.0.1"))
        watek.start()
        self.assertTrue(zaczete.wait(LIMIT_AWARYJNY_S))
        self.na_pobieraniu = None
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyniki.przygotuj("linux", 2, ["b"], "10.0.0.1")
        self.assertIn("już trwa", kontekst.exception.komunikat)
        zwolnij.set()
        watek.join(LIMIT_AWARYJNY_S)
        self.assertEqual(len(self.pliki()), 1)


if __name__ == "__main__":
    unittest.main()
