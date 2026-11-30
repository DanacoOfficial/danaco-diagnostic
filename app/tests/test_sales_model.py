# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import unittest
from datetime import date
from typing import Any

from danaco_diagnostic import sales_model as model
from danaco_diagnostic.sales_nbp import KursyNBP
from danaco_diagnostic.sales_stripe import OdczytStripe

from .sales_helpers import PRODUKTY, TERAZ, oplaty_probne, subskrypcje_probne, transport_nbp, zwroty_probne

PLATFORMY = model.PLATFORMY_DOMYSLNE
NAZWY = {p.id: p.nazwa for p in PLATFORMY} | {"inne": "Inne"}


def zbior_probny(oplaty: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    odczyt = OdczytStripe(oplaty if oplaty is not None else oplaty_probne(), zwroty_probne(), subskrypcje_probne(), {p["id"]: p["name"] for p in PRODUKTY}, {}, [])
    return model.normalizuj_odczyt(odczyt, PLATFORMY)


def przeliczony(zbior: dict[str, Any] | None = None) -> dict[str, Any]:
    zbior = zbior or zbior_probny()
    kursy = KursyNBP(transport_nbp())
    kursy.przygotuj({o["waluta"] for o in zbior["oplaty"]}, date(2026, 8, 1), date(2026, 10, 21))
    return model.przelicz(zbior, kursy, TERAZ)


class TestRozpoznanie(unittest.TestCase):
    def test_platforma_z_metadanych_klienta_zamowienia_i_nazwy_produktu(self) -> None:
        wiersze = {o["id"]: o for o in zbior_probny()["oplaty"]}
        self.assertEqual(wiersze["ch_dzis_nexus"]["platforma"], "nexus")
        self.assertEqual(wiersze["ch_dzis_ek"]["platforma"], "e-kancelaria")
        self.assertEqual(wiersze["ch_nieudana"]["platforma"], "e-kancelaria")
        self.assertEqual(wiersze["ch_wczoraj_lex"]["platforma"], "lex")
        self.assertEqual(wiersze["ch_obca"]["platforma"], "inne")

    def test_jawny_znacznik_platformy_ma_pierwszenstwo(self) -> None:
        self.assertEqual(model.rozpoznaj_platforme({"serwis": "e-kancelaria", "nexus": "1"}, "Nexus Pro", PLATFORMY), "e-kancelaria")
        self.assertEqual(model.rozpoznaj_platforme({"platforma": "danaco-lex.pl"}, "", PLATFORMY), "lex")
        self.assertEqual(model.rozpoznaj_platforme({}, "Lex Pro roczny", PLATFORMY), "lex")
        self.assertEqual(model.rozpoznaj_platforme({"cos": "x"}, "Zakup", PLATFORMY), "inne")

    def test_nazwy_produktow(self) -> None:
        wiersze = {o["id"]: o for o in zbior_probny()["oplaty"]}
        self.assertEqual(wiersze["ch_dzis_nexus"]["produkt"], "Nexus Pro")
        self.assertEqual(wiersze["ch_dzis_ek"]["produkt"], "Pakiet-rodzinny".replace("-", " "))
        self.assertEqual(wiersze["ch_obca"]["produkt"], "Dowolna płatność")
        self.assertEqual(model.czysta_nazwa("2 × Nexus Pro (at 49,00 zł / month)"), "Nexus Pro")

    def test_rodzaj_i_powod_platnosci(self) -> None:
        wiersze = {o["id"]: o for o in zbior_probny()["oplaty"]}
        self.assertEqual((wiersze["ch_dzis_nexus"]["rodzaj"], wiersze["ch_dzis_nexus"]["powod"]), ("subskrypcja", "subscription_cycle"))
        self.assertEqual(wiersze["ch_dzis_ek"]["rodzaj"], "jednorazowa")

    def test_statusy(self) -> None:
        wiersze = {o["id"]: o["status"] for o in zbior_probny()["oplaty"]}
        self.assertEqual(wiersze["ch_nieudana"], "nieudana")
        self.assertEqual(wiersze["ch_zwrocona"], "zwrocona")
        self.assertEqual(wiersze["ch_czesciowy"], "zwrot_czesciowy")
        self.assertEqual(wiersze["ch_spor"], "spor")
        self.assertEqual(wiersze["ch_dzis_nexus"], "udana")
        oczekujaca = [o for o in oplaty_probne() if o["id"] == "ch_dzis_ek"][0] | {"status": "pending"}
        self.assertEqual(model.status_oplaty(oczekujaca), "oczekuje")

    def test_blad_nieudanej_platnosci_ma_polski_opis(self) -> None:
        wiersz = next(o for o in zbior_probny()["oplaty"] if o["id"] == "ch_nieudana")
        self.assertEqual(wiersz["blad"], "Karta odrzucona")


class TestMaskowanie(unittest.TestCase):
    def test_maski(self) -> None:
        self.assertEqual(model.maskuj_klienta("jan.kowalski@example.com"), "ja***@e***.com")
        self.assertEqual(model.maskuj_klienta("a@b.pl"), "a***@b***.pl")
        self.assertEqual(model.maskuj_klienta(None, "cus_ABCD1234"), "klient …1234")
        self.assertEqual(model.maskuj_klienta(None, None), "gość")
        self.assertEqual(model.maskuj_klienta("nie-adres"), "gość")

    def test_w_wyniku_nie_ma_danych_osobowych(self) -> None:
        zbior = przeliczony()
        wszystko = json.dumps([model.transakcje(zbior, TERAZ, {"okres": "wszystko", "na_stronie": 500}, NAZWY),
                               model.zdarzenia_subskrypcji(zbior, TERAZ, "30", NAZWY), model.przeglad(zbior, TERAZ, "30", NAZWY), zbior_probny()], ensure_ascii=False)
        for zakazane in ("kowalski", "jan.kowalski", "example.com", "Jan Kowalski", "anna.nowak", "firma.example.pl", "poczta.example.org", "ktos@"):
            self.assertNotIn(zakazane, wszystko, zakazane)


class TestOkresy(unittest.TestCase):
    def setUp(self) -> None:
        self.zbior = przeliczony()
        self.przeglad = model.przeglad(self.zbior, TERAZ, "30", NAZWY)

    def test_dzis(self) -> None:
        okres = self.przeglad["okresy"]["dzis"]
        self.assertEqual(okres["biezace"]["przychod"], 19800)
        self.assertEqual(okres["biezace"]["transakcje"], 2)
        self.assertEqual(okres["biezace"]["odnowione"], 1)
        self.assertEqual(okres["biezace"]["anulowane"], 1)
        # Porównanie „dziś do 12:00” z wczoraj do 12:00: wczorajsza płatność Lex była o 11:00.
        self.assertEqual(okres["poprzednie"]["przychod"], 19900)
        self.assertEqual(okres["zmiany"]["przychod"], -1)
        self.assertTrue(okres["od"].startswith("2026-10-21T00:00:00"))

    def test_siedem_dni_z_zwrotami_i_kursem_nbp(self) -> None:
        okres = self.przeglad["okresy"]["7"]["biezace"]
        # 14900 + 4900 + 19900 + 9900 + 2000 USD po 3,91 (ostatnie notowanie przed niedzielą 18.10 to piątek 16.10) = 7820
        self.assertEqual(okres["przychod_brutto"], 14900 + 4900 + 19900 + 9900 + 7820)
        self.assertEqual(okres["zwroty"], 9900)
        self.assertEqual(okres["przychod"], 14900 + 4900 + 19900 + 7820)
        self.assertEqual((okres["transakcje"], okres["nieudane"], okres["nowe"], okres["odnowione"], okres["anulowane"]), (5, 1, 2, 1, 1))
        self.assertEqual(okres["bez_kursu"], 0)

    def test_trzydziesci_dni_porownanie_z_poprzednim_okresem(self) -> None:
        okres = self.przeglad["okresy"]["30"]
        self.assertEqual(okres["biezace"]["przychod_brutto"], 14900 + 4900 + 19900 + 7820 + 9900 + 4900 + 2900)
        self.assertEqual(okres["biezace"]["zwroty"], 9900 + 1000)
        self.assertEqual(okres["biezace"]["transakcje"], 7)
        self.assertEqual(okres["biezace"]["spory"], 1)
        self.assertEqual(okres["poprzednie"]["przychod"], 14900 + 1500)
        self.assertEqual(okres["poprzednie"]["transakcje"], 2)
        self.assertEqual(okres["zmiany"]["przychod"], round(100 * (okres["biezace"]["przychod"] - 16400) / 16400))
        self.assertEqual(okres["zmiany"]["transakcje"], round(100 * (7 - 2) / 2))

    def test_miesiac_porownuje_do_tego_samego_dnia_poprzedniego_miesiaca(self) -> None:
        okres = self.przeglad["okresy"]["miesiac"]
        self.assertTrue(okres["od"].startswith("2026-10-01T00:00:00"))
        self.assertTrue(okres["poprzedni_od"].startswith("2026-09-01T00:00:00"))
        self.assertTrue(okres["poprzedni_do"].startswith("2026-09-21T12:00:00"))
        self.assertEqual(okres["poprzednie"]["przychod"], 16400)

    def test_okno_miesiaca_nie_wychodzi_poza_poprzedni_miesiac(self) -> None:
        # 31 marca: poprzedni miesiąc ma 28 dni, więc koniec okna porównania to koniec lutego.
        marzec = model.okna(1774953600 + 3600 * 12)  # 31.03.2026 12:00 UTC
        self.assertLess(marzec["miesiac"]["pdo"], marzec["miesiac"]["od"])

    def test_mrr_z_aktywnych_subskrypcji(self) -> None:
        mrr = self.przeglad["mrr"]
        self.assertEqual(mrr["razem"], 14900 + 19900)
        self.assertEqual((mrr["subskrypcje_aktywne"], mrr["probne"], mrr["zalegle"], mrr["pominiete"]), (2, 1, 0, 0))
        self.assertEqual({w["id"]: w["mrr"] for w in mrr["wg_platform"]}, {"nexus": 14900, "lex": 19900})

    def test_mrr_pomija_ceny_stopniowane(self) -> None:
        subskrypcja = subskrypcje_probne()[0]
        subskrypcja["items"]["data"][0]["price"]["billing_scheme"] = "tiered"
        self.assertIsNone(model.mrr_subskrypcji(subskrypcja))

    def test_mrr_roczny_tygodniowy_i_rabat(self) -> None:
        roczna = subskrypcje_probne()[1]
        self.assertEqual(model.mrr_subskrypcji(roczna), 19900)
        tygodniowa = subskrypcje_probne()[0]
        tygodniowa["items"]["data"][0]["price"]["recurring"] = {"interval": "week", "interval_count": 1}
        self.assertEqual(model.mrr_subskrypcji(tygodniowa), round(14900 * 52 / 12))
        rabat = subskrypcje_probne()[0] | {"discount": {"coupon": {"percent_off": 50, "duration": "forever"}}}
        self.assertEqual(model.mrr_subskrypcji(rabat), 7450)

    def test_rozbicie_na_platformy_i_produkty(self) -> None:
        wg = {w["id"]: w for w in self.przeglad["wg_platform"]}
        self.assertEqual(wg["nexus"]["przychod"], 14900 + 7820)
        self.assertEqual(wg["lex"]["przychod"], 19900 + 2900)
        self.assertEqual(wg["e-kancelaria"]["transakcje"], 3)
        self.assertEqual(wg["e-kancelaria"]["nieudane"], 1)
        self.assertEqual(wg["e-kancelaria"]["przychod"], 4900 + 9900 + 4900 - 9900 - 1000)
        self.assertEqual(sum(w["udzial"] for w in self.przeglad["wg_platform"]) in range(98, 103), True)
        produkty = {w["id"] for w in self.przeglad["wg_produktu"]}
        self.assertIn("Nexus Pro", produkty)
        self.assertIn("Lex Pro", produkty)

    def test_wykres_ma_punkt_na_kazdy_dzien_i_poprzedni_okres(self) -> None:
        szereg = self.przeglad["szereg"]
        self.assertEqual(szereg["krok"], "dzien")
        self.assertEqual(len(szereg["punkty"]), 30)
        self.assertEqual(szereg["punkty"][-1]["t"], "2026-10-21")
        self.assertEqual(szereg["punkty"][-1]["przychod"], 19800)
        self.assertEqual(sum(p["przychod"] for p in szereg["punkty"]), self.przeglad["okresy"]["30"]["biezace"]["przychod"])
        self.assertTrue(any(p["poprzedni"] for p in szereg["punkty"]))

    def test_wykres_dzisiejszy_jest_godzinowy(self) -> None:
        szereg = model.przeglad(self.zbior, TERAZ, "dzis", NAZWY)["szereg"]
        self.assertEqual(szereg["krok"], "godzina")
        self.assertEqual(len(szereg["punkty"]), 13)
        self.assertEqual({p["t"]: p["przychod"] for p in szereg["punkty"] if p["przychod"]}, {"2026-10-21 09": 14900, "2026-10-21 10": 4900})

    def test_waluta_bez_kursu_nie_jest_liczona_jako_zero_przychodu(self) -> None:
        oplaty = [oplata_gbp()]
        zbior = przeliczony(zbior_probny(oplaty))
        okres = model.przeglad(zbior, TERAZ, "7", NAZWY)["okresy"]["7"]["biezace"]
        self.assertEqual((okres["transakcje"], okres["przychod_brutto"], okres["bez_kursu"]), (1, 0, 1))
        lista = model.transakcje(zbior, TERAZ, {"okres": "7"}, NAZWY)
        self.assertIsNone(lista["transakcje"][0]["kwota_pln"])
        self.assertEqual(lista["bez_kursu"], 1)

    def test_waluta_bez_dziesietnych(self) -> None:
        from danaco_diagnostic.sales_nbp import dzielnik_waluty

        self.assertEqual((dzielnik_waluty("jpy"), dzielnik_waluty("pln"), dzielnik_waluty("kwd")), (1, 100, 1000))

    def test_zmiana_procent(self) -> None:
        self.assertEqual(model.zmiana_procent(150, 100), 50)
        self.assertEqual(model.zmiana_procent(50, 100), -50)
        self.assertIsNone(model.zmiana_procent(5, 0))
        self.assertIsNone(model.zmiana_procent(None, 5))


def oplata_gbp() -> dict[str, Any]:
    from .sales_helpers import czas, oplata

    return oplata("ch_gbp", czas(1), 1000, "gbp")


class TestListaTransakcji(unittest.TestCase):
    def setUp(self) -> None:
        self.zbior = przeliczony()

    def lista(self, **parametry: Any) -> dict[str, Any]:
        return model.transakcje(self.zbior, TERAZ, parametry, NAZWY)

    def test_domyslnie_30_dni_najnowsze_pierwsze(self) -> None:
        wynik = self.lista()
        self.assertEqual(wynik["razem"], 8)
        self.assertEqual(wynik["transakcje"][0]["id"], "ch_dzis_ek")
        self.assertEqual([t["ts"] for t in wynik["transakcje"]], sorted((t["ts"] for t in wynik["transakcje"]), reverse=True))

    def test_filtry_status_platforma_produkt_rodzaj(self) -> None:
        self.assertEqual({t["id"] for t in self.lista(status="nieudana")["transakcje"]}, {"ch_nieudana"})
        self.assertEqual({t["id"] for t in self.lista(platforma="lex")["transakcje"]}, {"ch_wczoraj_lex", "ch_spor"})
        self.assertEqual({t["id"] for t in self.lista(produkt="Nexus Pro")["transakcje"]}, {"ch_dzis_nexus", "ch_usd"})
        self.assertEqual({t["rodzaj"] for t in self.lista(rodzaj="subskrypcja")["transakcje"]}, {"subskrypcja"})
        self.assertEqual(self.lista(okres="dzis")["razem"], 2)
        self.assertEqual(self.lista(okres="wszystko")["razem"], 10)

    def test_szukanie_po_produkcie_kkliencie_i_identyfikatorze(self) -> None:
        self.assertEqual({t["id"] for t in self.lista(q="lex pro")["transakcje"]}, {"ch_wczoraj_lex", "ch_spor"})
        self.assertEqual({t["id"] for t in self.lista(q="ch_usd")["transakcje"]}, {"ch_usd"})
        self.assertEqual({t["id"] for t in self.lista(q="an***@f***")["transakcje"]}, {"ch_wczoraj_lex", "ch_spor"})

    def test_sortowanie_po_kwocie_i_produkcie(self) -> None:
        kwoty = [t["kwota_pln"] for t in self.lista(sortuj="-kwota_pln")["transakcje"]]
        self.assertEqual(kwoty, sorted(kwoty, reverse=True))
        produkty = [t["produkt"].lower() for t in self.lista(sortuj="produkt")["transakcje"]]
        self.assertEqual(produkty, sorted(produkty))

    def test_strony(self) -> None:
        pierwsza = self.lista(na_stronie=10, strona=1)
        self.assertEqual((pierwsza["razem"], len(pierwsza["transakcje"])), (8, 8))
        self.assertEqual(self.lista(na_stronie=10, strona=2)["transakcje"], [])
        po_dziesiec = self.lista(okres="wszystko", na_stronie=10)
        self.assertEqual((po_dziesiec["razem"], len(po_dziesiec["transakcje"])), (10, 10))
        pierwsze_trzy = model.transakcje(self.zbior, TERAZ, {"okres": "wszystko", "na_stronie": 10, "strona": 1}, NAZWY)
        self.assertEqual(pierwsze_trzy["na_stronie"], 10)

    def test_podsumowanie_dotyczy_calego_wyniku_filtra(self) -> None:
        wynik = self.lista(platforma="e-kancelaria", status="udana")
        self.assertEqual((wynik["razem"], wynik["udane"], wynik["suma_pln"]), (1, 1, 4900))

    def test_nieprawidlowe_parametry(self) -> None:
        for parametry in ({"okres": "rok"}, {"status": "dziwny"}, {"rodzaj": "x"}, {"sortuj": "-haslo"}, {"na_stronie": 7}, {"strona": 0}, {"strona": True}):
            with self.subTest(parametry=parametry), self.assertRaises(ValueError):
                self.lista(**parametry)

    def test_wiersz_ma_etykiety_po_polsku_i_klienta_zamaskowanego(self) -> None:
        wiersz = next(t for t in self.lista(okres="wszystko")["transakcje"] if t["id"] == "ch_usd")
        self.assertEqual((wiersz["status_nazwa"], wiersz["platforma_nazwa"], wiersz["klient"], wiersz["waluta"], wiersz["kurs"]), ("Udana", "Danaco Nexus", "ja***@e***.com", "USD", "3.91"))
        self.assertEqual(wiersz["kwota_pln"], 7820)


class TestZdarzeniaSubskrypcji(unittest.TestCase):
    def test_nowe_odnowione_i_anulowane(self) -> None:
        zdarzenia = model.zdarzenia_subskrypcji(przeliczony(), TERAZ, "7", NAZWY)
        rodzaje = sorted(z["rodzaj"] for z in zdarzenia)
        self.assertEqual(rodzaje, ["anulowana", "nowa", "nowa", "odnowiona"])
        anulowana = next(z for z in zdarzenia if z["rodzaj"] == "anulowana")
        self.assertEqual(anulowana["platforma"], "nexus")
        self.assertEqual(anulowana["kwota_pln"], 14900)


class TestTryb(unittest.TestCase):
    def test_tryb_testowy_z_danych_i_mieszany(self) -> None:
        zbior = zbior_probny()
        self.assertEqual(model.tryb_zbioru(zbior, "test"), "test")
        zbior["oplaty"][0]["tryb"] = "live"
        self.assertEqual(model.tryb_zbioru(zbior, "test"), "mieszany")


if __name__ == "__main__":
    unittest.main()
