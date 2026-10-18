"""Dziennik: tłumienie powtórzonych błędów źródła (10 min), dziennik akcji w plikach miesięcznych (prawa 0640, odczyt od końca blokami),
usuwanie starych plików akcji."""

import json
import os
import stat
import time
import unittest
from unittest import mock

from danaco_diagnostic.rdzen import dziennik as modul
from danaco_diagnostic.rdzen.dziennik import Dziennik

from ...podstawa import PrzypadekZKatalogiem


class TestDziennikaSystemowego(unittest.TestCase):
    def dziennik(self) -> tuple[Dziennik, list[tuple[int, str]]]:
        wpisy: list[tuple[int, str]] = []
        return Dziennik(wyslij=lambda poziom, tekst: wpisy.append((poziom, tekst))), wpisy

    def test_poziomy_trafiaja_do_odbiorcy(self) -> None:
        d, wpisy = self.dziennik()
        d.info("a")
        d.ostrzezenie("b")
        d.blad("c")
        d.zapisz("uwaga", "d")
        self.assertEqual(wpisy, [(modul.syslog.LOG_INFO, "a"), (modul.syslog.LOG_WARNING, "b"), (modul.syslog.LOG_ERR, "c"), (modul.syslog.LOG_NOTICE, "d")])

    def test_bez_odbiorcy_otwiera_dziennik_systemowy_z_identyfikatorem_uslugi(self) -> None:
        d = Dziennik()
        with mock.patch.object(modul.syslog, "openlog") as otworz, mock.patch.object(modul.syslog, "syslog") as wyslij:
            d.info("x")
            d.ustaw_odbiorce(None)
            d.info("y")
        otworz.assert_called_with("danaco-diagnostic", modul.syslog.LOG_PID, modul.syslog.LOG_DAEMON)
        self.assertEqual(wyslij.call_args_list, [mock.call(modul.syslog.LOG_INFO, "x"), mock.call(modul.syslog.LOG_INFO, "y")])

    def test_ten_sam_typ_bledu_z_jednego_zrodla_najwyzej_raz_na_10_minut(self) -> None:
        d, wpisy = self.dziennik()
        zegar = [1000.0]
        with mock.patch.object(modul.time, "monotonic", side_effect=lambda: zegar[0]):
            d.blad_zrodla("dyski", OSError("pierwszy"))
            d.blad_zrodla("dyski", OSError("inny komunikat, ten sam typ"))
            d.blad_zrodla("dyski", ValueError("inny typ"))
            d.blad_zrodla("procesy", OSError("inne źródło"))
            zegar[0] += modul.PRZERWA_POWTORZONEGO_BLEDU_S - 1
            d.blad_zrodla("dyski", OSError("jeszcze w oknie"))
            zegar[0] += 1
            d.blad_zrodla("dyski", OSError("po oknie"))
        teksty = [tekst for _, tekst in wpisy]
        self.assertEqual(len(teksty), 4)
        self.assertEqual(teksty[0], "zrodlo=dyski blad=OSError opis=pierwszy")
        self.assertIn("blad=ValueError", teksty[1])
        self.assertIn("zrodlo=procesy", teksty[2])
        self.assertIn('opis="po oknie"', teksty[3])

    def test_wartosci_wpisu_z_odstepami_i_struktury_sa_zapisane_jako_json(self) -> None:
        d, wpisy = self.dziennik()
        d.akcja("info", akcja="restart", cel={"usluga": "ssh"}, opis="ma odstępy", puste=None, lista=[1, "a"])
        self.assertEqual(wpisy[0][1], 'akcja=restart cel={"usluga":"ssh"} opis="ma odstępy" lista=[1,"a"]')


