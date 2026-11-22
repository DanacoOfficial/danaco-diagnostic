# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import math
import unittest
from typing import Any

from danaco_diagnostic import official_addresses as modul_adresow
from danaco_diagnostic import agents
from danaco_diagnostic import visits_classification as klasyfikacja
from danaco_diagnostic import data_center_network
from danaco_diagnostic.caddy_logs import parsuj_wiersz
from danaco_diagnostic.visits_collection import MAKS_PRZEGLADAREK_Z_ADRESU

from .visits_help import CADDYFILE, POCZATEK, PodstawaOdwiedzin, czlowiek, dopisz, linia

APLIKACJA_NEXUS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) NexusDesktop/1.4.2 Chrome/124.0.0.0 Electron/30.0.0 Safari/537.36"
APLIKACJA_CLAUDE = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Claude/0.9.1 Chrome/124.0.0.0 Electron/30.0.0 Safari/537.36"
HOST_APLIKACJI = "danaco-nexus.pl"


def przegladarka(numer: int) -> str:
    return f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{100 + numer}.0.0.0 Safari/537.36"


class TestSieciAutomatow(unittest.TestCase):
    def test_sieci_automatow_z_listy_ludzi_sa_w_centrach_danych(self) -> None:
        for asn, nazwa in ((3257, "GTT"), (3356, "Level 3"), (399275, "Solid Systems"), (30823, "aurologic"), (62744, "Quintex"), (7941, "Internet Archive"),
                           (399784, "Internet Archive Canada"), (46635, "AviationAI"), (40834, "Charles River"), (203861, "Miteflux"),
                           (136958, "China Unicom"), (23764, "China Telecom Global"), (38283, "China Telecom IDC")):
            with self.subTest(nazwa=nazwa):
                self.assertTrue(data_center_network.z_centrum_danych(asn))

    def test_ogolne_sieci_dostepowe_nie_sa_centrami_danych(self) -> None:
        for asn in (5617, 8374, 12912, 39603, 4134, 4837, 6830):
            with self.subTest(asn=asn):
                self.assertFalse(data_center_network.z_centrum_danych(asn))


