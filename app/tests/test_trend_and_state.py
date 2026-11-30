# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import unittest
from unittest import mock

from danaco_diagnostic import state as modul_stanu
from danaco_diagnostic.context import iso
from danaco_diagnostic.neighbors import StanSasiada
from danaco_diagnostic.trend import KROK_S, LICZBA_PUNKTOW, Trend

from .base import FalszywyZegar, PrzypadekZKatalogiem, ustawienia_probne

STAN = {
    "procesor": {"uzycie_proc": 12.5, "obciazenie": [1.5, 1.0, 0.5], "psi": {"cpu_some10": 3.0, "pamiec_full10": 0.5, "io_full10": 2.0}},
    "pamiec": {"razem_b": 1000, "uzyte_b": 250, "swap_uzyte_b": 77},
}


class TestTrendu(PrzypadekZKatalogiem):
    def test_punkt_co_minute_i_limit(self) -> None:
        zegar = FalszywyZegar(100.0)
        with mock.patch("danaco_diagnostic.trend.time.monotonic", zegar):
            trend = Trend()
            self.assertTrue(trend.dodaj_jesli_czas(STAN))
            self.assertFalse(trend.dodaj_jesli_czas(STAN))
            for _ in range(LICZBA_PUNKTOW + 5):
                zegar.przesun(KROK_S)
                self.assertTrue(trend.dodaj_jesli_czas(STAN))
        wynik = trend.do_slownika()
        self.assertEqual(wynik["krok_s"], 60)
        self.assertEqual(len(wynik["punkty"]), LICZBA_PUNKTOW)
        punkt = wynik["punkty"][-1]
        self.assertEqual((punkt["cpu_proc"], punkt["pamiec_uzyta_proc"], punkt["swap_uzyte_b"], punkt["obciazenie"]), (12.5, 25.0, 77, 1.5))
        self.assertEqual((punkt["psi_cpu"], punkt["psi_pamiec"], punkt["psi_io"]), (3.0, 0.5, 2.0))

    def test_pomija_niepelny_stan(self) -> None:
        trend = Trend()
        self.assertFalse(trend.dodaj_jesli_czas({"procesor": {"dostepne": False}, "pamiec": STAN["pamiec"]}))
        self.assertEqual(trend.do_slownika()["punkty"], [])

    def test_zapis_i_odczyt_po_restarcie(self) -> None:
        trend = Trend(self.katalog)
        trend.dodaj_jesli_czas(STAN)
        self.assertEqual(json.loads((self.katalog / "trend.json").read_text(encoding="utf-8"))["krok_s"], 60)
        odtworzony = Trend(self.katalog)
        self.assertEqual(len(odtworzony.do_slownika()["punkty"]), 1)

    def test_stare_punkty_nie_wracaja(self) -> None:
        (self.katalog / "trend.json").write_text(json.dumps({"krok_s": 60, "punkty": [{"t": "2020-01-01T00:00:00Z"}, {"t": iso(__import__("time").time() - 30)}]}), encoding="utf-8")
        self.assertEqual(len(Trend(self.katalog).do_slownika()["punkty"]), 1)

    def test_uszkodzony_plik_jest_ignorowany(self) -> None:
        (self.katalog / "trend.json").write_text("{", encoding="utf-8")
        self.assertEqual(Trend(self.katalog).do_slownika()["punkty"], [])


class TestStanuZbiorczego(PrzypadekZKatalogiem):
    def ustawienia(self):
        return ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}])

    def test_swiezy_sasiad_trafia_do_stanu(self) -> None:
        u = self.ustawienia()
        sasiad = StanSasiada("danaco-server", {"serwer": "danaco-server", "osiagalny": True}, 1000.0, "wireguard", True)
        wynik = modul_stanu.zbiorczy(u, {"serwer": "danaco-nexus"}, {"danaco-server": sasiad}, 1100.0, True, None)
        self.assertEqual(wynik["kolejnosc"], ["danaco-nexus", "danaco-server"])
        self.assertEqual(wynik["serwery"]["danaco-server"], {"serwer": "danaco-server", "osiagalny": True})
        self.assertEqual((wynik["wersja_kontraktu"], wynik["zrodlo"], wynik["serwer_akcji"], wynik["akcje_mozliwe"]), (1, "danaco-nexus", "danaco-nexus", True))
        self.assertEqual(wynik["progi"]["dysk_proc"], [85, 95])
        self.assertEqual(wynik["adresy_strony"], ["http://127.0.0.1:18999"])

    def test_nieaktualny_sasiad_ma_ostatni_stan_i_powod(self) -> None:
        u = self.ustawienia()
        sasiad = StanSasiada("danaco-server", {"serwer": "danaco-server", "osiagalny": True}, 1000.0, "brak", False)
        wynik = modul_stanu.zbiorczy(u, {"serwer": "danaco-nexus"}, {"danaco-server": sasiad}, 1000.0 + 301, False, "Hasło nieustawione.")
        wpis = wynik["serwery"]["danaco-server"]
        self.assertIs(wpis["osiagalny"], False)
        self.assertRegex(wpis["powod"], r"^Brak połączenia z serwerem danaco-server od \d\d:\d\d — nie odpowiada ani przez sieć prywatną, ani przez SSH\.$")
        self.assertEqual(wpis["ostatni_stan"], {"serwer": "danaco-server", "osiagalny": True})
        self.assertEqual((wynik["akcje_mozliwe"], wynik["akcje_powod"]), (False, "Hasło nieustawione."))

    def test_sasiad_ktorego_jeszcze_nie_udalo_sie_odpytac(self) -> None:
        wynik = modul_stanu.zbiorczy(self.ustawienia(), {"serwer": "danaco-nexus"}, {"danaco-server": StanSasiada("danaco-server")}, 5.0, True, None)
        wpis = wynik["serwery"]["danaco-server"]
        self.assertIsNone(wpis["ostatni_stan"])
        self.assertIn("Nie udało się jeszcze połączyć", wpis["powod"])

    def test_kolejnosc_stawia_serwer_naprawczy_pierwszy(self) -> None:
        u = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus",
                              sasiedzi=[{"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:8960"]}])
        sasiad = StanSasiada("danaco-nexus", {"serwer": "danaco-nexus"}, 10.0, "wireguard", True)
        wynik = modul_stanu.zbiorczy(u, {"serwer": "danaco-server"}, {"danaco-nexus": sasiad}, 11.0, False, "Naprawy wymagają połączenia z serwerem danaco-nexus.")
        self.assertEqual(wynik["kolejnosc"], ["danaco-nexus", "danaco-server"])


if __name__ == "__main__":
    unittest.main()