class TestDziennikaAkcji(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.d = Dziennik(wyslij=lambda poziom, tekst: None)
        self.d.ustaw_katalog_akcji(self.katalog / "logi")
        self.stara_maska = os.umask(0o022)
        self.addCleanup(os.umask, self.stara_maska)

    def plik(self, nazwa: str = "akcje-2026-10.jsonl"):
        return self.katalog / "logi" / nazwa

    def test_wpis_akcji_trafia_do_pliku_miesiecznego_z_czasem_i_prawami_0640(self) -> None:
        with mock.patch.object(modul, "datetime", wraps=modul.datetime) as dt:
            dt.now.return_value = modul.datetime(2026, 10, 18, 12, 30, tzinfo=modul.timezone.utc)
            self.d.akcja("info", akcja="restart", serwer="danaco-nexus", sekret=None)
        plik = self.plik()
        self.assertEqual(stat.S_IMODE(plik.stat().st_mode), modul.PRAWA_PLIKU_AKCJI)
        self.assertEqual(json.loads(plik.read_text(encoding="utf-8")), {"czas": "2026-10-18T12:30:00Z", "akcja": "restart", "serwer": "danaco-nexus", "sekret": None})

    def test_bez_katalogu_akcji_nic_nie_jest_zapisywane(self) -> None:
        d = Dziennik(wyslij=lambda poziom, tekst: None)
        d.akcja("info", akcja="x")
        self.assertEqual(d.ostatnie_akcje(), [])
        self.assertEqual(list(self.katalog.iterdir()), [])

    def test_ostatnie_akcje_od_najnowszej_przez_pliki_miesieczne_z_pominieciem_uszkodzonych_wierszy(self) -> None:
        (self.katalog / "logi").mkdir()
        self.plik("akcje-2026-09.jsonl").write_text('{"n": 1}\n{"n": 2}\nnie json\n{"n": 3}\n', encoding="utf-8")
        self.plik("akcje-2026-10.jsonl").write_text('{"n": 4}\n[1, 2]\n\n{"n": 5}\n', encoding="utf-8")
        self.assertEqual([w["n"] for w in self.d.ostatnie_akcje()], [5, 4, 3, 2, 1])
        self.assertEqual([w["n"] for w in self.d.ostatnie_akcje(2)], [5, 4])
        self.assertEqual([w["n"] for w in self.d.ostatnie_akcje(3)], [5, 4, 3])

    def test_odczyt_kilkudziesieciu_wpisow_nie_czyta_calego_pliku(self) -> None:
        (self.katalog / "logi").mkdir()
        with self.plik().open("w", encoding="utf-8") as plik:
            for numer in range(100_000):
                plik.write(json.dumps({"n": numer, "opis": "wpis dziennika akcji o zwykłej długości"}) + "\n")
        rozmiar = self.plik().stat().st_size
        odczytane: list[int] = []
        prawdziwy_pread = os.pread
        with mock.patch.object(modul.os, "pread", side_effect=lambda fd, n, pozycja: odczytane.append(n) or prawdziwy_pread(fd, n, pozycja)):
            wpisy = self.d.ostatnie_akcje(50)
        self.assertEqual([w["n"] for w in wpisy], list(range(99_999, 99_949, -1)))
        self.assertLess(sum(odczytane), rozmiar / 10)

    def test_wiersze_na_granicy_blokow_sa_skladane_w_calosc(self) -> None:
        (self.katalog / "logi").mkdir()
        wpisy = [{"n": numer, "x": "y" * (numer % 7)} for numer in range(40)]
        self.plik().write_text("".join(json.dumps(w) + "\n" for w in wpisy), encoding="utf-8")
        for blok in (1, 3, 7, 16):
            with self.subTest(blok=blok), mock.patch.object(modul, "ROZMIAR_BLOKU_ODCZYTU_B", blok):
                self.assertEqual(self.d.ostatnie_akcje(100), list(reversed(wpisy)))

    def test_plik_bez_konca_wiersza_i_z_bajtami_spoza_utf8(self) -> None:
        (self.katalog / "logi").mkdir()
        self.plik().write_bytes(b'{"n": 1}\n\xff\xfe\n{"n": 2}')
        self.assertEqual(self.d.ostatnie_akcje(), [{"n": 2}, {"n": 1}])

    def test_usuwanie_plikow_akcji_starszych_niz_400_dni(self) -> None:
        (self.katalog / "logi").mkdir()
        stary, nowy, obcy = self.plik("akcje-2025-01.jsonl"), self.plik("akcje-2026-10.jsonl"), self.plik("inny.jsonl")
        for plik in (stary, nowy, obcy):
            plik.write_text("{}\n", encoding="utf-8")
        dawno = time.time() - (modul.MAKS_WIEK_PLIKU_AKCJI_DNI + 1) * 86400
        os.utime(stary, (dawno, dawno))
        os.utime(obcy, (dawno, dawno))
        self.d.usun_stare_pliki_akcji()
        self.assertEqual(sorted(p.name for p in (self.katalog / "logi").iterdir()), ["akcje-2026-10.jsonl", "inny.jsonl"])

    def test_sprzatanie_bez_katalogu_nic_nie_robi(self) -> None:
        self.d.usun_stare_pliki_akcji()
        self.assertFalse((self.katalog / "logi").exists())


if __name__ == "__main__":
    unittest.main()
