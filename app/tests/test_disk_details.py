# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import os
import stat
import threading
import time
import unittest
from typing import Any

from danaco_diagnostic import disk_details as ds
from danaco_diagnostic.context import BladPolecenia
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem

FINDMNT = {"filesystems": [{
    "target": "/", "source": "/dev/md3", "fstype": "ext4", "options": "rw,relatime", "size": 100 * 1024**3, "used": 40 * 1024**3, "avail": 55 * 1024**3, "use%": "40%",
    "children": [
        {"target": "/sys", "source": "sysfs", "fstype": "sysfs", "options": "rw,nosuid", "size": 0, "used": 0, "avail": 0, "use%": "-", "children": [
            {"target": "/sys/fs/cgroup", "source": "cgroup2", "fstype": "cgroup2", "options": "rw", "size": 0, "used": 0, "avail": 0, "use%": "-"}]},
        {"target": "/boot", "source": "/dev/md2", "fstype": "ext4", "options": "ro,noexec,relatime", "size": 1024**3, "used": 512 * 1024**2, "avail": 400 * 1024**2, "use%": "50%"},
        {"target": "/var/lib/docker/overlay2/abc/merged", "source": "overlay", "fstype": "overlay", "options": "rw", "size": 100 * 1024**3, "used": 40 * 1024**3, "avail": 55 * 1024**3, "use%": "40%"},
        {"target": "/run/credentials/x.service", "source": "tmpfs", "fstype": "tmpfs", "options": "ro,nosuid", "size": 1024, "used": 0, "avail": 1024, "use%": "0%"},
        {"target": "/danaco-nexus", "source": "/dev/md4", "fstype": "xfs", "options": "rw,noexec", "size": 0, "used": None, "avail": None, "use%": "-"},
    ],
}]}


class PodstawaDyskow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.korzen = self.katalog / "korzen"
        (self.korzen / "dane/podkatalog").mkdir(parents=True)
        self.polecenia: list[list[str]] = []
        self.kod = 0
        self.findmnt: Any = FINDMNT

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia.append(argv)
        if argv[0] == "findmnt":
            if isinstance(self.findmnt, Exception):
                raise self.findmnt
            return self.kod, json.dumps(self.findmnt) if not isinstance(self.findmnt, str) else self.findmnt
        if argv[0] == "systemd-run":
            return self.kod, ""
        return 1, ""

    def kontekst_dyskow(self) -> Any:
        return self.kontekst(wykonawca=self.wykonawca, korzen=self.korzen)


class TestMontowan(PodstawaDyskow):
    def test_lista_bez_montowan_kontenerow_i_z_flagami(self) -> None:
        dane = ds.odczytaj_montowania(self.kontekst_dyskow())
        cele = [m["cel"] for m in dane["montowania"]]
        self.assertEqual(cele, ["/", "/sys", "/sys/fs/cgroup", "/boot", "/danaco-nexus"])
        self.assertEqual(dane["pominiete"], 2)
        m = {x["cel"]: x for x in dane["montowania"]}
        self.assertEqual((m["/"]["typ"], m["/"]["uzycie_proc"], m["/"]["tylko_odczyt"], m["/"]["wirtualny"]), ("ext4", 42.1, False, False))
        self.assertEqual((m["/boot"]["tylko_odczyt"], m["/sys"]["wirtualny"], m["/sys/fs/cgroup"]["wirtualny"]), (True, True, True))
        self.assertEqual((m["/danaco-nexus"]["uzycie_proc"], m["/danaco-nexus"]["wolne_b"], m["/danaco-nexus"]["uzyte_b"]), (None, None, None))

    def test_blad_findmnt(self) -> None:
        for wynik in ("to nie json", [1], BladPolecenia("Polecenie findmnt nie odpowiedziało w ciągu 15 s.")):
            with self.subTest(wynik=str(wynik)):
                self.findmnt = wynik
                with self.assertRaises(BladAkcji) as kontekst:
                    ds.odczytaj_montowania(self.kontekst_dyskow())
                self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.findmnt = FINDMNT
        self.kod = 1
        with self.assertRaises(BladAkcji):
            ds.odczytaj_montowania(self.kontekst_dyskow())


