# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor plików w trybie porcjowym (operacje na serwerze docelowym): zakresy bajtów, granice UTF-8 i wierszy, wyszukiwanie, łaty, konflikt sumy,
limit 1 GiB, kopia w koszu, sprzątanie pliku tymczasowego po błędzie."""

import errno
import hashlib
import io
import os
import stat
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import explorer as e
from danaco_diagnostic import file_editor_chunked as c
from danaco_diagnostic.explorer import BladPliku

from .test_file_editor import CZAS, PodstawaEdytora

SUMA = lambda dane: hashlib.sha256(dane).hexdigest()  # noqa: E731


def zastosuj(dane: bytes, lata: list[tuple[int, int, bytes]]) -> bytes:
    wynik, pozycja = b"", 0
    for przesuniecie, dlugosc, nowe in lata:
        wynik += dane[pozycja:przesuniecie] + nowe
        pozycja = przesuniecie + dlugosc
    return wynik + dane[pozycja:]


class PodstawaDuzego(PodstawaEdytora):
    def setUp(self) -> None:
        super().setUp()
        self.wiersze = [f"wiersz {i:05d} zażółć gęślą jaźń\n".encode() for i in range(600)]
        self.dane = b"".join(self.wiersze)
        self.duzy = self.praca / "duzy.log"
        self.duzy.write_bytes(self.dane)
        os.chmod(self.duzy, 0o640)

    def czytaj(self, **parametry):
        return c.read_window({"sciezka": str(self.duzy), "dlugosc": 4096, **parametry})

    def poczatek_wiersza(self, numer: int) -> int:
        return sum(len(w) for w in self.wiersze[:numer])

    def kod(self, funkcja, *argumenty, **nazwane) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            funkcja(*argumenty, **nazwane)
        return kontekst.exception.kod

    def lata_json(self, lata: list[tuple[int, int, bytes]]) -> list[dict[str, int]]:
        return [{"przesuniecie": p, "dlugosc_starego": d, "dlugosc_nowego": len(n)} for p, d, n in lata]

    def parametry(self, lata: list[tuple[int, int, bytes]], **reszta):
        return {"sciezka": str(self.duzy), "zmieniono_ns": self.wersja(self.duzy), "lata": self.lata_json(lata), **reszta}

    def przygotuj(self, lata: list[tuple[int, int, bytes]], zasady=None):
        return c.prepare(self.parametry(lata), io.BytesIO(b"".join(n for _, _, n in lata)), zasady or self.z_koszem, self.kosz)

    def zapisz(self, lata: list[tuple[int, int, bytes]], podglad=None, zasady=None, nowe: bytes | None = None, **reszta):
        podglad = podglad or self.przygotuj(lata)
        parametry = self.parametry(lata, suma_przed=podglad["suma_przed"], suma_po=podglad["suma_po"], **reszta)
        dane = b"".join(n for _, _, n in lata) if nowe is None else nowe
        return c.save(parametry, io.BytesIO(dane), zasady or self.z_koszem, self.kosz, clock=lambda: CZAS)

    def nazwy_w_katalogu(self) -> list[str]:
        return sorted(p.name for p in self.praca.iterdir())


class TestOdczytuFragmentu(PodstawaDuzego):
    def test_fragment_od_poczatku_konczy_sie_na_koncu_wiersza_i_ma_dokladny_zakres(self) -> None:
        wynik = self.czytaj(przesuniecie=0)
        self.assertEqual(wynik["przesuniecie"], 0)
        self.assertTrue(wynik["poczatek"])
        self.assertFalse(wynik["koniec"])
        self.assertEqual(self.dane[:wynik["dlugosc"]].decode(), wynik["tresc"])
        self.assertEqual(self.dane[wynik["dlugosc"] - 1:wynik["dlugosc"]], b"\n")
        self.assertLessEqual(wynik["dlugosc"], 4096)
        self.assertGreater(wynik["dlugosc"], 4096 - 64)
        self.assertEqual(wynik["rodzaj"], "text")
        self.assertEqual(wynik["rozmiar"], len(self.dane))

    def test_przesuniecie_w_srodku_wiersza_cofa_sie_do_poczatku_wiersza_a_wedlug_znaku_tylko_do_granicy_znaku(self) -> None:
        w_srodku = self.poczatek_wiersza(10) + 14
        po_wierszu = self.czytaj(przesuniecie=w_srodku)
        self.assertEqual(po_wierszu["przesuniecie"], self.poczatek_wiersza(10))
        po_znaku = self.czytaj(przesuniecie=w_srodku, wyrownaj="znak")
        self.assertEqual(po_znaku["przesuniecie"], w_srodku + (1 if self.dane[w_srodku] & 0xC0 == 0x80 else 0))
        self.assertEqual(self.dane[po_znaku["przesuniecie"]:po_znaku["przesuniecie"] + po_znaku["dlugosc"]].decode(), po_znaku["tresc"])

    def test_granice_znakow_utf8_dwu_trzy_i_czterobajtowe_nie_sa_przecinane(self) -> None:
        for znak in ("ą", "€", "😀"):
            with self.subTest(znak=znak):
                plik = self.praca / f"znaki-{len(znak.encode())}.txt"
                dane = (znak * 5000).encode()
                plik.write_bytes(dane)
                for przesuniecie in (1, 2, 3, 4097, 4098, 4099):
                    wynik = c.read_window({"sciezka": str(plik), "dlugosc": 4096, "przesuniecie": przesuniecie, "wyrownaj": "znak"})
                    poczatek, dlugosc = wynik["przesuniecie"], wynik["dlugosc"]
                    self.assertEqual(wynik["rodzaj"], "text", (przesuniecie, poczatek))
                    self.assertEqual(dane[poczatek:poczatek + dlugosc].decode(), wynik["tresc"])
                    self.assertTrue(poczatek == 0 or dane[poczatek] & 0xC0 != 0x80)
                    self.assertTrue(poczatek + dlugosc >= len(dane) or dane[poczatek + dlugosc] & 0xC0 != 0x80)
                    self.assertGreaterEqual(poczatek, przesuniecie)
                    self.assertLessEqual(poczatek, przesuniecie + 3)

    def test_koniec_maks_jest_twardym_koncem_fragmentu(self) -> None:
        granica = self.poczatek_wiersza(40)
        wynik = self.czytaj(przesuniecie=self.poczatek_wiersza(5), koniec_maks=granica)
        self.assertEqual(wynik["przesuniecie"] + wynik["dlugosc"], granica)
        self.assertEqual(wynik["tresc"].encode(), self.dane[self.poczatek_wiersza(5):granica])

    def test_odczyt_do_przodu_z_od_min_nie_cofa_sie_przed_koniec_poprzedniej_lat(self) -> None:
        w_srodku = self.poczatek_wiersza(10) + 14
        bez_ograniczenia = self.czytaj(przesuniecie=w_srodku)
        self.assertEqual(bez_ograniczenia["przesuniecie"], self.poczatek_wiersza(10))
        z_ograniczeniem = self.czytaj(przesuniecie=w_srodku, od_min=self.poczatek_wiersza(10) + 5)
        self.assertEqual(z_ograniczeniem["przesuniecie"], self.poczatek_wiersza(10) + 5)

    def test_odczyt_wstecz_konczy_sie_na_zadanym_przesunieciu_i_nie_wychodzi_przed_od_min(self) -> None:
        koniec = self.poczatek_wiersza(100)
        wynik = self.czytaj(przesuniecie=koniec, kierunek="tyl")
        self.assertEqual(wynik["przesuniecie"] + wynik["dlugosc"], koniec)
        self.assertEqual(self.dane[wynik["przesuniecie"]:koniec].decode(), wynik["tresc"])
        self.assertTrue(wynik["tresc"].startswith("wiersz "))
        od_min = self.poczatek_wiersza(98)
        ograniczony = self.czytaj(przesuniecie=koniec, kierunek="tyl", od_min=od_min)
        self.assertEqual(ograniczony["przesuniecie"], od_min)
        pierwszy = self.czytaj(przesuniecie=2000, kierunek="tyl")
        self.assertLess(pierwszy["przesuniecie"], 2000)

    def test_przesuniecie_za_koncem_pliku_daje_pusty_fragment_na_koncu(self) -> None:
        wynik = self.czytaj(przesuniecie=10 ** 12)
        self.assertEqual((wynik["przesuniecie"], wynik["dlugosc"], wynik["tresc"], wynik["koniec"]), (len(self.dane), 0, "", True))

    def test_ostatni_fragment_ma_znacznik_konca(self) -> None:
        wynik = self.czytaj(przesuniecie=len(self.dane) - 100)
        self.assertTrue(wynik["koniec"])
        self.assertEqual(wynik["przesuniecie"] + wynik["dlugosc"], len(self.dane))

    def test_numer_wiersza_poczatku_fragmentu_na_zadanie(self) -> None:
        wynik = self.czytaj(przesuniecie=self.poczatek_wiersza(37), licz_wiersze=True)
        self.assertEqual(wynik["wiersz_poczatku"], 38)
        self.assertIsNone(self.czytaj(przesuniecie=0)["wiersz_poczatku"])
        self.assertEqual(self.czytaj(przesuniecie=0, licz_wiersze=True)["wiersz_poczatku"], 1)

    def test_fragment_binarny_i_nie_utf8_dostaja_podglad_hex_bez_tresci(self) -> None:
        binarny = self.praca / "plik.bin"
        binarny.write_bytes(b"ABC\x00\x01\xff" * 6000)
        wynik = c.read_window({"sciezka": str(binarny), "dlugosc": 4096, "przesuniecie": 0})
        self.assertEqual(wynik["rodzaj"], "binary")
        self.assertIsNone(wynik["tresc"])
        self.assertEqual(wynik["hex"][0], {"przesuniecie": 0, "hex": "41 42 43 00 01 ff 41 42 43 00 01 ff 41 42 43 00", "ascii": "ABC...ABC...ABC."})
        self.assertEqual(wynik["dlugosc"], 4096)
        inny = self.praca / "latin2.txt"
        inny.write_bytes(("zażółć gęślą jaźń\n" * 600).encode("iso-8859-2"))
        wynik = c.read_window({"sciezka": str(inny), "dlugosc": 4096, "przesuniecie": 0})
        self.assertEqual(wynik["rodzaj"], "not-utf8")
        self.assertIsNone(wynik["tresc"])
        self.assertTrue(wynik["hex"])

    def test_wersja_z_zadania_musi_zgadzac_sie_z_plikiem(self) -> None:
        wersja = self.wersja(self.duzy)
        self.czytaj(przesuniecie=0, zmieniono_ns=wersja)
        with self.duzy.open("ab") as plik:
            plik.write(b"dopisek\n")
        self.assertEqual(self.kod(self.czytaj, przesuniecie=0, zmieniono_ns=wersja), "plik-zmieniony")

    def test_zle_parametry(self) -> None:
        for parametry in ({"kierunek": "bok"}, {"wyrownaj": "nic"}, {"dlugosc": 10}, {"dlugosc": c.WINDOW_MAX_B + 1}, {"przesuniecie": -1}, {"przesuniecie": "0"}, {"przesuniecie": True}):
            with self.subTest(parametry=parametry):
                domyslne = {"przesuniecie": 0}
                domyslne.update(parametry)
                self.assertEqual(self.kod(self.czytaj, **domyslne), "dane-niepoprawne")
        self.assertEqual(self.kod(c.read_window, {"sciezka": str(self.praca), "przesuniecie": 0}), "nie-plik")
        self.assertEqual(self.kod(c.read_window, {"sciezka": str(self.praca / "brak"), "przesuniecie": 0}), "nie-ma")

    def test_fragment_z_bomem_i_bez_konca_wiersza_w_calym_oknie(self) -> None:
        plik = self.praca / "jedna-linia.txt"
        plik.write_bytes("﻿".encode() + b"x" * 20000)
        wynik = c.read_window({"sciezka": str(plik), "dlugosc": 4096, "przesuniecie": 0})
        self.assertEqual((wynik["dlugosc"], wynik["rodzaj"]), (4096, "text"))
        self.assertTrue(wynik["tresc"].startswith("﻿"))


class TestStanu(PodstawaDuzego):
    def stan(self, sciezka=None):
        return c.state({"sciezka": str(sciezka or self.duzy)}, self.z_koszem, self.kosz)

    def test_stan_podaje_rozmiar_wersje_rodzaj_zapis_i_mozliwosc_kopii(self) -> None:
        wynik = self.stan()
        self.assertEqual((wynik["rozmiar"], wynik["rodzaj"]), (len(self.dane), "text"))
        self.assertEqual(wynik["zmieniono_ns"], self.wersja(self.duzy))
        self.assertTrue(wynik["zapis"]["mozliwy"])
        self.assertTrue(wynik["kopia_mozliwa"])
        self.assertIsNone(wynik["ochrona"])
        self.assertEqual((wynik["limit_b"], wynik["okno_maks_b"]), (1024 ** 3, 1024 * 1024))

    def test_rodzaj_z_probki_poczatku_i_konca(self) -> None:
        bin_na_koncu = self.praca / "koniec.dat"
        bin_na_koncu.write_bytes(b"a" * 300000 + b"\x00\x00")
        self.assertEqual(self.stan(bin_na_koncu)["rodzaj"], "binary")
        poczatek = self.praca / "poczatek.dat"
        poczatek.write_bytes(b"\xff\xfe\xfd" + b"a" * 1000)
        self.assertEqual(self.stan(poczatek)["rodzaj"], "not-utf8")

    def test_plik_chroniony_ma_opis_ochrony_a_bez_kosza_kopia_jest_niemozliwa(self) -> None:
        wynik = c.state({"sciezka": str(self.duzy), "chronione": [str(self.praca) + "/*"]}, self.bez_kosza, self.kosz)
        self.assertEqual(wynik["ochrona"], "wzorzec")
        self.assertFalse(wynik["kopia_mozliwa"])

    def test_powyzej_limitu_krytyczny_i_z_twardymi_dowiazaniami_nie_da_sie_zapisac(self) -> None:
        with mock.patch.object(c, "MAX_FILE_B", 1000):
            zapis = self.stan()["zapis"]
        self.assertEqual((zapis["mozliwy"], zapis["powod"]), (False, "too-large"))
        self.assertIn("1 GiB", zapis["opis"])
        with mock.patch.object(e, "rodzaj_pliku_krytycznego", return_value="sshd"):
            self.assertEqual(self.stan()["zapis"]["powod"], "critical-file")
        os.link(self.duzy, self.praca / "drugie-dowiazanie")
        self.assertEqual(self.stan()["zapis"]["powod"], "hard-links")

    def test_brak_pliku_i_katalog(self) -> None:
        self.assertEqual(self.kod(self.stan, self.praca / "brak"), "nie-ma")
        self.assertEqual(self.kod(self.stan, self.praca), "nie-plik")


class TestSzukania(PodstawaDuzego):
    def szukaj(self, wzor, **parametry):
        return c.search({"sciezka": str(self.duzy), "wzor": wzor, "od": 0, **parametry})

    def test_pierwsze_i_nastepne_trafienie_z_przesunieciem(self) -> None:
        pierwsze = self.szukaj("wiersz 00123")
        self.assertTrue(pierwsze["znaleziono"])
        self.assertEqual((pierwsze["przesuniecie"], pierwsze["dlugosc_b"]), (self.poczatek_wiersza(123), len(b"wiersz 00123")))
        nastepne = self.szukaj("zażółć", od=pierwsze["przesuniecie"] + 1)
        self.assertEqual(nastepne["przesuniecie"], self.poczatek_wiersza(123) + len("wiersz 00123 ".encode()))

    def test_trafienie_na_granicy_bloku_i_w_zakladce_jest_znajdowane_w_obu_kierunkach(self) -> None:
        with mock.patch.object(c, "BLOCK_B", 64):
            for numer in range(0, 60, 7):
                cel = self.poczatek_wiersza(numer)
                naprzod = self.szukaj(f"wiersz {numer:05d}", od=max(0, cel - 150))
                self.assertEqual(naprzod["przesuniecie"], cel, numer)
            wstecz = self.szukaj("wiersz 00040", od=self.poczatek_wiersza(300), kierunek="tyl")
            self.assertEqual(wstecz["przesuniecie"], self.poczatek_wiersza(40))
            wstecz_nic = self.szukaj("wiersz 00500", od=self.poczatek_wiersza(300), kierunek="tyl")
            self.assertFalse(wstecz_nic["znaleziono"])

    def test_poprzednie_trafienie_zaczyna_sie_przed_przesunieciem_i_widzi_nakladajace_sie_trafienia(self) -> None:
        plik = self.praca / "aaa.txt"
        plik.write_bytes(b"aaaa\n" * 2000)
        wynik = c.search({"sciezka": str(plik), "wzor": "aa", "od": 3, "kierunek": "tyl"})
        self.assertEqual(wynik["przesuniecie"], 2)
        wynik = c.search({"sciezka": str(plik), "wzor": "aa", "od": 2, "kierunek": "tyl"})
        self.assertEqual(wynik["przesuniecie"], 1)
        self.assertFalse(c.search({"sciezka": str(plik), "wzor": "aa", "od": 0, "kierunek": "tyl"})["znaleziono"])

    def test_wielkosc_liter_i_polskie_znaki(self) -> None:
        self.assertTrue(self.szukaj("ŻAŻÓŁĆ GĘŚLĄ JAŹŃ")["znaleziono"] is False)
        self.assertTrue(self.szukaj("ZAŻÓŁĆ GĘŚLĄ")["znaleziono"])
        self.assertFalse(self.szukaj("ZAŻÓŁĆ GĘŚLĄ", wielkosc_liter=True)["znaleziono"])
        self.assertTrue(self.szukaj("zażółć gęślą", wielkosc_liter=True)["znaleziono"])

    def test_brak_trafienia_i_przerwanie_po_limicie_czasu_z_miejscem_wznowienia(self) -> None:
        brak = self.szukaj("nie ma takiego tekstu")
        self.assertEqual((brak["znaleziono"], brak["przerwane"]), (False, False))
        with mock.patch.object(c, "SEARCH_LIMIT_S", -1.0):
            przerwane = self.szukaj("nie ma takiego tekstu", od=5)
        self.assertEqual((przerwane["znaleziono"], przerwane["przerwane"], przerwane["nastepne_od"]), (False, True, 5))

    def test_zle_wzorce(self) -> None:
        for wzor in ("", "x" * 201, "a\x00b", 5, None, "\ud800"):
            with self.subTest(wzor=wzor):
                self.assertEqual(self.kod(self.szukaj, wzor), "dane-niepoprawne")
        self.assertEqual(self.kod(self.szukaj, "a", kierunek="bok"), "dane-niepoprawne")


class TestWiersza(PodstawaDuzego):
    def wiersz(self, numer):
        return c.line_offset({"sciezka": str(self.duzy), "numer": numer})

    def test_przesuniecie_poczatku_wiersza(self) -> None:
        for numer in (1, 2, 17, 600):
            wynik = self.wiersz(numer)
            self.assertEqual(wynik["przesuniecie"], self.poczatek_wiersza(numer - 1), numer)
            self.assertTrue(wynik["znaleziono"])

    def test_numer_poza_plikiem_podaje_liczbe_wierszy(self) -> None:
        wynik = self.wiersz(601)
        self.assertEqual((wynik["znaleziono"], wynik["razem_wierszy"]), (False, 600))
        bez_konca = self.praca / "bez-konca.txt"
        bez_konca.write_bytes(b"a\nb\nc")
        self.assertEqual(c.line_offset({"sciezka": str(bez_konca), "numer": 4})["razem_wierszy"], 3)
        self.assertEqual(c.line_offset({"sciezka": str(bez_konca), "numer": 3})["przesuniecie"], 4)

    def test_liczenie_blokami_i_limit_czasu(self) -> None:
        with mock.patch.object(c, "BLOCK_B", 100):
            self.assertEqual(self.wiersz(333)["przesuniecie"], self.poczatek_wiersza(332))
        with mock.patch.object(c, "LINE_LIMIT_S", -1.0):
            self.assertEqual(self.kod(self.wiersz, 500), "limit-czasu")

    def test_zly_numer(self) -> None:
        self.assertEqual(self.kod(self.wiersz, 0), "dane-niepoprawne")
        self.assertEqual(self.kod(self.wiersz, "3"), "dane-niepoprawne")


class TestPodgladuLat(PodstawaDuzego):
    def test_podglad_liczy_sumy_przed_i_po_oraz_roznice_i_niczego_nie_zmienia(self) -> None:
        lata = [(self.poczatek_wiersza(3), len(self.wiersze[3]), b"zmieniony wiersz trzeci\n"), (self.poczatek_wiersza(500), 0, b"wstawka\n")]
        wynik = self.przygotuj(lata)
        oczekiwany = zastosuj(self.dane, lata)
        self.assertEqual(wynik["suma_przed"], SUMA(self.dane))
        self.assertEqual(wynik["suma_po"], SUMA(oczekiwany))
        self.assertEqual((wynik["rozmiar_przed"], wynik["rozmiar_po"]), (len(self.dane), len(oczekiwany)))
        self.assertFalse(wynik["konflikt"])
        self.assertFalse(wynik["bez_zmian"])
        self.assertIn("+zmieniony wiersz trzeci", wynik["lata"][0]["roznice"]["tekst"])
        self.assertIn("+wstawka", wynik["lata"][1]["roznice"]["tekst"])
        self.assertTrue(all(l["zmieniona"] for l in wynik["lata"]))
        self.assertEqual(self.duzy.read_bytes(), self.dane)
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])

    def test_lata_bez_zmian_sa_oznaczone(self) -> None:
        lata = [(0, len(self.wiersze[0]), self.wiersze[0])]
        wynik = self.przygotuj(lata)
        self.assertTrue(wynik["bez_zmian"])
        self.assertFalse(wynik["lata"][0]["zmieniona"])
        self.assertEqual(wynik["suma_po"], wynik["suma_przed"])

    def test_konflikt_wersji_podglad_nie_czyta_pliku_i_niczego_nie_oblicza(self) -> None:
        parametry = self.parametry([(0, 5, b"nowy")])
        self.duzy.write_bytes(self.dane + b"cos jeszcze\n")
        wynik = c.prepare(parametry, io.BytesIO(b"nowy"), self.z_koszem, self.kosz)
        self.assertTrue(wynik["konflikt"])
        self.assertIsNone(wynik["suma_po"])

    def test_zbyt_duza_lata_nie_ma_roznic_ale_ma_sumy(self) -> None:
        with mock.patch.object(c, "MAX_PATCH_PREVIEW_B", 100):
            wynik = self.przygotuj([(0, len(self.wiersze[0]), b"x" * 500)])
        self.assertTrue(wynik["lata"][0]["pominieta"])
        self.assertIsNone(wynik["lata"][0]["roznice"])
        self.assertEqual(wynik["suma_po"], SUMA(zastosuj(self.dane, [(0, len(self.wiersze[0]), b"x" * 500)])))


class TestZapisu(PodstawaDuzego):
    def test_zapis_sklada_plik_z_oryginalu_i_lat_zachowuje_prawa_i_odklada_kopie_do_kosza(self) -> None:
        lata = [(self.poczatek_wiersza(2), len(self.wiersze[2]), "nowa treść ąę\n".encode()), (self.poczatek_wiersza(100), len(self.wiersze[100]) + len(self.wiersze[101]), b""),
                (len(self.dane), 0, b"koniec\n")]
        wynik = self.zapisz(lata)
        oczekiwany = zastosuj(self.dane, lata)
        self.assertEqual(self.duzy.read_bytes(), oczekiwany)
        self.assertTrue(wynik["suma_zgodna"])
        self.assertEqual((wynik["suma"], wynik["suma_oczekiwana"], wynik["suma_przed"]), (SUMA(oczekiwany), SUMA(oczekiwany), SUMA(self.dane)))
        self.assertEqual((wynik["rozmiar"], wynik["lata"]), (len(oczekiwany), 3))
        self.assertEqual(wynik["zmieniono_ns"], self.wersja(self.duzy))
        self.assertEqual(stat.S_IMODE(os.stat(self.duzy).st_mode), 0o640)
        self.assertEqual(wynik["kopia"]["nazwa"], "duzy.log.poprzednia-20261021-123045")
        self.assertEqual(wynik["kopia"]["suma"], SUMA(self.dane))
        kosz = self.w_koszu()
        self.assertEqual(len(kosz), 1)
        self.assertTrue(kosz[0].name.endswith("_duzy.log.poprzednia-20261021-123045"))
        self.assertEqual(kosz[0].read_bytes(), self.dane)
        self.assertEqual(stat.S_IMODE(os.stat(kosz[0]).st_mode), 0o640)
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])
        self.assertEqual(os.stat(self.duzy).st_nlink, 1)

    def test_kopia_w_koszu_to_dawny_i_wezel_a_nowy_plik_ma_inny(self) -> None:
        stary = os.stat(self.duzy).st_ino
        self.zapisz([(0, 6, b"WIERSZ")])
        self.assertNotEqual(os.stat(self.duzy).st_ino, stary)
        self.assertEqual(os.stat(self.w_koszu()[0]).st_ino, stary)

    def test_gdy_dowiazanie_niemozliwe_kopia_jest_strumieniowa_z_wlascicielem_i_prawami(self) -> None:
        with mock.patch.object(c.os, "link", side_effect=OSError(errno.EXDEV, "inne urządzenie")):
            self.zapisz([(0, 6, b"WIERSZ")])
        kosz = self.w_koszu()
        self.assertEqual(kosz[0].read_bytes(), self.dane)
        self.assertEqual(stat.S_IMODE(os.stat(kosz[0]).st_mode), 0o640)
        self.assertEqual(self.duzy.read_bytes()[:6], b"WIERSZ")

    def test_konflikt_wersji_nic_nie_zapisuje_i_nie_zostawia_pliku_tymczasowego_ani_kopii(self) -> None:
        parametry = self.parametry([(0, 6, b"WIERSZ")], suma_przed=SUMA(self.dane), suma_po=SUMA(zastosuj(self.dane, [(0, 6, b"WIERSZ")])))
        self.duzy.write_bytes(b"ktos inny zmienil\n")
        kod = self.kod(c.save, parametry, io.BytesIO(b"WIERSZ"), self.z_koszem, self.kosz)
        self.assertEqual(kod, "plik-zmieniony")
        self.assertEqual(self.duzy.read_bytes(), b"ktos inny zmienil\n")
        self.assertEqual(self.w_koszu(), [])
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])

    def test_podmiana_pliku_o_tej_samej_wersji_ale_innej_tresci_wykrywa_suma_oryginalu(self) -> None:
        lata = [(0, 6, b"WIERSZ")]
        podglad = self.przygotuj(lata)
        zly = dict(podglad, suma_przed="0" * 64)
        self.assertEqual(self.kod(self.zapisz, lata, zly), "plik-zmieniony")
        self.assertEqual(self.duzy.read_bytes(), self.dane)
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])
        self.assertEqual(self.w_koszu(), [])

    def test_suma_po_niezgodna_z_podgladem_to_token_niewazny(self) -> None:
        lata = [(0, 6, b"WIERSZ")]
        podglad = dict(self.przygotuj(lata), suma_po="1" * 64)
        self.assertEqual(self.kod(self.zapisz, lata, podglad), "token-niewazny")
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])

    def test_przerwany_albo_za_dlugi_strumien_nowej_tresci_sprzata_plik_tymczasowy(self) -> None:
        lata = [(0, 6, b"WIERSZ")]
        podglad = self.przygotuj(lata)
        self.assertEqual(self.kod(self.zapisz, lata, podglad, nowe=b"WIE"), "przerwane")
        self.assertEqual(self.kod(self.zapisz, lata, podglad, nowe=b"WIERSZ-i-wiecej"), "dane-niepoprawne")
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])
        self.assertEqual(self.duzy.read_bytes(), self.dane)

    def test_blad_systemu_w_trakcie_zapisu_sprzata_plik_tymczasowy_i_zostawia_oryginal(self) -> None:
        with mock.patch.object(c.os, "fsync", side_effect=OSError(errno.EIO, "błąd wejścia-wyjścia")):
            with self.assertRaises(OSError):
                self.zapisz([(0, 6, b"WIERSZ")])
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])
        self.assertEqual(self.duzy.read_bytes(), self.dane)
        self.assertEqual(self.w_koszu(), [])

    def test_bez_kosza_zapis_jest_wstrzymany_a_na_jawne_zadanie_idzie_bez_kopii(self) -> None:
        lata = [(0, 6, b"WIERSZ")]
        podglad = self.przygotuj(lata, self.bez_kosza)
        self.assertEqual(self.kod(self.zapisz, lata, podglad, self.bez_kosza), "bez-kosza")
        self.assertEqual(self.duzy.read_bytes(), self.dane)
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])
        wynik = self.zapisz(lata, podglad, self.bez_kosza, bez_kopii=True)
        self.assertIsNone(wynik["kopia"])
        self.assertTrue(wynik["kopia_pominieta"])
        self.assertEqual(self.duzy.read_bytes()[:6], b"WIERSZ")
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])

    def test_plik_z_kilkoma_twardymi_dowiazaniami_jest_odrzucony_przed_utworzeniem_kopii(self) -> None:
        drugie = self.praca / "drugie-dowiazanie"
        os.link(self.duzy, drugie)
        lata = [(0, 6, b"WIERSZ")]
        podglad = self.przygotuj(lata)
        self.assertEqual(self.kod(self.zapisz, lata, podglad), "hard-links")
        self.assertEqual(os.stat(self.duzy).st_nlink, 2)
        self.assertEqual(self.nazwy_w_katalogu(), ["drugie-dowiazanie", "duzy.log", "ustawienia.conf"])
        self.assertEqual(self.w_koszu(), [])
        self.assertEqual(self.duzy.read_bytes(), self.dane)

    def test_plik_krytyczny_kosz_i_brak_prawa_zapisu_sa_odrzucane(self) -> None:
        lata = [(0, 6, b"WIERSZ")]
        podglad = self.przygotuj(lata)
        with mock.patch.object(e, "rodzaj_pliku_krytycznego", return_value="fstab"):
            self.assertEqual(self.kod(self.zapisz, lata, podglad), "file-critical")
        os.chmod(self.duzy, 0o444)
        self.assertEqual(self.kod(self.zapisz, lata, self.przygotuj(lata)), "brak-dostepu")
        wpis = self.kosz / "stary-wpis"
        wpis.write_bytes(self.dane)
        parametry = {"sciezka": str(wpis), "zmieniono_ns": self.wersja(wpis), "lata": self.lata_json(lata), "suma_przed": SUMA(self.dane), "suma_po": SUMA(self.dane)}
        self.assertEqual(self.kod(c.save, parametry, io.BytesIO(b"WIERSZ"), self.z_koszem, self.kosz), "kosz-tylko-odczyt")
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])

    def test_za_malo_miejsca_konczy_sie_przed_utworzeniem_pliku_tymczasowego(self) -> None:
        lata = [(0, 6, b"WIERSZ")]
        podglad = self.przygotuj(lata)
        with mock.patch.object(c.os, "statvfs", return_value=SimpleNamespace(f_flag=0, f_bavail=0, f_frsize=4096)):
            self.assertEqual(self.kod(self.zapisz, lata, podglad), "brak-miejsca")
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])

    def test_dowiazanie_symboliczne_zapisuje_plik_docelowy_i_zostaje_dowiazaniem(self) -> None:
        link = self.praca / "link.log"
        link.symlink_to(self.duzy)
        parametry = {"sciezka": str(link), "zmieniono_ns": self.wersja(link), "lata": self.lata_json([(0, 6, b"WIERSZ")])}
        podglad = c.prepare(parametry, io.BytesIO(b"WIERSZ"), self.z_koszem, self.kosz)
        wynik = c.save({**parametry, "suma_przed": podglad["suma_przed"], "suma_po": podglad["suma_po"]}, io.BytesIO(b"WIERSZ"), self.z_koszem, self.kosz, clock=lambda: CZAS)
        self.assertTrue(link.is_symlink())
        self.assertEqual(self.duzy.read_bytes()[:6], b"WIERSZ")
        self.assertTrue(wynik["suma_zgodna"])

    def test_zapisany_plik_przechowuje_atrybuty_rozszerzone_i_czas_nie_psuje_wersji(self) -> None:
        przed = os.stat(self.duzy)
        self.zapisz([(0, 6, b"WIERSZ")])
        po = os.stat(self.duzy)
        self.assertEqual((po.st_uid, po.st_gid), (przed.st_uid, przed.st_gid))
        self.assertNotEqual(e.wersja_pliku(przed), e.wersja_pliku(po))


class TestWalidacjiLat(PodstawaDuzego):
    def test_zle_listy_lat(self) -> None:
        rozmiar = len(self.dane)
        zle = (
            None, [], "x", [5], [{"przesuniecie": 0}], [{"przesuniecie": -1, "dlugosc_starego": 1, "dlugosc_nowego": 1}],
            [{"przesuniecie": 0, "dlugosc_starego": 0, "dlugosc_nowego": 0}],
            [{"przesuniecie": rozmiar, "dlugosc_starego": 1, "dlugosc_nowego": 1}],
            [{"przesuniecie": 0, "dlugosc_starego": 10, "dlugosc_nowego": 1}, {"przesuniecie": 5, "dlugosc_starego": 1, "dlugosc_nowego": 1}],
            [{"przesuniecie": 10, "dlugosc_starego": 1, "dlugosc_nowego": 1}, {"przesuniecie": 0, "dlugosc_starego": 1, "dlugosc_nowego": 1}],
            [{"przesuniecie": 3, "dlugosc_starego": 0, "dlugosc_nowego": 1}, {"przesuniecie": 3, "dlugosc_starego": 0, "dlugosc_nowego": 1}],
            [{"przesuniecie": i, "dlugosc_starego": 0, "dlugosc_nowego": 1} for i in range(c.MAX_PATCHES + 1)],
            [{"przesuniecie": True, "dlugosc_starego": 0, "dlugosc_nowego": 1}],
        )
        for lista in zle:
            with self.subTest(lista=str(lista)[:60]):
                self.assertEqual(self.kod(c.parse_patches, lista, rozmiar), "dane-niepoprawne")

    def test_sasiednie_lata_i_wstawka_po_usunieciu_sa_dozwolone(self) -> None:
        lata = c.parse_patches([{"przesuniecie": 0, "dlugosc_starego": 5, "dlugosc_nowego": 0}, {"przesuniecie": 5, "dlugosc_starego": 0, "dlugosc_nowego": 3}], 100)
        self.assertEqual(len(lata), 2)

    def test_limit_1_gib_dotyczy_wyniku_i_sumy_nowej_tresci_bez_czytania_danych(self) -> None:
        self.assertEqual(self.kod(c.parse_patches, [{"przesuniecie": 0, "dlugosc_starego": 0, "dlugosc_nowego": 1024 ** 3 + 1}], 100), "za-duzy")
        self.assertEqual(self.kod(c.parse_patches, [{"przesuniecie": 100, "dlugosc_starego": 0, "dlugosc_nowego": 1024 ** 3}], 100), "za-duzy")
        c.parse_patches([{"przesuniecie": 0, "dlugosc_starego": 100, "dlugosc_nowego": 1024 ** 3}], 100)
        with mock.patch.object(c, "MAX_FILE_B", 30000):
            wynik = self.kod(self.przygotuj, [(0, 10, b"x" * 29000), (100, 10, b"y" * 29000)])
        self.assertEqual(wynik, "za-duzy")

    def test_obszar_binarny_i_srodek_znaku_nie_sa_edytowalne(self) -> None:
        plik = self.praca / "mieszany.dat"
        plik.write_bytes(b"tekst\n" + b"\x00\x01\x02" * 100 + "żółw\n".encode())
        base = {"sciezka": str(plik), "zmieniono_ns": self.wersja(plik)}
        for lata, kod in (([(0, 20, b"x")], "not-utf8"), ([(len(b"tekst\n" + b"\x00\x01\x02" * 100) + 1, 2, b"z")], "not-utf8")):
            with self.subTest(lata=lata):
                parametry = {**base, "lata": self.lata_json(lata)}
                self.assertEqual(self.kod(c.prepare, parametry, io.BytesIO(b"".join(n for _, _, n in lata)), self.z_koszem, self.kosz), kod)
        poczatek_znaku = len(b"tekst\n" + b"\x00\x01\x02" * 100)
        srodek = {**base, "lata": self.lata_json([(poczatek_znaku + 1, 1, b"z")])}
        self.assertEqual(self.kod(c.prepare, srodek, io.BytesIO(b"z"), self.z_koszem, self.kosz), "not-utf8")

    def test_nowa_tresc_musi_byc_poprawnym_utf8_bez_bajtu_zerowego(self) -> None:
        for nowe in (b"\xff\xfe", b"a\x00b", "ą".encode()[:1]):
            with self.subTest(nowe=nowe):
                self.assertEqual(self.kod(self.przygotuj, [(0, 6, nowe)]), "dane-niepoprawne")

    def test_nowa_tresc_dzielona_na_porcje_na_granicy_znaku_sklada_sie_poprawnie(self) -> None:
        nowa = ("zażółć gęślą jaźń 😀€" * 100).encode()
        wynik = self.zapisz([(0, 6, nowa)])
        self.assertEqual(self.duzy.read_bytes(), nowa + self.dane[6:])
        self.assertTrue(wynik["suma_zgodna"])


class TestWykonawcy(PodstawaDuzego):
    def test_operacje_trybu_porcjowego_trafiaja_do_modulu_a_pozostale_dalej(self) -> None:
        dalej = mock.Mock(return_value={"x": 1})
        wykonaj = c.wykonawca(dalej, self.kosz)
        wynik = wykonaj("edytor-duzy-czytaj", {"sciezka": str(self.duzy), "przesuniecie": 0}, self.z_koszem, io.BytesIO(), io.BytesIO())
        self.assertEqual(wynik["rozmiar"], len(self.dane))
        dalej.assert_not_called()
        self.assertEqual(wykonaj("lista", {}, self.z_koszem, io.BytesIO(), io.BytesIO()), {"x": 1})
        self.assertEqual(self.kod(wykonaj, "edytor-duzy-stan", [], self.z_koszem, io.BytesIO(), io.BytesIO()), "dane-niepoprawne")

    def test_operacje_sa_zarejestrowane_w_programie_i_w_usludze(self) -> None:
        from danaco_diagnostic.server_files import OPERACJE_DO_ODCZYTU, OPERACJE_Z_LIMITEM_JEDNOSTKI

        self.assertEqual(set(c.OPERATIONS), {"edytor-duzy-" + n for n in ("stan", "czytaj", "szukaj", "wiersz", "przygotuj", "zapisz")})
        self.assertTrue({"edytor-duzy-stan", "edytor-duzy-czytaj", "edytor-duzy-szukaj", "edytor-duzy-wiersz"} <= OPERACJE_DO_ODCZYTU)
        self.assertFalse({"edytor-duzy-przygotuj", "edytor-duzy-zapisz"} & OPERACJE_DO_ODCZYTU)
        self.assertTrue({"edytor-duzy-szukaj", "edytor-duzy-wiersz", "edytor-duzy-przygotuj", "edytor-duzy-zapisz"} <= OPERACJE_Z_LIMITEM_JEDNOSTKI)
