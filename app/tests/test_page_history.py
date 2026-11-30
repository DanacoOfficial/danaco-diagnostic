# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json

from danaco_diagnostic.page_history import DLUGOSC_SZEREGU, GODZINA_S, INTERWAL_ZAPISU_S, Historia

from .base import FalszywyZegar, PrzypadekZKatalogiem

DOBA = 24 * GODZINA_S


class TestHistorii(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.zegar = FalszywyZegar(100 * DOBA)
        self.historia = Historia(self.katalog / "dane" / "historia.json", self.zegar)

    def test_dostepnosc_z_doby_tygodnia_i_miesiaca(self) -> None:
        for dzien in range(30, 0, -1):
            self.zegar.teraz = 100 * DOBA - dzien * DOBA + 600
            for i in range(10):
                self.historia.dodaj_probe("zewnatrz|a", udana=not (dzien == 3 and i < 5), czas_ms=100)
        self.zegar.teraz = 100 * DOBA
        dostepnosc = self.historia.dostepnosc("zewnatrz|a")
        self.assertEqual(dostepnosc["h24"], 100.0)
        self.assertEqual(dostepnosc["d7"], round(100 * 65 / 70, 2))
        self.assertEqual(dostepnosc["d30"], round(100 * 295 / 300, 2))

    def test_brak_prob_w_oknie_to_brak_wartosci(self) -> None:
        self.assertEqual(self.historia.dostepnosc("nieznany"), {"h24": None, "d7": None, "d30": None})

    def test_stare_godziny_sa_usuwane_po_30_dniach(self) -> None:
        self.historia.dodaj_probe("a", True, 10)
        self.zegar.teraz += 31 * DOBA
        self.historia.dodaj_probe("a", True, 10)
        self.assertEqual(len(self.historia.wpis("a")["godziny"]), 1)

    def test_przerwa_trwa_do_powrotu_i_zachowuje_czas_trwania(self) -> None:
        self.historia.otworz_przerwe("a", 5000.0, "Serwer nie odpowiada.")
        self.historia.otworz_przerwe("a", 5100.0, "Inny powód.")
        self.assertEqual(self.historia.przerwy("a", 5), [{"od": 5000.0, "do": None, "powod": "Inny powód."}])
        self.zegar.teraz = 5000.0 + 300
        self.historia.zamknij_przerwe("a", 5300.0)
        self.assertEqual(self.historia.przerwy("a", 5), [{"od": 5000.0, "do": 5300.0, "powod": "Inny powód."}])
        self.zegar.teraz = 100 * DOBA
        self.assertEqual(self.historia.przerwy("a", 5), [])

    def test_przerwy_sa_zwracane_od_najnowszej_z_limitem(self) -> None:
        for i in range(8):
            self.historia.otworz_przerwe("a", 100 * DOBA - 1000 * (10 - i), f"p{i}")
            self.historia.zamknij_przerwe("a", 100 * DOBA - 1000 * (10 - i) + 60)
        self.assertEqual([p["powod"] for p in self.historia.przerwy("a", 3)], ["p7", "p6", "p5"])

    def test_szereg_czasow_odpowiedzi_ma_stala_dlugosc_a_awaria_to_none(self) -> None:
        for i in range(DLUGOSC_SZEREGU + 10):
            self.historia.dodaj_probe("a", udana=i != DLUGOSC_SZEREGU + 9, czas_ms=i)
        szereg = self.historia.szereg("a")
        self.assertEqual(len(szereg), DLUGOSC_SZEREGU)
        self.assertEqual(szereg[-2:], [DLUGOSC_SZEREGU + 8, None])

    def test_zapis_przetrwa_ponowne_wczytanie_a_bez_zmian_nie_dotyka_dysku(self) -> None:
        self.historia.dodaj_probe("a", True, 120)
        self.historia.otworz_przerwe("a", 5.0, "x")
        self.historia.zapamietaj_stan("a", {"bledy": 2})
        self.historia.zapisz(wymus=True)
        plik = self.katalog / "dane" / "historia.json"
        self.assertEqual(json.loads(plik.read_text())["wersja"], 1)
        ponownie = Historia(plik, self.zegar)
        ponownie.wczytaj()
        self.assertEqual(ponownie.wpis("a")["stan"], {"bledy": 2})
        self.assertEqual(ponownie.dostepnosc("a")["h24"], 100.0)
        plik.unlink()
        self.historia.zapisz()
        self.assertFalse(plik.exists())

    def test_zapis_czeka_na_interwal_a_zmiana_stanu_i_wymuszenie_zapisuja_od_razu(self) -> None:
        plik = self.katalog / "dane" / "historia.json"
        self.historia.zapamietaj_stan("a", {"stan": "ok"})
        self.historia.zapisz()
        self.assertTrue(plik.exists())
        plik.unlink()
        self.historia.dodaj_probe("a", True, 100)
        self.historia.zapisz()
        self.assertFalse(plik.exists())
        self.historia.zapamietaj_stan("a", {"stan": "ok", "bledy": 1})
        self.historia.zapisz()
        self.assertFalse(plik.exists())
        self.historia.zapamietaj_stan("a", {"stan": "blad"})
        self.historia.zapisz()
        self.assertTrue(plik.exists())
        plik.unlink()
        self.historia.dodaj_probe("a", True, 100)
        self.zegar.przesun(INTERWAL_ZAPISU_S)
        self.historia.zapisz()
        self.assertTrue(plik.exists())
        plik.unlink()
        self.historia.dodaj_probe("a", True, 100)
        self.historia.zapisz(wymus=True)
        self.assertTrue(plik.exists())

    def test_uszkodzony_plik_i_inna_wersja_sa_pomijane(self) -> None:
        plik = self.katalog / "dane" / "historia.json"
        plik.parent.mkdir()
        plik.write_text("{ nie json", encoding="utf-8")
        historia = Historia(plik, self.zegar)
        historia.wczytaj()
        self.assertEqual(historia.dostepnosc("a")["d30"], None)
        plik.write_text(json.dumps({"wersja": 99, "cele": {"a": {"godziny": [[1, 1, 1, 0, 0]]}}}), encoding="utf-8")
        historia.wczytaj()
        self.assertEqual(historia.dostepnosc("a")["d30"], None)

    def test_cele_ktore_zniknely_z_konfiguracji_zostaja_dopoki_maja_historie_z_30_dni(self) -> None:
        self.historia.dodaj_probe("a", True, 1)
        self.historia.dodaj_probe("b", True, 1)
        self.historia.usun_nieznane({"b"})
        self.assertIn("a", self.historia._cele)
        self.zegar.teraz += 31 * DOBA
        self.historia.usun_nieznane({"b"})
        self.assertNotIn("a", self.historia._cele)
        self.assertIn("b", self.historia._cele)
