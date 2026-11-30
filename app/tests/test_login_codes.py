# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zgadywanie kodu z e-maila rozłożone na wiele prób oraz kolejność sprawdzeń przy zmianie zapomnianego hasła."""

from .base import HASLO_PROBNE
from .test_login import PUBLICZNY, PodstawaLogowania, Uwierzytelniacz
from .test_authentication import PodstawaUwierzytelniania

from danaco_diagnostic.authentication import LIMIT_BLEDNYCH_KODOW_NA_GODZINE, MAKS_PROB_KODU


class TestLimituBlednychKodow(PodstawaUwierzytelniania):
    def zly_kod(self, kod: str) -> str:
        return f"{(int(kod) + 1) % 1_000_000:06d}"

    def test_reset_bez_hasla_ma_laczny_limit_blednych_kodow_mimo_nowych_prosb(self) -> None:
        u = self.uwierzytelnianie()
        bledow = 0
        # Każda nowa prośba o reset daje nowy kod i nowe próby: łączny limit przerywa zgadywanie rozłożone na wiele próśb.
        for zrodlo in (f"10.0.0.{n}" for n in range(1, 50)):
            token = u.rozpocznij_reset(zrodlo)
            kod = u.nowy_kod(token, zrodlo)
            for _ in range(MAKS_PROB_KODU):
                if bledow >= LIMIT_BLEDNYCH_KODOW_NA_GODZINE:
                    self.assertEqual(self.kod(u.sprawdz_kod, token, zrodlo, kod), "kod-limit")
                    return
                self.assertEqual(self.kod(u.sprawdz_kod, token, zrodlo, self.zly_kod(kod)), "kod-zly")
                bledow += 1
        self.fail("limit błędnych kodów nie zadziałał")

    def test_limit_mija_po_godzinie(self) -> None:
        u = self.uwierzytelnianie()
        token = u.rozpocznij_reset("10.0.0.1")
        kod = u.nowy_kod(token, "10.0.0.1")
        for _ in range(MAKS_PROB_KODU):
            self.kod(u.sprawdz_kod, token, "10.0.0.1", self.zly_kod(kod))
        for numer in range(2, 5):
            zrodlo = f"10.0.1.{numer}"
            token = u.rozpocznij_reset(zrodlo)
            kod = u.nowy_kod(token, zrodlo)
            for _ in range(MAKS_PROB_KODU):
                self.kod(u.sprawdz_kod, token, zrodlo, self.zly_kod(kod))
        self.assertEqual(self.kod(u.sprawdz_kod, token, zrodlo, kod), "kod-limit")
        self.zegar.przesun(3601)
        token = u.rozpocznij_reset("10.0.2.1")
        u.sprawdz_kod(token, "10.0.2.1", u.nowy_kod(token, "10.0.2.1"))

    def test_obcy_bez_hasla_nie_blokuje_kodow_logowania_wlasciciela(self) -> None:
        u = self.uwierzytelnianie()
        for numer in range(1, 6):
            zrodlo = f"10.0.1.{numer}"
            token = u.rozpocznij_reset(zrodlo)
            kod = u.nowy_kod(token, zrodlo)
            for _ in range(MAKS_PROB_KODU):
                if self.kod(u.sprawdz_kod, token, zrodlo, self.zly_kod(kod)) == "kod-limit":
                    break
        token = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        u.sprawdz_kod(token, "10.0.0.1", u.nowy_kod(token, "10.0.0.1"))


class TestKoleiSprawdzenZmianyHasla(PodstawaLogowania):
    def test_za_krotkie_haslo_nie_zuzywa_wyzwania_klucza_dostepu(self) -> None:
        urzadzenie = Uwierzytelniacz()
        self.dodaj_urzadzenie(urzadzenie)
        start = self.logowanie.rozpocznij_reset("10.0.0.1", PUBLICZNY)
        kod = self.wiadomosci[-1]["Subject"].rsplit(" ", 1)[-1]
        odpowiedz = urzadzenie.podpisz(start["klucz_dostepu"])
        zadanie = {"logowanie": start["logowanie"], "kod": kod, "odpowiedz": odpowiedz}
        self.assertEqual(self.kod_bledu(self.logowanie.ustaw_zapomniane, {**zadanie, "nowe": "krotkie"}, "10.0.0.1", PUBLICZNY), "haslo-za-krotkie")
        # Ten sam podpis urządzenia i ten sam kod nadal są ważne: poprawione hasło kończy zmianę.
        wynik = self.logowanie.ustaw_zapomniane({**zadanie, "nowe": "odzyskane-haslo-1"}, "10.0.0.1", PUBLICZNY)
        self.uw.sprawdz_sesje(wynik["sesja"], "10.0.0.1", aktywnosc=False)