class TestPomiaru(PodstawaDyskow):
    def start(self, sciezka: Any = "/dane") -> dict[str, Any]:
        return ds.rozpocznij_pomiar(self.kontekst_dyskow(), {"sciezka": sciezka})

    def zapisz_wynik(self, identyfikator: str, tekst: str) -> None:
        (self.korzen / ds.KATALOG_POMIAROW / f"{identyfikator}.txt").write_text(tekst, encoding="utf-8")

    def test_start_uruchamia_jednostke_w_tle_z_limitem_i_niskim_priorytetem(self) -> None:
        wynik = self.start()
        self.assertEqual((wynik["sciezka"], wynik["limit_s"]), ("/dane", 90))
        argv = next(a for a in self.polecenia if a[0] == "systemd-run")
        self.assertIn(f"--unit=danaco-diagnostic-du-{wynik['id']}", argv)
        self.assertIn(f"--property=StandardOutput=file:/run/danaco-diagnostic/du/{wynik['id']}.txt", argv)
        for opcja in ("--property=Nice=19", "--property=IOSchedulingClass=idle", "--property=RuntimeMaxSec=105", "--collect"):
            self.assertIn(opcja, argv)
        sh = argv[argv.index("--") + 1:]
        self.assertEqual((sh[0], sh[1]), ("sh", "-c"))
        self.assertIn("timeout 90 du -x -B1 --max-depth=1", sh[2])
        self.assertEqual(sh[-1], "/dane")
        self.assertTrue((self.korzen / ds.KATALOG_POMIAROW / f"{wynik['id']}.meta").is_file())

    def test_zle_sciezki(self) -> None:
        for sciezka in ("dane", "", None, 5, "/nie/ma/takiego", "/dane/../../etc", "/dane\n", "/" + "x" * 401):
            with self.subTest(sciezka=sciezka), self.assertRaises(BladAkcji) as kontekst:
                self.start(sciezka)
            self.assertIn(kontekst.exception.kod, ("sciezka-niepoprawna", "nie-katalog"))
        self.assertEqual([a for a in self.polecenia if a[0] == "systemd-run"], [])

    def test_ukosnik_na_koncu_i_podwojny_poczatek_sa_normalizowane(self) -> None:
        self.assertEqual(self.start("/dane/")["sciezka"], "/dane")
        for plik in (self.korzen / ds.KATALOG_POMIAROW).iterdir():
            plik.unlink()
        self.assertEqual(self.start("//dane")["sciezka"], "/dane")

    def test_drugi_pomiar_czeka_na_pierwszy(self) -> None:
        pierwszy = self.start()
        with self.assertRaises(BladAkcji) as kontekst:
            self.start("/dane/podkatalog")
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.zapisz_wynik(pierwszy["id"], f"10\t/dane\n{ds.KONIEC}0\n")
        self.assertTrue(self.start("/dane/podkatalog")["id"])

    def test_nieudane_uruchomienie_sprzata_opis(self) -> None:
        self.kod = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.start()
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertEqual(list((self.korzen / ds.KATALOG_POMIAROW).glob("*.meta")), [])

    def test_stare_pliki_pomiarow_sa_usuwane(self) -> None:
        katalog = self.korzen / ds.KATALOG_POMIAROW
        katalog.mkdir(parents=True)
        stary = katalog / ("a" * 12 + ".txt")
        stary.write_text("x", encoding="utf-8")
        os.utime(stary, (time.time() - 7200, time.time() - 7200))
        self.start()
        self.assertFalse(stary.exists())

    def test_katalog_wynikow_jest_dostepny_tylko_dla_wlasciciela(self) -> None:
        katalog = self.korzen / ds.KATALOG_POMIAROW
        katalog.mkdir(parents=True, mode=0o755)
        self.start()
        self.assertEqual(stat.S_IMODE(katalog.stat().st_mode), 0o700)

    def test_jednoczesne_starty_uruchamiaja_tylko_jeden_pomiar(self) -> None:
        wyniki: list[Any] = []

        def start() -> None:
            try:
                wyniki.append(self.start())
            except BladAkcji as blad:
                wyniki.append(blad)

        watki = [threading.Thread(target=start) for _ in range(8)]
        for watek in watki:
            watek.start()
        for watek in watki:
            watek.join()
        self.assertEqual(len([w for w in wyniki if isinstance(w, dict)]), 1)
        self.assertEqual(len([a for a in self.polecenia if a[0] == "systemd-run"]), 1)
        self.assertEqual(len(list((self.korzen / ds.KATALOG_POMIAROW).glob("*.meta"))), 1)

    def test_sprzatanie_okresowe_usuwa_stare_wyniki_przy_pierwszej_probce_i_potem_rzadko(self) -> None:
        katalog = self.korzen / ds.KATALOG_POMIAROW
        katalog.mkdir(parents=True)
        k = self.kontekst_dyskow()
        for nazwa in ("a" * 12, "b" * 12):
            stary = katalog / f"{nazwa}.txt"
            stary.write_text("x", encoding="utf-8")
            os.utime(stary, (time.time() - 7200, time.time() - 7200))
            if nazwa[0] == "a":
                ds.sprzatnij_okresowo(k)
                self.assertFalse(stary.exists())
        ds.sprzatnij_okresowo(k)
        self.assertTrue((katalog / ("b" * 12 + ".txt")).exists())
        k.poprzednia["pomiary_sprzatnieto"] -= ds.INTERWAL_SPRZATANIA_S + 1
        ds.sprzatnij_okresowo(k)
        self.assertFalse((katalog / ("b" * 12 + ".txt")).exists())

    def test_jednostka_ma_staly_opis_bez_sciezki(self) -> None:
        self.start("/dane/podkatalog")
        argv = next(a for a in self.polecenia if a[0] == "systemd-run")
        opis = next(a for a in argv if a.startswith("--description="))
        self.assertNotIn("podkatalog", opis)

    def test_wynik_gotowy_z_udzialami(self) -> None:
        identyfikator = self.start()["id"]
        self.zapisz_wynik(identyfikator, f"300\t/dane/maly\n5000\t/dane/duzy\n6000\t/dane\n{ds.KONIEC}0\n")
        wynik = ds.odczytaj_wynik_pomiaru(self.kontekst_dyskow(), {"id": identyfikator})
        self.assertEqual((wynik["trwa"], wynik["przerwany"], wynik["razem_b"], wynik["bezposrednio_b"]), (False, False, 6000, 700))
        self.assertEqual([w["sciezka"] for w in wynik["wpisy"]], ["/dane/duzy", "/dane/maly"])

    def test_pomiar_w_toku_i_przerwany(self) -> None:
        identyfikator = self.start()["id"]
        self.zapisz_wynik(identyfikator, "300\t/dane/maly\n")
        w = ds.odczytaj_wynik_pomiaru(self.kontekst_dyskow(), {"id": identyfikator})
        self.assertEqual((w["trwa"], w["przerwany"], w["razem_b"]), (True, False, None))
        self.zapisz_wynik(identyfikator, f"300\t/dane/maly\n{ds.KONIEC}124\n")
        w = ds.odczytaj_wynik_pomiaru(self.kontekst_dyskow(), {"id": identyfikator})
        self.assertEqual((w["trwa"], w["przerwany"]), (False, True))
        stary = self.kontekst(wykonawca=self.wykonawca, korzen=self.korzen)
        stary.teraz = stary.teraz.replace(year=stary.teraz.year + 1)
        self.zapisz_wynik(identyfikator, "300\t/dane/maly\n")
        w = ds.odczytaj_wynik_pomiaru(stary, {"id": identyfikator})
        self.assertEqual((w["trwa"], w["przerwany"]), (False, True))

    def test_wynik_przed_pojawieniem_sie_pliku_to_pomiar_w_toku(self) -> None:
        identyfikator = self.start()["id"]
        w = ds.odczytaj_wynik_pomiaru(self.kontekst_dyskow(), {"id": identyfikator})
        self.assertEqual((w["trwa"], w["wpisy"]), (True, []))

    def test_najwyzej_czterdziesci_wpisow(self) -> None:
        identyfikator = self.start()["id"]
        self.zapisz_wynik(identyfikator, "".join(f"{i}\t/dane/k{i}\n" for i in range(1, 80)) + f"9999\t/dane\n{ds.KONIEC}0\n")
        self.assertEqual(len(ds.odczytaj_wynik_pomiaru(self.kontekst_dyskow(), {"id": identyfikator})["wpisy"]), ds.MAKS_WPISOW_WYNIKU)

    def test_zle_identyfikatory(self) -> None:
        for identyfikator, kod in (("../../etc/passwd", "zle-zadanie"), ("ABC", "zle-zadanie"), (None, "zle-zadanie"), ("0" * 12, "nie-ma")):
            with self.subTest(identyfikator=identyfikator), self.assertRaises(BladAkcji) as kontekst:
                ds.odczytaj_wynik_pomiaru(self.kontekst_dyskow(), {"id": identyfikator})
            self.assertEqual(kontekst.exception.kod, kod)


if __name__ == "__main__":
    unittest.main()
