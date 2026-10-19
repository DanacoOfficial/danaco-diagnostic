"""Żywe ustawienia usługi (`usluga/ustawienia_zywe.py`): jedno źródło bieżących `Ustawienia` dla wszystkich współpracowników (projekt architektury B.8)."""

import dataclasses
import unittest
from collections.abc import Callable
from functools import partial
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic.ustawienia import BladUstawien
from danaco_diagnostic.usluga.ustawienia_zywe import UstawieniaZywe

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne
from .test_usluga import PodstawaUslugi, wolny_port


class TestUstawienZywych(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.poczatkowe = ustawienia_probne(self.katalog)
        self.zywe = UstawieniaZywe(self.poczatkowe)

    def test_obiekt_wywolany_oddaje_te_same_ustawienia_co_aktualne(self) -> None:
        self.assertIs(self.zywe.aktualne(), self.poczatkowe)
        self.assertIs(self.zywe(), self.poczatkowe)

    def test_podmiana_jest_widoczna_od_razu_dla_kazdego_kto_trzyma_obiekt(self) -> None:
        odczyt: Callable[[], object] = self.zywe  # tak dostaje go współpracownik w miejscu `lambda: self.ustawienia`
        nowe = dataclasses.replace(self.poczatkowe, port=9999)
        self.zywe.podmien(nowe)
        self.assertIs(odczyt(), nowe)
        self.assertIs(self.zywe.aktualne(), nowe)

    def test_obserwujacy_dostaja_nowe_ustawienia_w_kolejnosci_rejestracji(self) -> None:
        kolejnosc: list[str] = []
        self.zywe.obserwuj(lambda u: kolejnosc.append(f"pierwszy:{u.port}"))
        self.zywe.obserwuj(lambda u: kolejnosc.append(f"drugi:{u.port}"))
        self.zywe.podmien(dataclasses.replace(self.poczatkowe, port=9001))
        self.assertEqual(kolejnosc, ["pierwszy:9001", "drugi:9001"])

    def test_obiekty_z_wlasnym_polem_ustawienia_sa_przypisywane_przy_podmianie(self) -> None:
        stary_wspolpracownik = SimpleNamespace(ustawienia=self.poczatkowe)
        inny = SimpleNamespace(ustawienia=self.poczatkowe)
        self.zywe.przypisuj_do(stary_wspolpracownik, inny)
        nowe = dataclasses.replace(self.poczatkowe, port=9002)
        self.zywe.podmien(nowe)
        self.assertIs(stary_wspolpracownik.ustawienia, nowe)
        self.assertIs(inny.ustawienia, nowe)

    def test_blad_obserwujacego_trafia_do_wolajacego_ale_wartosc_jest_juz_podmieniona(self) -> None:
        self.zywe.obserwuj(mock.Mock(side_effect=OSError("nie da się")))
        nowe = dataclasses.replace(self.poczatkowe, port=9003)
        with self.assertRaises(OSError):
            self.zywe.podmien(nowe)
        self.assertIs(self.zywe.aktualne(), nowe)

    def test_sekcja_oddaje_pole_najwyzszego_poziomu_a_nieznana_jest_bledem(self) -> None:
        self.assertIs(self.zywe.sekcja("strony"), self.poczatkowe.strony)
        self.assertEqual(self.zywe.sekcja("serwer"), self.poczatkowe.serwer)
        with self.assertRaisesRegex(KeyError, "nie mają sekcji"):
            self.zywe.sekcja("nie_ma_takiej")

    def test_wartosc_idzie_sciezka_przez_pola_i_slowniki(self) -> None:
        u = dataclasses.replace(self.poczatkowe, co_ile_s={"probka": 7, "strona": 30, "sasiedzi": 15, "kosz": 900}, adres_publiczny="https://a.example.pl")
        self.zywe.podmien(u)
        self.assertEqual(self.zywe.wartosc("co_ile_s.probka"), 7)
        self.assertEqual(self.zywe.wartosc("adres_publiczny"), "https://a.example.pl")
        self.assertEqual(self.zywe.wartosc("asystent.mowa.wlaczona"), u.asystent.mowa.wlaczona)
        with self.assertRaisesRegex(KeyError, "co_ile_s.nie_ma"):
            self.zywe.wartosc("co_ile_s.nie_ma")
        with self.assertRaisesRegex(KeyError, "asystent.nie_ma.dalej"):
            self.zywe.wartosc("asystent.nie_ma.dalej")

    def test_wartosc_przez_partial_jest_wywolaniem_bez_argumentow_i_zawsze_swieza(self) -> None:
        """Zamiast `lambda: self.ustawienia.adres_publiczny`: odczyt dzieje się przy każdym wywołaniu, nie przy tworzeniu."""
        adres = partial(self.zywe.wartosc, "adres_publiczny")
        self.assertIsNone(adres())
        self.zywe.podmien(dataclasses.replace(self.poczatkowe, adres_publiczny="https://b.example.pl"))
        self.assertEqual(adres(), "https://b.example.pl")

    def test_przeladuj_czyta_od_nowa_podmienia_i_powiadamia(self) -> None:
        nowe = dataclasses.replace(self.poczatkowe, port=9004)
        wczytaj = mock.Mock(return_value=nowe)
        zywe = UstawieniaZywe(self.poczatkowe, wczytaj)
        odbiorca = mock.Mock()
        zywe.obserwuj(odbiorca)
        self.assertIs(zywe.przeladuj(), nowe)
        wczytaj.assert_called_once_with()
        self.assertIs(zywe.aktualne(), nowe)
        odbiorca.assert_called_once_with(nowe)

    def test_przeladuj_z_nieczytelnego_pliku_zostawia_dotychczasowe_ustawienia(self) -> None:
        zywe = UstawieniaZywe(self.poczatkowe, mock.Mock(side_effect=BladUstawien("Plik ustawień jest uszkodzony.")))
        odbiorca = mock.Mock()
        zywe.obserwuj(odbiorca)
        with self.assertRaises(BladUstawien):
            zywe.przeladuj()
        self.assertIs(zywe.aktualne(), self.poczatkowe)
        odbiorca.assert_not_called()

    def test_przeladuj_bez_funkcji_wczytujacej_mowi_dlaczego_nie_moze(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "skąd je przeładować"):
            self.zywe.przeladuj()


class TestWspolpracownikowUslugi(PodstawaUslugi):
    """Po podmianie każdy współpracownik usługi widzi nowe ustawienia: nikt nie zostaje przy starej wartości (dawniej pięć pól podmieniano ręcznie)."""

    # Współpracownicy z wywołaniem zamiast wartości (dawne `lambda: self.ustawienia`): nazwa → odczyt ustawień przez ten wywoływalny obiekt.
    Z_WYWOLANIEM = {
        "pliki": lambda u: u.pliki._ustawienia(), "odwiedziny": lambda u: u.odwiedziny._ustawienia(), "asystent": lambda u: u.asystent.ustawienia(),
        "terminale": lambda u: u.terminale._ustawienia(), "zarzadzanie_poczta": lambda u: u.zarzadzanie_poczta._ustawienia(),
        "zadania_serwerow": lambda u: u.zadania_serwerow._ustawienia(), "odczyty": lambda u: u.odczyty._ustawienia(),
        "wyniki_maszyn": lambda u: u.wyniki_maszyn._ustawienia(), "config": lambda u: u.config._ustawienia(),
        "dodawanie": lambda u: u.dodawanie._ustawienia(), "monitor_stron": lambda u: u.monitor_stron._ustawienia(),
    }
    # Starsze klasy trzymają własne pole `ustawienia`.
    Z_POLEM = ("akcje", "logowanie", "strona", "uwierzytelnianie", "sasiedzi")

    def test_po_podmianie_kazdy_wspolpracownik_widzi_nowe_ustawienia(self) -> None:
        usluga = self.nowa("a", wolny_port())
        nowe = dataclasses.replace(usluga.ustawienia, adres_publiczny="https://nowy.example.pl", konto_dodawania_serwerow="danaco-official", port=9010)
        usluga.zmien_ustawienia(nowe)
        self.assertIs(usluga.ustawienia, nowe)
        for nazwa, odczyt in self.Z_WYWOLANIEM.items():
            with self.subTest(wspolpracownik=nazwa):
                self.assertIs(odczyt(usluga), nowe)
        for nazwa in self.Z_POLEM:
            with self.subTest(wspolpracownik=nazwa):
                self.assertIs(getattr(usluga, nazwa).ustawienia, nowe)

    def test_pola_odczytywane_przez_wartosc_sa_swieze_po_podmianie(self) -> None:
        usluga = self.nowa("a", wolny_port())
        self.assertIsNone(usluga.push._temat())
        self.assertIsNone(usluga.dodawanie._konto_ssh())
        usluga.zmien_ustawienia(dataclasses.replace(usluga.ustawienia, adres_publiczny="https://nowy.example.pl", konto_dodawania_serwerow="danaco-official"))
        self.assertEqual(usluga.push._temat(), "https://nowy.example.pl")
        self.assertEqual(usluga.dodawanie._konto_ssh(), "danaco-official")

    def test_przypisanie_pola_ustawienia_usluga_idzie_ta_sama_droga_co_zmiana_ze_strony(self) -> None:
        usluga = self.nowa("a", wolny_port())
        nowe = dataclasses.replace(usluga.ustawienia, port=9011)
        usluga.ustawienia = nowe
        self.assertIs(usluga.akcje.ustawienia, nowe)
        self.assertIs(usluga.pliki._ustawienia(), nowe)

    def test_podmiana_aktualizuje_liste_sasiadow(self) -> None:
        usluga = self.nowa("a", wolny_port())
        self.assertIsNone(usluga.sasiedzi.stan("danaco-server"))
        sasiad = dataclasses.replace(usluga.ustawienia, sasiedzi=ustawienia_probne(
            self.katalog / "inny", sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://127.0.0.1:9"]}]).sasiedzi)
        usluga.zmien_ustawienia(sasiad)
        self.assertIsNotNone(usluga.sasiedzi.stan("danaco-server"))


if __name__ == "__main__":
    unittest.main()
