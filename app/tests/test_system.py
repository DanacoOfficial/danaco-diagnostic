# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import os
import unittest
from unittest import mock

from danaco_diagnostic import system

from .base import FalszywyProc, FalszywyZegar, PrzypadekZKatalogiem

MEMINFO = """MemTotal:       1000000 kB
MemFree:         100000 kB
MemAvailable:    400000 kB
Buffers:          50000 kB
Cached:          200000 kB
SReclaimable:     10000 kB
SwapTotal:       500000 kB
SwapFree:        300000 kB
HugePages_Total:       0
"""
VMSTAT = "pswpin 100\npswpout 200\noom_kill 3\npgfault 5\n"
PSI = "some avg10=1.50 avg60=0.50 avg300=0.10 total=10\nfull avg10=0.25 avg60=0.10 avg300=0.05 total=5\n"


class TestSystemu(PrzypadekZKatalogiem):
    def przygotuj_proc(self) -> FalszywyProc:
        proc = FalszywyProc(self.katalog)
        proc.zapisz("meminfo", MEMINFO)
        proc.zapisz("vmstat", VMSTAT)
        proc.zapisz("loadavg", "0.50 0.40 0.30 1/100 1234\n")
        (proc.korzen / "pressure").mkdir()
        for zasob in ("cpu", "memory", "io"):
            (proc.korzen / "pressure" / zasob).write_text(PSI, encoding="utf-8")
        proc.zapisz("mounts", "")
        return proc

    def test_pamiec_i_swap(self) -> None:
        proc = self.przygotuj_proc()
        k = self.kontekst(proc=proc)
        zegar = FalszywyZegar(100.0)
        with mock.patch("danaco_diagnostic.system.time.monotonic", zegar):
            pierwsza = system._pamiec(k)
            proc.zapisz("vmstat", "pswpin 300\npswpout 700\noom_kill 3\n")
            zegar.przesun(10)
            druga = system._pamiec(k)
        self.assertEqual(pierwsza["razem_b"], 1_000_000 * 1024)
        self.assertEqual(pierwsza["dostepne_b"], 400_000 * 1024)
        self.assertEqual(pierwsza["uzyte_b"], 600_000 * 1024)
        self.assertEqual(pierwsza["podreczna_b"], 260_000 * 1024)
        self.assertEqual(pierwsza["swap_uzyte_b"], 200_000 * 1024)
        self.assertEqual(pierwsza["oom_od_rozruchu"], 3)
        self.assertIsNone(pierwsza["wymiana_we_na_s"])
        self.assertEqual(druga["wymiana_we_na_s"], 20.0)
        self.assertEqual(druga["wymiana_wy_na_s"], 50.0)

    def test_procesor_z_roznicy_licznikow(self) -> None:
        proc = self.przygotuj_proc()
        k = self.kontekst(proc=proc)
        pierwszy = system._procesor(k)
        self.assertIsNone(pierwszy["uzycie_proc"])
        self.assertEqual(pierwszy["watki"], 2)
        self.assertEqual(pierwszy["obciazenie"], [0.5, 0.4, 0.3])
        self.assertEqual(pierwszy["psi"]["cpu_some10"], 1.5)
        self.assertEqual(pierwszy["psi"]["pamiec_full10"], 0.25)
        proc.zapisz("stat", "cpu  200 0 200 900 0 0 0 0 0 0\ncpu0 100 0 100 450 0 0 0 0 0 0\ncpu1 100 0 100 450 0 0 0 0 0 0\nbtime 1\n")
        drugi = system._procesor(k)
        self.assertEqual(drugi["uzycie_proc"], 66.7)

    def test_dyski_deduplikacja_i_filtr(self) -> None:
        proc = self.przygotuj_proc()
        proc.zapisz("mounts", "/dev/md5 /danaco-nexus ext4 rw 0 0\n/dev/md5 /var/crash ext4 rw 0 0\ntmpfs /run tmpfs rw 0 0\n"
                              "/dev/loop0 /danaco-nexus/danaco-vm-windows ext4 rw 0 0\n/dev/sdb1 /mnt/z\\040spacja vfat rw 0 0\nserwer:/x /nfs nfs4 rw 0 0\n")
        k = self.kontekst(proc=proc)
        urzadzenia = {"/danaco-nexus": 1, "/var/crash": 1, "/danaco-nexus/danaco-vm-windows": 2, "/mnt/z spacja": 3}

        def falszywy_stat(sciezka: str) -> os.stat_result:
            if sciezka not in urzadzenia:
                raise OSError("brak")
            wartosci = [0] * 10
            wartosci[2] = urzadzenia[sciezka]
            return os.stat_result(wartosci)

        def falszywy_statvfs(sciezka: str) -> os.statvfs_result:
            return os.statvfs_result((4096, 4096, 1000, 200, 150, 100, 40, 40, 0, 255))

        wynik = system._dyski(k, falszywy_statvfs, falszywy_stat)
        self.assertEqual([d["punkt"] for d in wynik], ["/danaco-nexus", "/danaco-nexus/danaco-vm-windows", "/mnt/z spacja"])
        pierwszy = wynik[0]
        self.assertEqual(pierwszy["razem_b"], 1000 * 4096)
        self.assertEqual(pierwszy["wolne_b"], 150 * 4096)
        self.assertEqual(pierwszy["uzycie_proc"], round(100 * 800 / 950, 1))
        self.assertEqual(pierwszy["inody_proc"], 60.0)

    def test_dyski_katalog_glowny_serwera_zamiast_aliasu_i_krotszych_punktow(self) -> None:
        proc = self.przygotuj_proc()
        proc.zapisz("mounts", "/dev/md3 / ext4 rw 0 0\n/dev/md5 /var/tmp ext4 rw 0 0\n/dev/md5 /danaco ext4 rw 0 0\n/dev/md5 /danaco-nexus ext4 rw 0 0\n"
                              "/dev/loop1 /danaco/danaco-vm-linux ext4 rw 0 0\n/dev/loop1 /danaco-nexus/danaco-vm-linux ext4 rw 0 0\n")
        k = self.kontekst(proc=proc)
        punkty = {"/": (1, 2), "/var/tmp": (5, 777), "/danaco": (5, 2), "/danaco-nexus": (5, 2), "/danaco/danaco-vm-linux": (6, 2), "/danaco-nexus/danaco-vm-linux": (6, 2)}
        wspolne = {"/var": (1, 30), "/danaco": (5, 2), "/danaco-nexus": (5, 2)}

        def falszywy_stat(sciezka: str) -> os.stat_result:
            dev, ino = punkty[sciezka] if sciezka in punkty else wspolne[sciezka]
            wartosci = [0] * 10
            wartosci[1], wartosci[2] = ino, dev
            return os.stat_result(wartosci)

        def falszywy_statvfs(sciezka: str) -> os.statvfs_result:
            return os.statvfs_result((4096, 4096, 1000, 200, 150, 100, 40, 40, 0, 255))

        wynik = system._dyski(k, falszywy_statvfs, falszywy_stat)
        self.assertEqual([d["punkt"] for d in wynik], ["/", "/danaco-nexus", "/danaco-nexus/danaco-vm-linux"])

    def test_dyski_alias_zostaje_gdy_urzadzenie_nie_ma_innego_punktu(self) -> None:
        proc = self.przygotuj_proc()
        proc.zapisz("mounts", "/dev/md5 /danaco ext4 rw 0 0\n/dev/md3 /danaco-nexus ext4 rw 0 0\n")
        k = self.kontekst(proc=proc)
        tozsamosci = {"/danaco": (5, 2), "/danaco-nexus": (3, 2)}

        def falszywy_stat(sciezka: str) -> os.stat_result:
            dev, ino = tozsamosci[sciezka]
            wartosci = [0] * 10
            wartosci[1], wartosci[2] = ino, dev
            return os.stat_result(wartosci)

        wynik = system._dyski(k, lambda sciezka: os.statvfs_result((4096, 4096, 1000, 200, 150, 100, 40, 40, 0, 255)), falszywy_stat)
        self.assertEqual([d["punkt"] for d in wynik], ["/danaco", "/danaco-nexus"])

    def test_blad_jednego_zrodla_nie_psuje_pozostalych(self) -> None:
        proc = self.przygotuj_proc()
        (proc.korzen / "loadavg").unlink()
        wynik = system.zbierz(self.kontekst(proc=proc))
        self.assertIs(wynik["procesor"]["dostepne"], False)
        self.assertIn("powod", wynik["procesor"])
        self.assertEqual(wynik["pamiec"]["razem_b"], 1_000_000 * 1024)
        self.assertEqual(wynik["dyski"], [])

    def test_rozruch(self) -> None:
        proc = self.przygotuj_proc()
        wynik = system.zbierz(self.kontekst(proc=proc))
        self.assertRegex(wynik["rozruch"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


if __name__ == "__main__":
    unittest.main()
