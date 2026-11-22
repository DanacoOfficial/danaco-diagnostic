# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Nazwy plików spoza UTF-8 i bardzo długie nazwy w operacjach eksploratora (usterki wykryte na instancji próbnej 11.10.2026)."""

import io
import json
import os
import sys
from pathlib import Path
from unittest import mock

from danaco_diagnostic import zip_archive, explorer as e
from danaco_diagnostic.explorer import BladPliku
from danaco_diagnostic.trash_entries import Korzen

from .base import PrzypadekZKatalogiem

NAZWA_ZLA = os.fsdecode(b"zly-\xff-bajt.txt")


class TestNazwSpozaUtf8(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = str(self.katalog)
        (self.katalog / "dobry.txt").write_text("a", encoding="utf-8")
        (self.katalog / NAZWA_ZLA).write_text("x", encoding="utf-8")

    def test_lista_pokazuje_nazwe_z_znakiem_zastepczym_i_znacznikiem(self) -> None:
        wynik = e.lista(self.k)
        zly = next(w for w in wynik["wpisy"] if w.get("nieczytelna"))
        self.assertEqual(zly["nazwa"], "zly-�-bajt.txt")
        self.assertNotIn("nieczytelna", next(w for w in wynik["wpisy"] if w["nazwa"] == "dobry.txt"))
        # Cały wynik da się zapisać jako JSON w UTF-8 (wcześniej jeden taki plik uniemożliwiał pokazanie katalogu).
        self.assertEqual(json.loads(e.zakoduj_json(wynik))["razem"], 2)

    def test_szukanie_zwraca_wpis_z_nieczytelna_sciezka(self) -> None:
        wynik = e.szukaj(self.k, "bajt")
        self.assertEqual(len(wynik["wyniki"]), 1)
        self.assertTrue(wynik["wyniki"][0]["nieczytelna"])
        self.assertNotIn("\udcff", json.loads(e.zakoduj_json(wynik))["wyniki"][0]["sciezka"])

    def test_wiersz_polecen_nie_konczy_sie_wyjatkiem_kodowania(self) -> None:
        wyjscie = io.BytesIO()
        with mock.patch.object(sys, "stdout", mock.Mock(buffer=wyjscie)), mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO())):
            self.assertEqual(e.main("lista", json.dumps({"sciezka": self.k}), None), 0)
        self.assertEqual(json.loads(wyjscie.getvalue())["razem"], 2)

    def test_odmowa_z_nazwa_spoza_utf8_tez_jest_poprawnym_json(self) -> None:
        bledy = io.BytesIO()
        with mock.patch.object(sys, "stderr", mock.Mock(buffer=bledy)), mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO())):
            self.assertEqual(e.main("lista", json.dumps({"sciezka": self.k + "/" + "\\udcff"}), None), 2)
        self.assertEqual(json.loads(bledy.getvalue())["kod"], "nie-ma")

    def test_oczyszczanie_nie_rusza_zwyklych_tekstow(self) -> None:
        wejscie = {"a": ["zażółć", 1, None, {"b": "ok"}]}
        self.assertEqual(e.oczysc_dla_json(wejscie), wejscie)

    def test_wpis_kosza_ma_znacznik_nieczytelnej_nazwy(self) -> None:
        from danaco_diagnostic import trash_entries

        kosz = self.katalog / "kosz"
        (kosz / "tmp").mkdir(parents=True)
        (kosz / "tmp" / os.fsdecode(b"2026-10-11T10-00-00-1-1_zly-\xff.txt")).write_text("x", encoding="utf-8")
        (kosz / "tmp" / "2026-10-11T10-00-01-1-2_dobry.txt").write_text("x", encoding="utf-8")
        with mock.patch.object(trash_entries, "znajdz_korzenie", return_value=[Korzen(str(kosz), "/")]):
            wynik = trash_entries.lista(kosz, e.ZasadyKosza(Path("/bin/true")))
        zly = next(w for w in wynik["wpisy"] if w.get("nieczytelna"))
        self.assertIn("�", zly["nazwa"])
        self.assertEqual(len(json.loads(e.zakoduj_json(wynik))["wpisy"]), 2)


class TestDlugichNazw(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = str(self.katalog)

    def test_nazwa_tymczasowa_miesci_sie_w_limicie_nazwy_pliku(self) -> None:
        for nazwa in ("a" * 255, "ą" * 127, "x" * 10, "ż" * 100 + "b" * 55):
            with self.subTest(dlugosc=len(nazwa.encode())):
                tymczasowa = e.nazwa_tymczasowa(nazwa, "danaco-zapis")
                self.assertLessEqual(len(os.fsencode(tymczasowa)), e.MAKS_DLUGOSC_NAZWY)
                self.assertTrue(tymczasowa.startswith("."))
                self.assertTrue(tymczasowa.endswith(f".danaco-zapis-{os.getpid()}"))

    def test_zapis_i_wyslanie_pliku_o_prawie_maksymalnej_nazwie(self) -> None:
        nazwa = "d" * 251
        sciezka = f"{self.k}/{nazwa}"
        e.zapisz(sciezka, b"abc\n", None)
        odczyt = e.tekst(sciezka)
        e.zapisz(sciezka, b"abcd\n", odczyt["zmieniono_ns"])
        self.assertEqual((self.katalog / nazwa).read_bytes(), b"abcd\n")
        e.wyslij(self.k, nazwa, 2, True, io.BytesIO(b"zz"))
        self.assertEqual((self.katalog / nazwa).read_bytes(), b"zz")
        self.assertEqual(sorted(p.name for p in self.katalog.iterdir()), [nazwa])

    def test_pakowanie_katalogu_o_prawie_maksymalnej_nazwie_archiwum(self) -> None:
        (self.katalog / "zrodlo").mkdir()
        (self.katalog / "zrodlo" / "plik.txt").write_text("x", encoding="utf-8")
        nazwa = "z" * 250
        wynik = zip_archive.spakuj({"sciezka": self.k + "/zrodlo", "nazwa": nazwa}, e.ZasadyKosza(None), [])
        self.assertEqual(wynik["status"], "spakowano")
        self.assertTrue((self.katalog / (nazwa + ".zip")).is_file())


class TestOdczytuPlikuBezBlokowania(PrzypadekZKatalogiem):
    def test_kolejka_fifo_jest_odrzucana_bez_czekania_na_piszacego(self) -> None:
        fifo = self.katalog / "kolejka"
        os.mkfifo(fifo)
        with self.assertRaises(BladPliku) as kontekst:
            e.otworz_zwykly(str(fifo))
        self.assertEqual(kontekst.exception.kod, "nie-plik")

    def test_wersja_pochodzi_z_otwartego_pliku(self) -> None:
        plik = self.katalog / "a.txt"
        plik.write_text("abc", encoding="utf-8")
        uchwyt, st = e.otworz_zwykly(str(plik))
        with uchwyt:
            self.assertEqual(e.wersja_pliku(st), e.wersja_pliku(os.stat(plik)))
            self.assertEqual(uchwyt.read(), b"abc")
