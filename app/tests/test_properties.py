# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import contextlib
import hashlib
import io
import os
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import explorer as e
from danaco_diagnostic import properties as w
from danaco_diagnostic.explorer import BladPliku
from danaco_diagnostic.trash_entries import Korzen

from .base import PrzypadekZKatalogiem


class _WpisNaInnymDysku:
    """Wpis katalogu, który wygląda, jakby leżał na innym urządzeniu."""

    def __init__(self, wpis: os.DirEntry) -> None:
        self.name, self.path = wpis.name, wpis.path
        self._wpis = wpis

    def stat(self, follow_symlinks: bool = True) -> SimpleNamespace:
        st = self._wpis.stat(follow_symlinks=follow_symlinks)
        pola = {nazwa: getattr(st, nazwa) for nazwa in dir(st) if nazwa.startswith("st_")}
        return SimpleNamespace(**{**pola, "st_dev": st.st_dev + 1})


class PodstawaWlasciwosci(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = str(self.katalog)
        (self.katalog / "a.txt").write_text("zażółć\n", encoding="utf-8")
        os.chmod(self.katalog / "a.txt", 0o640)
        (self.katalog / "drzewo" / "wew").mkdir(parents=True)
        (self.katalog / "drzewo" / "x.bin").write_bytes(b"\x00" * 1000)
        (self.katalog / "drzewo" / "wew" / "y.txt").write_text("abc")
        os.symlink("a.txt", self.katalog / "link")
        os.symlink("brak", self.katalog / "zepsuty")
        os.symlink(self.k + "/drzewo", self.katalog / "link-do-katalogu")

    def kod(self, funkcja, *argumenty) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            funkcja(*argumenty)
        return kontekst.exception.kod


class TestOdczytuWlasciwosci(PodstawaWlasciwosci):
    def test_plik_ma_prawa_rozmiar_wlasciciela_i_rozpoznana_zawartosc(self) -> None:
        wynik = w.odczyt({"sciezka": self.k + "/a.txt"}, [])
        self.assertEqual((wynik["typ"], wynik["nazwa"], wynik["rozmiar_b"]), ("plik", "a.txt", len("zażółć\n".encode())))
        self.assertEqual((wynik["prawa_oktalnie"], wynik["prawa_tekst"]), ("0640", "-rw-r-----"))
        self.assertEqual((wynik["mime"], wynik["rozpoznanie"], wynik["mime_z_nazwy"]), ("text/plain", "Tekst UTF-8", "text/plain"))
        self.assertEqual(wynik["uid"], os.getuid())
        self.assertRegex(wynik["zmieniono"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual((wynik["krytyczny"], wynik["kosz"], wynik["dowiazania_twarde"]), (False, False, 1))
        self.assertIsNotNone(wynik["system_plikow"])
        self.assertTrue(wynik["system_plikow"]["typ"])

    def test_katalog_liczy_wpisy_bezposrednie(self) -> None:
        wynik = w.odczyt({"sciezka": self.k + "/drzewo"}, [])
        self.assertEqual(wynik["typ"], "katalog")
        self.assertEqual(wynik["zawartosc"], {"wpisy": 2, "katalogi": 1, "pliki": 1, "inne": 0, "obcieto": False})
        self.assertIsNone(wynik["rozmiar_b"])
        self.assertNotIn("mime", wynik)

    def test_liczenie_wpisow_katalogu_ma_limit(self) -> None:
        with mock.patch.object(w, "MAKS_WPISOW_BEZPOSREDNICH", 1):
            wynik = w.odczyt({"sciezka": self.k + "/drzewo"}, [])
        self.assertEqual((wynik["zawartosc"]["wpisy"], wynik["zawartosc"]["obcieto"]), (1, True))

    def test_dowiazanie_pokazuje_cel_i_nie_jest_rozwijane(self) -> None:
        ok = w.odczyt({"sciezka": self.k + "/link"}, [])
        self.assertEqual((ok["typ"], ok["cel"], ok["cel_istnieje"], ok["cel_katalog"]), ("dowiazanie", "a.txt", True, False))
        self.assertEqual(ok["cel_sciezka"], self.k + "/a.txt")
        self.assertEqual(ok["rozpoznanie"], "Tekst UTF-8")
        zepsute = w.odczyt({"sciezka": self.k + "/zepsuty"}, [])
        self.assertEqual((zepsute["cel"], zepsute["cel_istnieje"]), ("brak", False))
        self.assertNotIn("mime", zepsute)
        katalogowe = w.odczyt({"sciezka": self.k + "/link-do-katalogu"}, [])
        self.assertEqual((katalogowe["typ"], katalogowe["cel_katalog"]), ("dowiazanie", True))
        self.assertNotIn("zawartosc", katalogowe)

    def test_plik_specjalny_ma_rodzaj_bez_odczytu_zawartosci(self) -> None:
        os.mkfifo(self.katalog / "potok")
        wynik = w.odczyt({"sciezka": self.k + "/potok"}, [])
        self.assertEqual((wynik["typ"], wynik["rodzaj_specjalny"]), ("inny", "potok FIFO"))
        self.assertNotIn("mime", wynik)

    def test_twarde_dowiazanie_ma_licznik(self) -> None:
        os.link(self.katalog / "a.txt", self.katalog / "twarde")
        self.assertEqual(w.odczyt({"sciezka": self.k + "/twarde"}, [])["dowiazania_twarde"], 2)

    def test_chronione_i_kosz_sa_oznaczone(self) -> None:
        self.assertTrue(w.odczyt({"sciezka": "/usr"}, [])["krytyczny"])
        kosz = self.katalog / "kosz"
        (kosz / "x").mkdir(parents=True)
        wynik = w.odczyt({"sciezka": str(kosz / "x")}, [Korzen(str(kosz), self.k)])
        self.assertTrue(wynik["kosz"])

    def test_odmowy_i_normalizacja_sciezki(self) -> None:
        self.assertEqual(self.kod(w.odczyt, {"sciezka": self.k + "/brak"}, []), "nie-ma")
        for zla in ("a.txt", "", None, "/a\x00b"):
            with self.subTest(zla=zla):
                self.assertEqual(self.kod(w.odczyt, {"sciezka": zla}, []), "sciezka-niepoprawna")
        wynik = w.odczyt({"sciezka": self.k + "/drzewo/wew/../../a.txt"}, [])
        self.assertEqual(wynik["sciezka"], self.k + "/a.txt")


class TestRozpoznawaniaZawartosci(PodstawaWlasciwosci):
    def test_rozpoznanie_po_poczatku_pliku(self) -> None:
        przypadki = {
            b"\x89PNG\r\n\x1a\n\x00\x00": "image/png", b"\xff\xd8\xff\xe0": "image/jpeg", b"%PDF-1.7\n": "application/pdf",
            b"PK\x03\x04rest": "application/zip", b"\x1f\x8b\x08": "application/gzip", b"\x7fELF\x02": "application/x-executable",
            b"SQLite format 3\x00": "application/vnd.sqlite3", b"RIFF\x00\x00\x00\x00WEBPVP8 ": "image/webp",
            b"#!/usr/bin/env python3\nprint(1)\n": "text/x-script", b"<?xml version='1.0'?><a/>": "application/xml",
            b"<!DOCTYPE html><html></html>": "text/html", b'{"a": [1, 2]}\n': "application/json", "zażółć".encode(): "text/plain",
            b"": "inode/x-empty", b"\x00\x01\x02\x03": "application/octet-stream", b"\xff\xfe\xfd\xfc\xfb" * 4: "application/octet-stream",
        }
        for probka, oczekiwany in przypadki.items():
            with self.subTest(probka=probka[:12]):
                self.assertEqual(w.rozpoznaj_zawartosc(probka)[0], oczekiwany)

    def test_znak_uciety_na_koncu_probki_nie_robi_z_tekstu_danych_binarnych(self) -> None:
        probka = ("a" * 100).encode() + "ó".encode()[:1]
        self.assertEqual(w.rozpoznaj_zawartosc(probka)[0], "text/plain")

    def test_rozpoznanie_przeciw_rozszerzeniu(self) -> None:
        (self.katalog / "obraz.txt").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
        wynik = w.odczyt({"sciezka": self.k + "/obraz.txt"}, [])
        self.assertEqual((wynik["mime"], wynik["mime_z_nazwy"]), ("image/png", "text/plain"))

    def test_systemy_pseudoplikow_nie_sa_czytane(self) -> None:
        wynik = w.odczyt({"sciezka": "/proc/self/status"}, [])
        self.assertNotIn("mime", wynik)

    def test_dowiazanie_do_systemu_pseudoplikow_nie_jest_czytane(self) -> None:
        os.symlink("/proc/self/status", self.katalog / "do-proc")
        with mock.patch.object(w.os, "open", side_effect=AssertionError("pseudoplik nie może być otwarty")):
            wynik = w.odczyt({"sciezka": self.k + "/do-proc"}, [])
        self.assertNotIn("mime", wynik)


class TestRozmiaruKatalogu(PodstawaWlasciwosci):
    def test_suma_po_drzewie_bez_dowiazan(self) -> None:
        wynik = w.rozmiar({"sciezka": self.k + "/drzewo"})
        self.assertEqual((wynik["rozmiar_b"], wynik["pliki"], wynik["katalogi"], wynik["dowiazania"]), (1003, 2, 1, 0))
        self.assertFalse(wynik["przerwane"])
        self.assertIsNone(wynik["powod"])
        self.assertGreaterEqual(wynik["na_dysku_b"], 0)

    def test_dowiazanie_do_katalogu_nie_jest_rozwijane(self) -> None:
        os.symlink(self.k + "/drzewo", self.katalog / "drzewo" / "petla")
        wynik = w.rozmiar({"sciezka": self.k + "/drzewo"})
        self.assertEqual((wynik["rozmiar_b"], wynik["dowiazania"]), (1003, 1))
        self.assertEqual(w.rozmiar({"sciezka": self.k + "/link-do-katalogu"})["pliki"], 0)

    def test_twarde_dowiazania_licza_sie_raz_na_dysku(self) -> None:
        przed = w.rozmiar({"sciezka": self.k + "/drzewo"})
        os.link(self.katalog / "drzewo" / "x.bin", self.katalog / "drzewo" / "x2.bin")
        po = w.rozmiar({"sciezka": self.k + "/drzewo"})
        self.assertEqual((po["pliki"], po["rozmiar_b"]), (3, 2003))
        self.assertEqual(po["na_dysku_b"], przed["na_dysku_b"])

    def test_pojedynczy_plik(self) -> None:
        wynik = w.rozmiar({"sciezka": self.k + "/a.txt"})
        self.assertEqual((wynik["rozmiar_b"], wynik["pliki"], wynik["przerwane"]), (len("zażółć\n".encode()), 1, False))

    def test_przekroczenie_liczby_wpisow_daje_wynik_czesciowy(self) -> None:
        with mock.patch.object(w, "MAKS_WPISOW_ROZMIARU", 2):
            wynik = w.rozmiar({"sciezka": self.k + "/drzewo"})
        self.assertEqual((wynik["przerwane"], wynik["powod"]), (True, "limit-wpisow"))

    def test_przekroczenie_czasu_daje_wynik_czesciowy(self) -> None:
        with mock.patch.object(w, "LIMIT_ROZMIARU_S", -1.0):
            wynik = w.rozmiar({"sciezka": self.k + "/drzewo"})
        self.assertEqual((wynik["przerwane"], wynik["powod"], wynik["rozmiar_b"]), (True, "limit-czasu", 0))

    def test_nie_wchodzi_na_inny_system_plikow(self) -> None:
        prawdziwy = os.scandir

        @contextlib.contextmanager
        def z_innym_dyskiem(sciezka):
            with prawdziwy(sciezka) as elementy:
                yield [_WpisNaInnymDysku(x) if x.name == "wew" else x for x in elementy]

        with mock.patch.object(w.os, "scandir", z_innym_dyskiem):
            wynik = w.rozmiar({"sciezka": self.k + "/drzewo"})
        self.assertEqual((wynik["pominiete_montowania"], wynik["pliki"], wynik["katalogi"], wynik["rozmiar_b"]), (1, 1, 1, 1000))

    def test_brak_wpisu(self) -> None:
        self.assertEqual(self.kod(w.rozmiar, {"sciezka": self.k + "/brak"}), "nie-ma")


class TestSumyKontrolnej(PodstawaWlasciwosci):
    def test_sha256_zgodna_z_hashlib(self) -> None:
        dane = os.urandom(3_000_000)
        (self.katalog / "duzy.bin").write_bytes(dane)
        wynik = w.suma({"sciezka": self.k + "/duzy.bin"})
        self.assertEqual(wynik["sha256"], hashlib.sha256(dane).hexdigest())
        self.assertEqual((wynik["rozmiar_b"], wynik["zmienil_sie"]), (len(dane), False))

    def test_pusty_plik(self) -> None:
        (self.katalog / "pusty").write_bytes(b"")
        self.assertEqual(w.suma({"sciezka": self.k + "/pusty"})["sha256"], hashlib.sha256(b"").hexdigest())

    def test_tylko_zwykle_pliki(self) -> None:
        os.mkfifo(self.katalog / "potok")
        for sciezka in ("/link", "/zepsuty", "/drzewo", "/potok"):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(self.kod(w.suma, {"sciezka": self.k + sciezka}), "nie-plik")
        self.assertEqual(self.kod(w.suma, {"sciezka": "/proc/self/status"}), "nie-plik")
        self.assertEqual(self.kod(w.suma, {"sciezka": self.k + "/brak"}), "nie-ma")

    def test_limit_rozmiaru(self) -> None:
        with mock.patch.object(w, "MAKS_SUMA_B", 3):
            self.assertEqual(self.kod(w.suma, {"sciezka": self.k + "/a.txt"}), "za-duzy")

    def test_limit_czasu(self) -> None:
        with mock.patch.object(w, "LIMIT_SUMY_S", -1.0):
            self.assertEqual(self.kod(w.suma, {"sciezka": self.k + "/a.txt"}), "limit-czasu")

    def test_plik_zmieniony_w_trakcie_jest_oznaczony(self) -> None:
        prawdziwy = os.read

        def czytaj_i_dopisz(deskryptor, ile):
            kawalek = prawdziwy(deskryptor, ile)
            with open(self.katalog / "a.txt", "ab") as plik:
                plik.write(b"x")
            return kawalek

        with mock.patch.object(w.os, "read", czytaj_i_dopisz):
            wynik = w.suma({"sciezka": self.k + "/a.txt"})
        self.assertTrue(wynik["zmienil_sie"])


class TestWykonawcyWlasciwosci(PodstawaWlasciwosci):
    def test_obce_operacje_ida_dalej_a_wlasne_nie(self) -> None:
        dalej = mock.Mock(return_value={"dalej": True})
        wykonaj = w.wykonawca(dalej, None)
        zasady = e.ZasadyKosza(None)
        self.assertEqual(wykonaj("lista", {"sciezka": self.k}, zasady, io.BytesIO(), io.BytesIO()), {"dalej": True})
        wynik = wykonaj("wlasciwosci-odczyt", {"sciezka": self.k + "/a.txt"}, zasady, io.BytesIO(), io.BytesIO())
        self.assertEqual(wynik["typ"], "plik")
        dalej.assert_called_once()

    def test_niepoprawne_parametry_i_bledy_systemu_sa_odmowami(self) -> None:
        wykonaj = w.wykonawca(mock.Mock(), None)
        zasady = e.ZasadyKosza(None)
        with self.assertRaises(BladPliku) as k:
            wykonaj("wlasciwosci-odczyt", ["a"], zasady, io.BytesIO(), io.BytesIO())
        self.assertEqual(k.exception.kod, "dane-niepoprawne")
        with mock.patch.object(w, "odczyt", side_effect=PermissionError(13, "Permission denied")):
            with self.assertRaises(BladPliku) as k:
                wykonaj("wlasciwosci-odczyt", {"sciezka": self.k}, zasady, io.BytesIO(), io.BytesIO())
        self.assertEqual(k.exception.kod, "brak-dostepu")
        with mock.patch.object(w, "odczyt", side_effect=TimeoutError()):
            with self.assertRaises(BladPliku) as k:
                wykonaj("wlasciwosci-odczyt", {"sciezka": self.k}, zasady, io.BytesIO(), io.BytesIO())
        self.assertEqual(k.exception.kod, "limit-czasu")

    def test_polecenie_pliki_zna_nowe_operacje(self) -> None:
        from danaco_diagnostic.__main__ import zbuduj_parser
        parser = zbuduj_parser()
        for operacja in w.OPERACJE:
            with self.subTest(operacja=operacja):
                self.assertEqual(parser.parse_args(["pliki", operacja, "-"]).operacja, operacja)

