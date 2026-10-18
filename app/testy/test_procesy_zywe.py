"""Odczyt `procesy-zywe` (`procesy_lista.odczytaj_zywe`): numer i czas startu każdego żywego procesu, z którym strona uzgadnia swoje listy."""

import unittest
from unittest import mock

from danaco_diagnostic import odczyty_zarzadzania, procesy, procesy_lista
from danaco_diagnostic.kontekst import Kontekst, unix_z_iso
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import FalszywyProc, PrzypadekZKatalogiem, ustawienia_probne


class TestOdczytuZywychProcesow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.proc = FalszywyProc(self.katalog)
        self.proc.dodaj(100, "nginx", uid=0, argv=["/usr/sbin/nginx"], cgroup="/system.slice/nginx.service", start=4200)
        self.proc.dodaj(250, "node", uid=61234, argv=["/usr/bin/node", "serwer.js"], start=777000)

    def odczyt(self, parametry: dict | None = None) -> dict:
        return procesy_lista.odczytaj_zywe(self.kontekst(proc=self.proc), parametry)

    def test_ksztalt_to_pary_numer_i_czas_startu_oraz_czas_pobrania(self) -> None:
        wynik = self.odczyt()
        self.assertEqual(sorted(wynik), ["pobrano", "zywe"])
        self.assertEqual(sorted(wynik["zywe"]), [[1, "10"], [100, "4200"], [250, "777000"]])
        for pid, start in wynik["zywe"]:
            self.assertIsInstance(pid, int)
            self.assertIsInstance(start, str)

    def test_pobrano_to_czas_kontekstu_a_parametry_sa_ignorowane(self) -> None:
        k = self.kontekst(proc=self.proc)
        for parametry in (None, {}, {"cokolwiek": 1}):
            with self.subTest(parametry=parametry):
                wynik = procesy_lista.odczytaj_zywe(k, parametry)
                self.assertAlmostEqual(unix_z_iso(wynik["pobrano"]), k.teraz_unix(), delta=1.0)

    def test_proces_ktory_zniknal_w_trakcie_odczytu_jest_pomijany(self) -> None:
        (self.proc.korzen / "250" / "stat").unlink()
        self.assertEqual(sorted(pid for pid, _ in self.odczyt()["zywe"]), [1, 100])

    def test_odczyt_omija_pamiec_podreczna_tabeli_procesow(self) -> None:
        with mock.patch.object(procesy, "odczytaj_tabele", wraps=procesy.odczytaj_tabele) as tabela:
            self.odczyt()
        self.assertEqual(tabela.call_args.kwargs.get("z_pamiecia"), False)

    def test_blad_odczytu_systemu_to_blad_wykonania(self) -> None:
        with mock.patch.object(procesy, "odczytaj_tabele", side_effect=OSError("brak /proc")):
            with self.assertRaises(BladAkcji) as blad:
                self.odczyt()
        self.assertEqual(blad.exception.kod, "blad-wykonania")
        self.assertEqual(blad.exception.komunikat, "Nie udało się odczytać listy procesów z systemu.")

    def test_brak_katalogu_proc_to_blad_wykonania(self) -> None:
        k = Kontekst(ustawienia_probne(self.katalog), proc=self.katalog / "nie-ma-proc")
        with self.assertRaises(BladAkcji) as blad:
            procesy_lista.odczytaj_zywe(k, None)
        self.assertEqual(blad.exception.kod, "blad-wykonania")

    def test_odczyt_jest_zarejestrowany_pod_nazwa_procesy_zywe(self) -> None:
        self.assertIs(odczyty_zarzadzania.ODCZYTY["procesy-zywe"], procesy_lista.odczytaj_zywe)


if __name__ == "__main__":
    unittest.main()
