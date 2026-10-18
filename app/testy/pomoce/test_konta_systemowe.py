"""Atrapa kont systemowych z `pomoce/konta_systemowe.py`: wpisy kont Danaco bez `/etc/passwd`, inne konta bez zmian, konta istniejące nie zasłaniane."""

import grp
import os
import pwd
import unittest

from testy.pomoce import konta_systemowe
from testy.pomoce.podstawa import PrzypadekZKatalogiem


class TestAtrapyKonta(PrzypadekZKatalogiem):
    def test_brakujace_konto_dostaje_wpis_z_uid_procesu_i_domem_w_katalogu(self) -> None:
        with konta_systemowe.udawaj_brakujace_konto("konto-ktorego-nie-ma", self.katalog / "dom"):
            wpis = pwd.getpwnam("konto-ktorego-nie-ma")
            self.assertEqual((wpis.pw_name, wpis.pw_uid, wpis.pw_gid, wpis.pw_dir), ("konto-ktorego-nie-ma", os.geteuid(), os.getegid(), str(self.katalog / "dom")))
            self.assertTrue((self.katalog / "dom").is_dir())
            self.assertEqual(grp.getgrnam("konto-ktorego-nie-ma").gr_gid, os.getegid())
            self.assertEqual(pwd.getpwnam("root").pw_uid, 0)
            with self.assertRaises(KeyError):
                pwd.getpwnam("inne-konto-ktorego-nie-ma")
        with self.assertRaises(KeyError):
            pwd.getpwnam("konto-ktorego-nie-ma")

    def test_konto_istniejace_nie_jest_zaslaniane(self) -> None:
        with konta_systemowe.udawaj_brakujace_konta(["root"], self.katalog / "domy"):
            self.assertEqual(pwd.getpwnam("root").pw_dir, "/root")
        self.assertFalse((self.katalog / "domy").exists())

    def test_wiele_kont_dostaje_domy_pod_wspolnym_korzeniem(self) -> None:
        nazwy = ("konto-a-ktorego-nie-ma", "konto-b-ktorego-nie-ma")
        with konta_systemowe.udawaj_brakujace_konta(nazwy, self.katalog / "domy"):
            for nazwa in nazwy:
                self.assertEqual(pwd.getpwnam(nazwa).pw_dir, str(self.katalog / "domy" / nazwa))
                self.assertTrue((self.katalog / "domy" / nazwa).is_dir())
                self.assertEqual(grp.getgrnam(nazwa).gr_name, nazwa)
        for nazwa in nazwy:
            with self.assertRaises(KeyError):
                pwd.getpwnam(nazwa)

    def test_podstawa_przypadkow_udaje_konta_danaco_poza_katalogiem_testu(self) -> None:
        for nazwa in konta_systemowe.KONTA_PROBNE:
            with self.subTest(konto=nazwa):
                wpis = pwd.getpwnam(nazwa)
                self.assertEqual(wpis.pw_name, nazwa)
                self.assertEqual(grp.getgrnam(nazwa).gr_name, nazwa)
                # Konto istniejące w systemie (serwer testów) zostaje prawdziwe; udawane ma dom w katalogu domów kont.
                if wpis.pw_dir.startswith(str(self.domy_kont)):
                    self.assertEqual(wpis.pw_dir, str(self.domy_kont / nazwa))
                    self.assertTrue((self.domy_kont / nazwa).is_dir())
        # Katalog testu zostaje pusty: domy kont leżą obok niego.
        self.assertEqual(list(self.katalog.iterdir()), [])

    def test_kont_uzytkownikow_jest_trzy_a_nazwa_programu_nie_jest_kontem(self) -> None:
        self.assertEqual(konta_systemowe.KONTA_PROBNE, ("danaco-official", "danaco-diagnostic-agent", "danaco-agent"))
        self.assertEqual(konta_systemowe.KONTO_PROBNE, konta_systemowe.KONTO_ASYSTENTA)
        self.assertNotIn("danaco-diagnostic", konta_systemowe.KONTA_PROBNE)


class TestBezAtrapy(unittest.TestCase):
    def test_poza_podstawa_przypadkow_konta_nie_sa_udawane(self) -> None:
        self.assertEqual(konta_systemowe.konto_istnieje("root"), True)
        self.assertEqual(konta_systemowe.konto_istnieje("konto-ktorego-nie-ma"), False)
