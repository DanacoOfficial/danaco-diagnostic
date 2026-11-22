# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kontrola uprawnień przed przygotowaniem naprawy (preflight): przeładowanie sieci (polkit) i zwolnienie pamięci podręcznej (`drop_caches`)."""

from __future__ import annotations

import errno
import os
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import repair_preflight as pf
from danaco_diagnostic.context import BladPolecenia

from .base import PrzypadekZKatalogiem
from .test_actions import PodstawaAkcji


class FalszywyKontekst:
    def __init__(self, odpowiedz: tuple[int, str] | Exception) -> None:
        self.odpowiedz = odpowiedz
        self.polecenia: list[list[str]] = []

    def uruchom(self, argv: list[str], czas_s: float = 5.0) -> tuple[int, str]:
        self.polecenia.append(argv)
        if isinstance(self.odpowiedz, Exception):
            raise self.odpowiedz
        return self.odpowiedz


class TestPrzeladowaniaSieci(unittest.TestCase):
    def sprawdz(self, odpowiedz: tuple[int, str] | Exception, euid: int = 1000) -> tuple[pf.Preflight, FalszywyKontekst]:
        k = FalszywyKontekst(odpowiedz)
        return pf.przeladowanie_sieci(k, euid=lambda: euid, pid=lambda: 4242), k

    def test_polkit_zezwala_kod_0(self) -> None:
        wynik, k = self.sprawdz((0, ""))
        self.assertEqual((wynik.ok, wynik.rozstrzygajacy, wynik.powod), (True, True, None))
        self.assertEqual(k.polecenia, [["pkcheck", "--action-id", "org.freedesktop.network1.reload", "--process", "4242"]])

    def test_odmowa_polkit_kody_1_2_3_jest_rozstrzygajaca_i_ma_powod_po_polsku(self) -> None:
        for kod in (1, 2, 3):
            with self.subTest(kod=kod):
                wynik, _ = self.sprawdz((kod, ""))
                self.assertEqual((wynik.ok, wynik.rozstrzygajacy), (False, True))
                self.assertIn("org.freedesktop.network1.reload", wynik.powod or "")
                self.assertIn(f"pkcheck: kod {kod}", wynik.powod or "")
                self.assertIn("administrator serwera", wynik.powod or "")

    def test_root_nie_potrzebuje_polkit_i_nie_uruchamia_polecenia(self) -> None:
        wynik, k = self.sprawdz((1, ""), euid=0)
        self.assertEqual((wynik.ok, wynik.rozstrzygajacy), (True, True))
        self.assertEqual(k.polecenia, [])

    def test_brak_pkcheck_albo_nieznany_kod_to_brak_rozstrzygniecia_a_nie_odmowa(self) -> None:
        for odpowiedz in (BladPolecenia("Polecenie pkcheck nie jest zainstalowane na tym serwerze."), (127, "boom"), (-1, "")):
            with self.subTest(odpowiedz=odpowiedz):
                wynik, _ = self.sprawdz(odpowiedz)
                self.assertEqual((wynik.ok, wynik.rozstrzygajacy, wynik.powod), (True, False, None))
                self.assertIn("nie jest sprawdzone", wynik.szczegoly)

    def test_jako_slownik(self) -> None:
        wynik, _ = self.sprawdz((1, ""))
        self.assertEqual(set(wynik.jako_slownik()), {"ok", "rozstrzygajacy", "powod", "szczegoly"})


class TestZrzutuPamieci(PrzypadekZKatalogiem):
    def plik(self, tryb: int) -> str:
        sciezka = self.katalog / "drop_caches"
        sciezka.write_text("", encoding="ascii")
        sciezka.chmod(tryb)
        return str(sciezka)

    def test_plik_do_zapisu_przechodzi_kontrole_i_nie_dostaje_zadnych_danych(self) -> None:
        sciezka = self.plik(0o644)
        wynik = pf.zrzut_pamieci_podrecznej(sciezka)
        self.assertEqual((wynik.ok, wynik.rozstrzygajacy), (True, True))
        self.assertEqual(Path(sciezka).read_text(encoding="ascii"), "")

    @unittest.skipIf(os.geteuid() == 0, "root omija prawa pliku")
    def test_plik_bez_prawa_zapisu_to_rozstrzygajaca_odmowa(self) -> None:
        wynik = pf.zrzut_pamieci_podrecznej(self.plik(0o444))
        self.assertEqual((wynik.ok, wynik.rozstrzygajacy), (False, True))
        self.assertIn("/proc/sys/vm/drop_caches", wynik.powod or "")
        self.assertIn("administrator serwera", wynik.powod or "")

    def test_system_plikow_tylko_do_odczytu_to_odmowa_z_powodem_o_ochronie_jadra(self) -> None:
        with mock.patch.object(pf.os, "open", side_effect=OSError(errno.EROFS, "Read-only file system")):
            wynik = pf.zrzut_pamieci_podrecznej("/proc/sys/vm/drop_caches")
        self.assertEqual((wynik.ok, wynik.rozstrzygajacy), (False, True))
        self.assertIn("ProtectKernelTunables", wynik.powod or "")

    def test_brak_pliku_i_inne_bledy_nie_sa_odmowa(self) -> None:
        for blad in (errno.ENOENT, errno.EISDIR, errno.EIO):
            with self.subTest(blad=blad), mock.patch.object(pf.os, "open", side_effect=OSError(blad, os.strerror(blad))):
                wynik = pf.zrzut_pamieci_podrecznej("/proc/sys/vm/drop_caches")
                self.assertEqual((wynik.ok, wynik.rozstrzygajacy, wynik.powod), (True, False, None))


class TestPrzygotowaniaRecznychNapraw(PodstawaAkcji):
    """Ręczne okno naprawy odmawia z tym samym powodem co kolejka, zamiast pokazywać naprawę, która się nie uda."""

    def bez_roota(self) -> Any:
        return mock.patch("danaco_diagnostic.repair_preflight.os.geteuid", return_value=1000)

    def test_tunel_bez_uprawnien_polkit_jest_odmowa_przy_przygotowaniu(self) -> None:
        self.pkcheck_rc = 2
        with self.bez_roota(), self.assertRaises(Exception) as blad:
            self.przygotuj("uruchom-ponownie-tunel")
        self.assertEqual(blad.exception.kod, "cel-niedozwolony")
        self.assertIn("org.freedesktop.network1.reload", blad.exception.komunikat)
        self.assertFalse([p for p in self.polecenia if p[:2] == ["networkctl", "reload"]])
        wpis = next(w for w in self.dziennik.ostatnie_akcje(10) if w.get("zdarzenie") == "przygotuj")
        self.assertEqual(wpis["wynik"], "odmowa:cel-niedozwolony")

    def test_pamiec_podreczna_bez_prawa_zapisu_jest_odmowa_przy_przygotowaniu(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root omija prawa pliku")
        sciezka = self.katalog / "drop_caches"
        sciezka.write_text("", encoding="ascii")
        sciezka.chmod(0o444)
        self.assertEqual(self.kod_bledu(self.przygotuj, "zwolnij-pamiec-podreczna"), "cel-niedozwolony")

    def test_pamiec_podreczna_z_prawem_zapisu_przygotowuje_sie_jak_dotad(self) -> None:
        (self.katalog / "drop_caches").write_text("", encoding="ascii")
        self.assertTrue(self.przygotuj("zwolnij-pamiec-podreczna")["ok"])
