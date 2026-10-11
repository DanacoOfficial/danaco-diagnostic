import json
import os
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import dyski_szczegoly, eksplorator
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .test_akcje import PodstawaAkcji


class TestUsunieciaKataloguZPomiaru(PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.kosz = self.katalog / "kosz-probny"
        self.kosz.mkdir()
        self.nakladka = self.katalog / "rm-probny"
        self.nakladka.write_text(f'#!/bin/sh\nmv -- "$3" "{self.kosz}/$(basename "$3").$$"\n', encoding="utf-8")
        self.nakladka.chmod(0o755)
        zalozenie = mock.patch.object(dyski_szczegoly, "zasady_kosza", return_value=eksplorator.ZasadyKosza(self.nakladka))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.dane = self.katalog / "dane" / "zmierzone" / "stary-projekt"
        (self.dane / "podkatalog").mkdir(parents=True)
        (self.dane / "podkatalog" / "plik.txt").write_text("treść", encoding="utf-8")
        self.sciezka = str(self.dane)

    def wpisy_dziennika(self) -> list[dict[str, Any]]:
        return [json.loads(w) for plik in (self.katalog / "logi").glob("akcje-*.jsonl") for w in plik.read_text(encoding="utf-8").splitlines()]

    def test_walidacja_celu(self) -> None:
        self.assertEqual(dyski_szczegoly.waliduj_cel(dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka}), {"sciezka": self.sciezka})
        przypadki = [None, {}, [], {"sciezka": 5}, {"sciezka": "wzgledna/sciezka"}, {"sciezka": self.sciezka + "/"}, {"sciezka": "/a/../b"}, {"sciezka": "/a//b"},
                     {"sciezka": "/a/\nb"}, {"sciezka": "/" + "a" * 500}, {"sciezka": self.sciezka, "trwale": True}]
        for cel in przypadki:
            with self.subTest(cel=cel), self.assertRaises(BladAkcji):
                dyski_szczegoly.waliduj_cel(dyski_szczegoly.USUN_KATALOG, cel)

    def test_przygotowanie_wymaga_wpisania_nazwy_katalogu_i_ma_wysokie_ryzyko(self) -> None:
        opis = self.przygotuj(dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka})
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("wysokie", "tak"))
        self.assertEqual(opis["potwierdzenie_dodatkowe"], {"wpisz": "stary-projekt", "tekst": "Aby potwierdzić przeniesienie katalogu do kosza, wpisz jego nazwę: stary-projekt"})
        self.assertIn("do kosza", opis["opis"])
        self.assertEqual([(s["etykieta"], s["wartosc"]) for s in opis["szczegoly"]], [("Katalog", self.sciezka)])
        self.assertTrue(self.dane.exists())

    def test_wykonanie_przenosi_katalog_do_kosza_i_zapisuje_wpis_w_dzienniku(self) -> None:
        opis = self.przygotuj(dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka})
        wynik = self.wykonaj(opis["token"], potwierdzenie="stary-projekt")
        self.assertTrue(wynik["ok"])
        self.assertIn("trafił do kosza", wynik["komunikat"])
        self.assertFalse(self.dane.exists())
        przeniesione = list(self.kosz.iterdir())
        self.assertEqual(len(przeniesione), 1)
        self.assertEqual((przeniesione[0] / "podkatalog" / "plik.txt").read_text(encoding="utf-8"), "treść")
        wpis = next(w for w in self.wpisy_dziennika() if w.get("akcja") == dyski_szczegoly.USUN_KATALOG and w.get("zdarzenie") == "wykonanie")
        self.assertEqual((wpis["wynik"], wpis["cel"], wpis["serwer"]), ("ok", {"sciezka": self.sciezka}, "danaco-nexus"))

    def test_zla_nazwa_w_potwierdzeniu_niczego_nie_usuwa(self) -> None:
        for potwierdzenie in (None, "", "inny-katalog", "STARY-PROJEKT"):
            with self.subTest(potwierdzenie=potwierdzenie):
                opis = self.przygotuj(dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka})
                self.assertEqual(self.kod_bledu(self.wykonaj, opis["token"], potwierdzenie=potwierdzenie), "potwierdzenie-niezgodne")
        self.assertTrue(self.dane.exists())
        self.assertEqual(list(self.kosz.iterdir()), [])

    def test_katalog_ktory_zniknal_miedzy_przygotowaniem_a_wykonaniem(self) -> None:
        opis = self.przygotuj(dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka})
        (self.dane / "podkatalog" / "plik.txt").unlink()
        (self.dane / "podkatalog").rmdir()
        self.dane.rmdir()
        self.assertEqual(self.kod_bledu(self.wykonaj, opis["token"], potwierdzenie="stary-projekt"), "cel-zmienil-sie")

    def test_odmowy_dla_celow_ktorych_nie_wolno_usuwac(self) -> None:
        plik = self.katalog / "dane" / "plik.txt"
        plik.write_text("x", encoding="utf-8")
        dowiazanie = self.katalog / "dane" / "dowiazanie"
        os.symlink(self.dane, dowiazanie)
        przypadki = [
            (str(self.katalog / "dane" / "nie-ma"), "cel-zmienil-sie"),
            (str(plik), "cel-niedozwolony"),
            (str(dowiazanie), "cel-niedozwolony"),
            ("/", "cel-zmienil-sie"),
        ]
        for sciezka, kod in przypadki:
            with self.subTest(sciezka=sciezka):
                self.assertEqual(self.kod_bledu(self.przygotuj, dyski_szczegoly.USUN_KATALOG, {"sciezka": sciezka}), kod)
        self.assertTrue(self.dane.exists())

    def test_katalog_systemowy_ma_okno_z_opisem_skutku_zamiast_odmowy(self) -> None:
        """Tylko przygotowanie: samo okno niczego nie zmienia, więc test jest bezpieczny także jako root."""
        for sciezka in ("/usr/share", "/etc/ssh"):
            with self.subTest(sciezka=sciezka):
                opis = self.przygotuj(dyski_szczegoly.USUN_KATALOG, {"sciezka": sciezka})
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertIn("katalog systemowy albo katalog usług Danaco", opis["krytyczne"])
                self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))

    def test_zwykly_katalog_nie_ma_pola_krytycznego(self) -> None:
        self.assertIsNone(self.przygotuj(dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka})["krytyczne"])

    def test_punkt_montowania_nie_jest_usuwany(self) -> None:
        with mock.patch.object(dyski_szczegoly.os.path, "ismount", return_value=True):
            self.assertEqual(self.kod_bledu(self.przygotuj, dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka}), "cel-niedozwolony")

    def test_montowanie_widoczne_tylko_na_liscie_montowan_i_montowanie_w_srodku_blokuja_usuniecie(self) -> None:
        przypadki = [
            ([(1, "/", "/"), (1, "/wolumen", self.sciezka)], "To punkt montowania"),
            ([(1, "/", "/"), (2, "/", self.sciezka + "/podkatalog")], "W tym katalogu jest zamontowany"),
        ]
        for montowania, poczatek in przypadki:
            with self.subTest(montowania=montowania), mock.patch.object(dyski_szczegoly.kosz_wpisy, "_odczyt_montowan", return_value=montowania), \
                    self.assertRaises(BladAkcji) as kontekst:
                self.przygotuj(dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka})
            self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
            self.assertTrue(kontekst.exception.komunikat.startswith(poczatek))
        sasiad = [(1, "/", "/"), (2, "/", self.sciezka + "-obok")]
        with mock.patch.object(dyski_szczegoly.kosz_wpisy, "_odczyt_montowan", return_value=sasiad):
            self.assertEqual(self.przygotuj(dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka})["ryzyko"], "wysokie")
        with mock.patch.object(dyski_szczegoly.kosz_wpisy, "_odczyt_montowan", return_value=[]):
            self.assertEqual(self.kod_bledu(self.przygotuj, dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka}), "blad-wykonania")
        self.assertTrue(self.dane.exists())

    def test_bez_kosza_katalog_nie_jest_usuwany_na_stale(self) -> None:
        with mock.patch.object(dyski_szczegoly, "zasady_kosza", return_value=eksplorator.ZasadyKosza(None)), self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(dyski_szczegoly.USUN_KATALOG, {"sciezka": self.sciezka})
        self.assertIn("tylko do kosza", kontekst.exception.komunikat)
        self.assertTrue(self.dane.exists())

    def test_katalog_w_koszu_jest_tylko_do_odczytu(self) -> None:
        w_koszu = self.kosz / "wpis"
        w_koszu.mkdir()
        zasady = eksplorator.ZasadyKosza(self.nakladka, korzenie_kosza=frozenset({eksplorator.tozsamosc(os.stat(self.kosz))}))
        with mock.patch.object(dyski_szczegoly, "zasady_kosza", return_value=zasady):
            self.assertEqual(self.kod_bledu(self.przygotuj, dyski_szczegoly.USUN_KATALOG, {"sciezka": str(w_koszu)}), "cel-niedozwolony")
        self.assertTrue(Path(w_koszu).exists())
