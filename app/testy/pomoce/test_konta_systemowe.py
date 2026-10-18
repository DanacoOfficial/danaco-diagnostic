"""Atrapa konta systemowego z `pomoce/konta_systemowe.py`: wpis konta bez `/etc/passwd`, inne konta bez zmian, konto istniejące nie zasłaniane."""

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
        with konta_systemowe.udawaj_brakujace_konto("root", self.katalog / "dom-root"):
            self.assertEqual(pwd.getpwnam("root").pw_dir, "/root")
        self.assertFalse((self.katalog / "dom-root").exists())

    def test_podstawa_przypadkow_udaje_konto_probne(self) -> None:
        wpis = pwd.getpwnam(konta_systemowe.KONTO_PROBNE)
        if not konta_systemowe.konto_istnieje(konta_systemowe.KONTO_PROBNE):
            self.skipTest(f"konto {konta_systemowe.KONTO_PROBNE} istnieje w systemie")
        self.assertEqual(wpis.pw_name, konta_systemowe.KONTO_PROBNE)


class TestBezAtrapy(unittest.TestCase):
    def test_poza_podstawa_przypadkow_konto_probne_nie_jest_udawane(self) -> None:
        self.assertEqual(konta_systemowe.konto_istnieje("root"), True)
        self.assertEqual(konta_systemowe.konto_istnieje("konto-ktorego-nie-ma"), False)