class TestSygnaturAplikacjiWlasciciela(PodstawaOdwiedzin):
    def rodzaje(self, baza) -> list[tuple[str, str | None]]:
        return [(w["ip"], w["rodzaj_robota"]) for w in baza.polaczenie.execute("SELECT ip, rodzaj_robota FROM wizyty ORDER BY id")]

    def test_naglowek_klienta_claude_to_ruch_wlasny_a_aplikacji_nexusa_zalogowany_uzytkownik(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik, *czlowiek(t, ip="91.201.1.1", agent=APLIKACJA_NEXUS), *czlowiek(t, ip="91.201.1.2", agent=APLIKACJA_CLAUDE), *czlowiek(t, ip="91.201.1.3"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual(self.rodzaje(baza), [("91.201.1.1", "zalogowany użytkownik aplikacji"), ("91.201.1.2", "ruch wewnętrzny"), ("91.201.1.3", None)])

    def zbieracz_z_hostem_aplikacji(self, baza):
        self.caddyfile.write_text(CADDYFILE + f"\n{HOST_APLIKACJI} {{\n\trespond \"ok\"\n}}\n", encoding="utf-8")
        return self.zbieracz(baza)

    def zapytanie_o_logowanie(self, t: float, ip: str = "91.201.1.1", status: int = 200):
        return linia(t, ip=ip, host=HOST_APLIKACJI, uri="/api/auth/me", status=status, typ="application/json")

    def test_zapytanie_o_logowanie_przed_i_po_dokumencie_oznacza_wizyte_jako_uzytkownika_aplikacji(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               self.zapytanie_o_logowanie(t, "91.201.1.1"), *czlowiek(t + 1, ip="91.201.1.1", host=HOST_APLIKACJI),
               *czlowiek(t + 2, ip="91.201.1.2", host=HOST_APLIKACJI), self.zapytanie_o_logowanie(t + 3, "91.201.1.2"),
               *czlowiek(t + 4, ip="91.201.1.3", host=HOST_APLIKACJI))
        baza = self.baza()
        self.zbieracz_z_hostem_aplikacji(baza).cykl()
        uzytkownik = "zalogowany użytkownik aplikacji"
        self.assertEqual(self.rodzaje(baza), [("91.201.1.1", uzytkownik), ("91.201.1.2", uzytkownik), ("91.201.1.3", None)])

    def test_samo_zapytanie_o_logowanie_nie_tworzy_wizyty_ani_bledu(self) -> None:
        dopisz(self.dziennik, self.zapytanie_o_logowanie(POCZATEK, status=401), self.zapytanie_o_logowanie(POCZATEK + 5, status=200))
        baza = self.baza()
        wynik = self.zbieracz_z_hostem_aplikacji(baza).cykl()
        self.assertEqual((baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], wynik.bledy, wynik.odslony), (0, 0, 0))

    def test_odmowa_zapytania_o_logowanie_nie_oznacza_wizyty_jako_wlasnej(self) -> None:
        # Strona pyta o logowanie u każdego gościa; bez sesji odpowiada 401 i taki gość zostaje zwykłym odwiedzającym.
        t = POCZATEK
        dopisz(self.dziennik, self.zapytanie_o_logowanie(t, status=401), *czlowiek(t + 1, host=HOST_APLIKACJI))
        baza = self.baza()
        self.zbieracz_z_hostem_aplikacji(baza).cykl()
        self.assertEqual(self.rodzaje(baza), [("91.201.1.1", None)])

    def test_aplikacja_ani_zalogowany_uzytkownik_nie_wskazuja_adresu_wlasciciela(self) -> None:
        # Nagłówek aplikacji i udane sprawdzenie logowania nie mówią, kto je wysłał, więc ich adres nie wyklucza innych wizyt: właściciela
        # wskazują tylko jego logowania do diagnostyki. Sama wizyta aplikacji dalej jest ruchem własnym.
        t = POCZATEK + 86400
        dopisz(self.dziennik, *czlowiek(t - 86400, ip="91.201.1.1"), *czlowiek(t, ip="91.201.1.1", agent=APLIKACJA_CLAUDE),
               *czlowiek(t + 60, ip="91.201.1.2", host=HOST_APLIKACJI), self.zapytanie_o_logowanie(t + 120, "91.201.1.2"), *czlowiek(t + 3600, ip="91.201.1.3", host=HOST_APLIKACJI))
        baza = self.baza()
        zbieracz = self.zbieracz_z_hostem_aplikacji(baza)
        zbieracz.cykl()
        self.assertEqual(self.rodzaje(baza), [("91.201.1.1", None), ("91.201.1.1", "ruch wewnętrzny"), ("91.201.1.2", "zalogowany użytkownik aplikacji"), ("91.201.1.3", None)])
        self.assertEqual(modul_adresow.wczytaj(baza.katalog), {})

    def test_zapytanie_na_innej_witrynie_nie_oznacza_wizyty(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik, linia(t, host="example.pl", uri="/api/auth/me", typ="application/json"), *czlowiek(t + 1, host="example.pl"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual(self.rodzaje(baza), [("91.201.1.1", None)])

    def test_znacznik_aplikacji_przetrwa_przeklasyfikowanie(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik, self.zapytanie_o_logowanie(t), *czlowiek(t + 1, host=HOST_APLIKACJI))
        baza = self.baza()
        zbieracz = self.zbieracz_z_hostem_aplikacji(baza)
        zbieracz.cykl()
        zbieracz._przeklasyfikuj("1=1", ())
        self.assertEqual(self.rodzaje(baza), [("91.201.1.1", "zalogowany użytkownik aplikacji")])


class TestZachowaniaAutomatu(PodstawaOdwiedzin):
    def rodzaje(self, baza) -> list[tuple[str | None, str | None]]:
        return [(w["robot"], w["rodzaj_robota"]) for w in baza.polaczenie.execute("SELECT robot, rodzaj_robota FROM wizyty ORDER BY id")]

    def test_wiele_przegladarek_z_jednego_adresu_w_godzine_to_automat(self) -> None:
        t = POCZATEK
        linie = [wpis for i in range(MAKS_PRZEGLADAREK_Z_ADRESU + 1) for wpis in czlowiek(t + i * 60, ip="91.201.1.1", agent=przegladarka(i))]
        dopisz(self.dziennik, *linie)
        baza = self.baza()
        self.zbieracz(baza).cykl()
        rodzaje = self.rodzaje(baza)
        self.assertEqual(len(rodzaje), MAKS_PRZEGLADAREK_Z_ADRESU + 1)
        self.assertEqual(set(rodzaje), {(agents.NAZWA_ROTACJA_PRZEGLADAREK, agents.RODZAJ_PRAWDOPODOBNY_AUTOMAT)})

    def test_kilka_przegladarek_z_jednego_adresu_to_ludzie(self) -> None:
        t = POCZATEK
        linie = [wpis for i in range(MAKS_PRZEGLADAREK_Z_ADRESU) for wpis in czlowiek(t + i * 60, ip="91.201.1.1", agent=przegladarka(i))]
        dopisz(self.dziennik, *linie)
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual(set(self.rodzaje(baza)), {(None, None)})

    def test_przegladarki_rozlozone_na_wiele_godzin_to_ludzie(self) -> None:
        t = POCZATEK
        linie = [wpis for i in range(MAKS_PRZEGLADAREK_Z_ADRESU + 3) for wpis in czlowiek(t + i * 3 * 3600, ip="91.201.1.1", agent=przegladarka(i))]
        dopisz(self.dziennik, *linie)
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual(set(self.rodzaje(baza)), {(None, None)})

    def test_rotacja_w_kolejnym_cyklu_poprawia_wczesniej_zapisane_wizyty(self) -> None:
        t = POCZATEK
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        dopisz(self.dziennik, *[wpis for i in range(MAKS_PRZEGLADAREK_Z_ADRESU) for wpis in czlowiek(t + i * 60, agent=przegladarka(i))])
        zbieracz.cykl()
        self.assertEqual(set(self.rodzaje(baza)), {(None, None)})
        dopisz(self.dziennik, *czlowiek(t + 1000, agent=przegladarka(50)))
        zbieracz.cykl()
        self.assertEqual(set(self.rodzaje(baza)), {(agents.NAZWA_ROTACJA_PRZEGLADAREK, agents.RODZAJ_PRAWDOPODOBNY_AUTOMAT)})

    def test_setki_odslon_z_jednego_adresu_to_automat(self) -> None:
        t = POCZATEK
        sciezki = [linia(t + i * 40, uri=f"/dokument-{i}") for i in range(klasyfikacja.MAKS_ODSLON_WIZYTY_LUDZKIEJ + 5)]
        dopisz(self.dziennik, linia(t, uri="/styl.css", typ="text/css"), *sciezki)
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual(self.rodzaje(baza), [(agents.NAZWA_MASOWE_POBIERANIE, agents.RODZAJ_PRAWDOPODOBNY_AUTOMAT)])

    def test_kilkadziesiat_odslon_w_kilka_minut_to_automat_a_te_same_w_godzine_to_czlowiek(self) -> None:
        t = POCZATEK
        szybko = [linia(t + i * 3, uri=f"/s-{i}") for i in range(klasyfikacja.MIN_ODSLON_DO_OCENY_TEMPA + 5)]
        wolno = [linia(t + i * 80, ip="91.201.1.2", uri=f"/s-{i}") for i in range(klasyfikacja.MIN_ODSLON_DO_OCENY_TEMPA + 5)]
        styl = linia(t, uri="/styl.css", typ="text/css"), linia(t, ip="91.201.1.2", uri="/styl.css", typ="text/css")
        dopisz(self.dziennik, szybko[0], wolno[0], *styl, *szybko[1:], *wolno[1:])
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wyniki = {w["ip"]: w["rodzaj_robota"] for w in baza.polaczenie.execute("SELECT ip, rodzaj_robota FROM wizyty")}
        self.assertEqual(wyniki, {"91.201.1.1": agents.RODZAJ_PRAWDOPODOBNY_AUTOMAT, "91.201.1.2": None})


class TestZnacznikowCzasu(PodstawaOdwiedzin):
    def wiersz(self, ts: Any) -> bytes:
        wpis = json.loads(linia(POCZATEK))
        wpis["ts"] = ts
        return (json.dumps(wpis, ensure_ascii=False) + "\n").encode("utf-8")

    def test_parser_odrzuca_czas_nieskonczony_i_nie_liczbowy(self) -> None:
        for ts in (math.inf, -math.inf, math.nan):
            with self.subTest(ts=ts):
                self.assertIsNone(parsuj_wiersz(self.wiersz(ts)))
        self.assertIsNotNone(parsuj_wiersz(self.wiersz(POCZATEK)))

    def test_wpisy_z_przyszlosci_i_sprzed_epoki_nie_psuja_stanu(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik, self.wiersz(math.inf), self.wiersz(self.zegar() + 5 * 86400), self.wiersz(0), self.wiersz(-5), *czlowiek(t))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        wynik = zbieracz.cykl()
        self.assertEqual((wynik.wpisy, wynik.pominiete_wiersze, wynik.bledne_wpisy), (2, 4, 0))
        self.assertTrue(math.isfinite(zbieracz._maks_t))
        self.assertEqual(zbieracz._maks_t, float(t))
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 1)
        dopisz(self.dziennik, *czlowiek(t + 40 * 60))
        zbieracz.cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 2)


if __name__ == "__main__":
    unittest.main()
