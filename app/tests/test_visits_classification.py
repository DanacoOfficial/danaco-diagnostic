# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import agents
from danaco_diagnostic import visits_database as baza_modul
from danaco_diagnostic import visits_queries as zapytania
from danaco_diagnostic import visits_collection as zbieranie_modul
from danaco_diagnostic import official_addresses as adresy
from danaco_diagnostic.visits_classification import SiecWlasna, ustal_robota
from danaco_diagnostic.settings import ADRESY_WEWNETRZNE_DOMYSLNE

from .visits_help import CHROME_TELEFON, GOOGLEBOT, POCZATEK, PodstawaOdwiedzin, czlowiek, dopisz, linia

WLASNA = SiecWlasna.z_ustawien(ADRESY_WEWNETRZNE_DOMYSLNE)
CSS = {"uri": "/styl.css", "typ": "text/css"}


def ruch(**pola: Any):
    argumenty: dict[str, Any] = {
        "ip": "91.201.1.1", "asn": None, "odslon": 1, "zasoby": True, "skaner": False, "robot_agenta": None, "wlasna": WLASNA, "adresy_wlasciciela": {},
    }
    return ustal_robota(**{**argumenty, **pola})


class TestSieciWlasnej(unittest.TestCase):
    def test_zakresy_niepubliczne_i_adresy_serwerow(self) -> None:
        for ip in ("10.0.0.5", "10.77.0.2", "172.16.4.4", "192.168.1.20", "127.0.0.1", "::1", "169.254.1.1", "fd00::1", "fe80::1", "100.64.3.3", "::ffff:10.1.2.3",
                   "5.39.69.152", "193.70.46.37", "2001:41d0:303:c25::1", "2001:41d0:8:8798:aaaa:bbbb:cccc:1", "2001:41d0:601:1100::7"):
            with self.subTest(ip=ip):
                self.assertTrue(WLASNA.zawiera(ip))

    def test_adresy_publiczne_i_dokumentacyjne_nie_sa_ruchem_wlasnym(self) -> None:
        for ip in ("91.201.1.1", "8.8.8.8", "5.39.69.153", "193.70.46.38", "2001:41d0:303:c26::1", "2001:db8::1", "198.51.100.7", "203.0.113.9", "nie adres", ""):
            with self.subTest(ip=ip):
                self.assertFalse(WLASNA.zawiera(ip))

    def test_wlasne_adresy_z_ustawien_i_niepoprawne_wpisy(self) -> None:
        siec = SiecWlasna.z_ustawien(["91.201.1.0/24", "2001:db8::/32", "to nie adres"])
        self.assertTrue(siec.zawiera("91.201.1.77"))
        self.assertTrue(siec.zawiera("2001:db8::5"))
        self.assertFalse(siec.zawiera("91.201.2.1"))


class TestUstalaniaRodzaju(unittest.TestCase):
    def test_czlowiek_z_zasobami_i_bez_sieci_centrum_danych(self) -> None:
        self.assertIsNone(ruch())
        self.assertIsNone(ruch(odslon=0, zasoby=False))

    def test_przegladarka_bez_zasobow_z_jedna_odslona_to_prawdopodobny_automat(self) -> None:
        oczekiwane = (agents.NAZWA_PRAWDOPODOBNY_AUTOMAT, agents.RODZAJ_PRAWDOPODOBNY_AUTOMAT)
        self.assertEqual(ruch(zasoby=False), oczekiwane)
        self.assertEqual(ruch(zasoby=False, odslon=2), oczekiwane)
        self.assertEqual(ruch(zasoby=False, odslon=3), oczekiwane)
        self.assertIsNone(ruch(zasoby=True))
        self.assertEqual(ruch(zasoby=False, odslon=4), (agents.NAZWA_NIEPEWNY_BEZ_DOWODU, agents.RODZAJ_NIEPEWNY))

    def test_centrum_danych_wedlug_numeru_sieci(self) -> None:
        self.assertEqual(ruch(asn=20473, zasoby=False)[1], agents.RODZAJ_CENTRUM_DANYCH)
        self.assertEqual(ruch(asn=20473, zasoby=True)[1], agents.RODZAJ_AUTOMAT_Z_CHMURY)
        self.assertEqual(ruch(asn=43515, zasoby=False, odslon=5)[1], agents.RODZAJ_CENTRUM_DANYCH)

    def test_ruch_wlasny_wygrywa_ze_wszystkim(self) -> None:
        wlasny = (agents.NAZWA_RUCH_WEWNETRZNY, agents.RODZAJ_RUCH_WEWNETRZNY)
        self.assertEqual(ruch(ip="10.77.0.5"), wlasny)
        self.assertEqual(ruch(ip="5.39.69.152", asn=16276, zasoby=False, odslon=0), wlasny)
        self.assertEqual(ruch(ip="127.0.0.1", robot_agenta=("Googlebot", agents.RODZAJ_WYSZUKIWARKA), skaner=True), wlasny)
        self.assertEqual(ruch(ip="91.201.1.1", adresy_wlasciciela={"91.201.1.1": 5.0}), wlasny)
        self.assertEqual(ruch(ip="2001:41d0:303:c25:0:0:0:9"), wlasny)

    def test_adres_z_puli_komórkowej_wyklucza_tylko_wizyty_z_okna_wokol_logowania(self) -> None:
        logowanie = {"91.201.1.1": 1_000_000.0}
        wlasny = (agents.NAZWA_RUCH_WEWNETRZNY, agents.RODZAJ_RUCH_WEWNETRZNY)
        self.assertEqual(ruch(asn=12912, adresy_wlasciciela=logowanie, poczatek=1_000_000.0 + 3600), wlasny)
        self.assertEqual(ruch(asn=12912, adresy_wlasciciela=logowanie, poczatek=1_000_000.0 - 86000), wlasny)
        self.assertIsNone(ruch(asn=12912, adresy_wlasciciela=logowanie, poczatek=1_000_000.0 + 3 * 86400))
        self.assertEqual(ruch(asn=64999, adresy_wlasciciela=logowanie, poczatek=1_000_000.0 + 30 * 86400), wlasny)

    def test_okno_adresu_komorkowego_jest_wokol_kazdego_logowania(self) -> None:
        wlasny = (agents.NAZWA_RUCH_WEWNETRZNY, agents.RODZAJ_RUCH_WEWNETRZNY)
        logowania = {"91.201.1.1": [1_000_000.0, 1_000_000.0 + 2.5 * 86400]}
        self.assertEqual(ruch(asn=12912, adresy_wlasciciela=logowania, poczatek=1_000_000.0 + 2.5 * 86400 + 3600), wlasny)
        self.assertEqual(ruch(asn=12912, adresy_wlasciciela=logowania, poczatek=1_000_000.0 + 3600), wlasny)
        self.assertIsNone(ruch(asn=12912, adresy_wlasciciela=logowania, poczatek=1_000_000.0 + 1.25 * 86400))

    def test_orange_z_adresem_stalym_jest_ruchem_wlasnym_a_z_przydzielanym_tylko_w_oknie(self) -> None:
        wlasny = (agents.NAZWA_RUCH_WEWNETRZNY, agents.RODZAJ_RUCH_WEWNETRZNY)
        stale = {"178.43.1.1": [1_000_000.0, 1_000_000.0 + 4 * 86400]}
        self.assertEqual(ruch(ip="178.43.1.1", asn=5617, adresy_wlasciciela=stale, poczatek=1_000_000.0 + 40 * 86400), wlasny)
        przydzielany = {"178.43.1.1": [1_000_000.0, 1_000_000.0 + 86400]}
        self.assertIsNone(ruch(ip="178.43.1.1", asn=5617, adresy_wlasciciela=przydzielany, poczatek=1_000_000.0 + 40 * 86400))
        self.assertEqual(ruch(ip="178.43.1.1", asn=5617, adresy_wlasciciela=przydzielany, poczatek=1_000_000.0 + 3600), wlasny)
        inny_adres = {"178.43.9.9": [1_000_000.0]}
        self.assertIsNone(ruch(ip="178.43.1.1", asn=5617, adresy_wlasciciela=inny_adres, poczatek=1_000_000.0))

    def test_znaczniki_zachowania_i_aplikacji_wylaczaja_wizyte_z_ludzi(self) -> None:
        automat = agents.RODZAJ_PRAWDOPODOBNY_AUTOMAT
        self.assertEqual(ruch(aplikacja=True), (agents.NAZWA_UZYTKOWNIK_APLIKACJI, agents.RODZAJ_UZYTKOWNIK_APLIKACJI))
        self.assertEqual(ruch(rotacja_przegladarek=True), (agents.NAZWA_ROTACJA_PRZEGLADAREK, automat))
        self.assertEqual(ruch(aplikacja=True, rotacja_przegladarek=True)[1], agents.RODZAJ_UZYTKOWNIK_APLIKACJI)
        self.assertEqual(ruch(aplikacja=True, ip="10.77.0.5")[1], agents.RODZAJ_RUCH_WEWNETRZNY)
        robot = ("Googlebot", agents.RODZAJ_WYSZUKIWARKA)
        self.assertEqual(ruch(rotacja_przegladarek=True, robot_agenta=robot), robot)
        self.assertEqual(ruch(rotacja_przegladarek=True, asn=20473, zasoby=True)[1], automat)

    def test_masowe_pobieranie_wedlug_liczby_odslon_i_tempa(self) -> None:
        automat = (agents.NAZWA_MASOWE_POBIERANIE, agents.RODZAJ_PRAWDOPODOBNY_AUTOMAT)
        self.assertEqual(ruch(odslon=150, poczatek=0.0, koniec=86400.0), automat)
        self.assertEqual(ruch(odslon=45, poczatek=0.0, koniec=120.0), automat)
        self.assertIsNone(ruch(odslon=45, poczatek=0.0, koniec=3600.0))
        self.assertIsNone(ruch(odslon=39, poczatek=0.0, koniec=60.0))
        self.assertIsNone(ruch(odslon=149, poczatek=0.0, koniec=86400.0))

    def test_robot_z_naglowka_i_skaner(self) -> None:
        robot = ("Googlebot", agents.RODZAJ_WYSZUKIWARKA)
        self.assertEqual(ruch(robot_agenta=robot, asn=20473), robot)
        self.assertEqual(ruch(skaner=True)[1], agents.RODZAJ_SKANER)
        self.assertEqual(ruch(skaner=True, robot_agenta=robot), robot)
        self.assertEqual(ruch(skaner=True, robot_agenta=("Inny robot", agents.RODZAJ_INNY))[1], agents.RODZAJ_SKANER)


class TestAdresowLogowania(PodstawaOdwiedzin):
    def test_zapis_pliku_0600_z_limitami_i_odczyt(self) -> None:
        katalog = self.katalog / "dane-adresow"
        teraz = adresy._teraz()
        adresy.dopisz(katalog, "178.43.1.1", teraz)
        adresy.dopisz(katalog, "::ffff:178.43.1.2", teraz - 10)
        adresy.dopisz(katalog, "nie-adres", teraz)
        adresy.dopisz(katalog, "178.43.1.3", teraz - 181 * 86400)
        self.assertEqual(adresy.wczytaj(katalog), {"178.43.1.1": [teraz], "178.43.1.2": [teraz - 10]})
        self.assertEqual((katalog / adresy.NAZWA_PLIKU).stat().st_mode & 0o777, 0o600)

    def test_najwyzej_500_najnowszych_adresow(self) -> None:
        katalog = self.katalog / "dane-adresow"
        teraz = adresy._teraz()
        adresy.scal(katalog, {f"10.1.{i // 250}.{i % 250 + 1}": teraz - i for i in range(700)})
        wczytane = adresy.wczytaj(katalog)
        self.assertEqual(len(wczytane), adresy.MAKS_WPISOW)
        self.assertIn("10.1.0.1", wczytane)
        self.assertNotIn("10.1.2.200", wczytane)

    def test_scalanie_nadeslanych_adresow_bierze_nowszy_czas_i_pomija_smieci(self) -> None:
        katalog = self.katalog / "dane-adresow"
        teraz = adresy._teraz()
        adresy.dopisz(katalog, "178.43.1.1", teraz)
        adresy.scal(katalog, {"178.43.1.1": teraz - 100, "178.43.1.2": teraz - 5, "zly": teraz, "178.43.1.4": "dawno", "178.43.1.5": True})
        adresy.scal(katalog, ["to nie słownik"])
        self.assertEqual(adresy.wczytaj(katalog), {"178.43.1.1": [teraz], "178.43.1.2": [teraz - 5]})

    def test_adres_trzyma_liste_czasow_logowan_z_limitem_i_scala_bliskie(self) -> None:
        katalog = self.katalog / "dane-adresow"
        teraz = adresy._teraz()
        for i in range(adresy.MAKS_LOGOWAN_ADRESU + 10):
            adresy.dopisz(katalog, "178.43.1.1", teraz - i * 7200)
        adresy.dopisz(katalog, "178.43.1.1", teraz - 60)
        czasy = adresy.wczytaj(katalog)["178.43.1.1"]
        self.assertEqual(len(czasy), adresy.MAKS_LOGOWAN_ADRESU)
        self.assertEqual(czasy, sorted(czasy))
        self.assertEqual(czasy[-1], teraz)

    def test_stary_format_z_jednym_czasem_jest_odczytywany(self) -> None:
        katalog = self.katalog / "dane-adresow"
        katalog.mkdir()
        teraz = adresy._teraz()
        (katalog / adresy.NAZWA_PLIKU).write_text(json.dumps({"adresy": {"178.43.1.1": teraz, "178.43.1.2": [teraz - 5, "x", True, float("inf")]}, "historia_zaimportowana": True}), encoding="utf-8")
        self.assertEqual(adresy.wczytaj(katalog), {"178.43.1.1": [teraz], "178.43.1.2": [teraz - 5]})
        adresy.scal(katalog, {"178.43.1.1": [teraz - 3 * 86400, teraz]})
        self.assertEqual(adresy.wczytaj(katalog)["178.43.1.1"], [teraz - 3 * 86400, teraz])

    def test_historia_ze_wszystkich_dziennikow_akcji_tylko_udane_pelne_logowania(self) -> None:
        logi = self.katalog / "logs"
        logi.mkdir()
        wpis = lambda czas, ip, wynik="ok", zdarzenie="logowanie": json.dumps({"czas": czas, "zdarzenie": zdarzenie, "zrodlo": ip, "wynik": wynik}) + "\n"  # noqa: E731
        (logi / "akcje-2026-08.jsonl").write_text(wpis("2026-08-20T10:00:00Z", "178.43.1.1") + "to nie json\n", encoding="utf-8")
        (logi / "akcje-2026-10.jsonl").write_text(
            wpis("2026-10-01T10:00:00Z", "178.43.1.1") + wpis("2026-10-02T10:00:00Z", "178.43.1.2", "haslo-ok") + wpis("2026-10-02T10:00:00Z", "178.43.1.3", "odmowa:zle-haslo")
            + wpis("2026-10-02T10:00:00Z", "178.43.1.4", zdarzenie="wykonanie"), encoding="utf-8")
        katalog = self.katalog / "dane-adresow"
        adresy.importuj_historie(katalog, logi)
        wczytane = adresy.wczytaj(katalog)
        self.assertEqual(set(wczytane), {"178.43.1.1"})
        self.assertEqual(wczytane["178.43.1.1"], [1787220000.0, 1790848800.0])
        (logi / "akcje-2026-10.jsonl").write_text(wpis("2026-10-03T10:00:00Z", "178.43.1.9"), encoding="utf-8")
        adresy.importuj_historie(katalog, logi)
        self.assertEqual(set(adresy.wczytaj(katalog)), {"178.43.1.1"})

    def test_brak_katalogu_logow_i_za_duzy_plik(self) -> None:
        katalog = self.katalog / "dane-adresow"
        adresy.importuj_historie(katalog, None)
        adresy.importuj_historie(katalog, self.katalog / "brak")
        self.assertEqual(adresy.wczytaj(katalog), {})
        logi = self.katalog / "logs"
        logi.mkdir()
        (logi / "akcje-2026-10.jsonl").write_text(json.dumps({"czas": "2026-10-01T10:00:00Z", "zdarzenie": "logowanie", "zrodlo": "178.43.1.1", "wynik": "ok"}) + "\n", encoding="utf-8")
        with mock.patch.object(adresy, "MAKS_ROZMIAR_DZIENNIKA_B", 10):
            adresy.importuj_historie(self.katalog / "dane-adresow-2", logi)
        self.assertEqual(adresy.wczytaj(self.katalog / "dane-adresow-2"), {})


class TestKlasyfikacjiWZbieraczu(PodstawaOdwiedzin):
    def wizyty(self, baza, gdzie: str = "1=1") -> list[Any]:
        return baza.polaczenie.execute(f"SELECT * FROM wizyty WHERE {gdzie} ORDER BY id").fetchall()

    def ludzie_dnia(self, baza) -> int:
        wiersz = baza.polaczenie.execute(
            "SELECT wizyty FROM agregaty WHERE dzien = ? AND wymiar = 'razem' AND ludzie = 1", (baza_modul.dzien_z_czasu(POCZATEK),),
        ).fetchone()
        return wiersz["wizyty"] if wiersz else 0

    def test_przegladarka_bez_zasobow_z_jedna_odslona_nie_liczy_sie_do_ludzi(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               linia(t, ip="91.201.1.1"),
               *czlowiek(t + 1, ip="91.201.1.2"),
               *czlowiek(t + 2, ip="91.201.1.3"), linia(t + 3, ip="91.201.1.3", uri="/cennik"),
               linia(t + 4, ip="91.201.1.4"), linia(t + 5, ip="91.201.1.4", uri="/cennik"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyty = {w["ip"]: w for w in self.wizyty(baza)}
        self.assertEqual((wizyty["91.201.1.1"]["robot"], wizyty["91.201.1.1"]["rodzaj_robota"]), ("Przeglądarka bez pobranych zasobów strony", "prawdopodobny automat"))
        self.assertIsNone(wizyty["91.201.1.2"]["robot"])
        self.assertIsNone(wizyty["91.201.1.3"]["robot"])
        self.assertEqual(wizyty["91.201.1.4"]["rodzaj_robota"], "prawdopodobny automat")
        self.assertEqual(self.ludzie_dnia(baza), 2)

    def test_pliki_strony_w_kolejnym_przebiegu_zdejmuja_oznaczenie_automatu(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, ip="91.201.1.1"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.cykl()
        self.assertEqual(self.wizyty(baza)[0]["rodzaj_robota"], "prawdopodobny automat")
        self.assertEqual(self.ludzie_dnia(baza), 0)
        dopisz(self.dziennik, linia(POCZATEK + 2, ip="91.201.1.1", **CSS))
        zbieracz.cykl()
        self.assertEqual((self.wizyty(baza)[0]["robot"], self.wizyty(baza)[0]["zasoby"]), (None, 1))
        self.assertEqual(self.ludzie_dnia(baza), 1)

    def test_sam_naglowek_mozilla_5_0_to_robot_nawet_z_zasobami(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.1.1", agent="Mozilla/5.0"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual((self.wizyty(baza)[0]["rodzaj_robota"]), "inny robot")

    def test_sieci_centrow_danych_po_numerach(self) -> None:
        dopisz(self.dziennik,
               linia(POCZATEK, ip="45.32.1.1"), linia(POCZATEK + 1, ip="74.125.1.1"), linia(POCZATEK + 2, ip="185.10.1.1"),
               *czlowiek(POCZATEK + 3, ip="45.32.1.2"), *czlowiek(POCZATEK + 4, ip="91.201.1.1"))
        baza = self.baza()
        self.zbieracz(baza, self.geo()).cykl()
        wizyty = {w["ip"]: w["rodzaj_robota"] for w in self.wizyty(baza)}
        self.assertEqual(wizyty, {
            "45.32.1.1": "centrum danych", "74.125.1.1": "centrum danych", "185.10.1.1": "centrum danych",
            "45.32.1.2": "automat z chmury z przeglądarką", "91.201.1.1": None,
        })
        self.assertEqual(self.ludzie_dnia(baza), 1)

    def test_ruch_wewnetrzny_jest_osobnym_rodzajem_poza_ludzmi(self) -> None:
        wlasne = ("10.77.0.5", "127.0.0.1", "192.168.1.5", "5.39.69.152", "193.70.46.37", "2001:41d0:303:c25::5", "2001:41d0:8:8798::9", "2001:41d0:601:1100::1")
        dopisz(self.dziennik, *[linie for i, ip in enumerate(wlasne) for linie in czlowiek(POCZATEK + i, ip=ip)],
               linia(POCZATEK + 20, ip="127.0.0.1", agent=GOOGLEBOT, host="panel.example.pl"), *czlowiek(POCZATEK + 30, ip="91.201.1.1"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyty = {w["ip"]: (w["robot"], w["rodzaj_robota"]) for w in self.wizyty(baza)}
        for ip in wlasne:
            self.assertEqual(wizyty[ip], ("Ruch własny", "ruch wewnętrzny"), ip)
        self.assertEqual(wizyty["91.201.1.1"], (None, None))
        self.assertEqual(self.ludzie_dnia(baza), 1)
        rodzaje = {w["wartosc"]: w["suma"] for w in baza.polaczenie.execute(
            "SELECT wartosc, SUM(wizyty) AS suma FROM agregaty WHERE wymiar = 'rodzaj_robota' AND ludzie = 0 GROUP BY wartosc")}
        self.assertEqual(rodzaje, {"ruch wewnętrzny": 9})

    def test_adresy_wewnetrzne_z_ustawien_zastepuja_domyslne_publiczne(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.1.7"), *czlowiek(POCZATEK + 1, ip="5.39.69.152"), *czlowiek(POCZATEK + 2, ip="10.0.0.9"))
        baza = self.baza()
        self.zbieracz(baza, adresy_wewnetrzne=("91.201.1.0/24",)).cykl()
        wizyty = {w["ip"]: w["rodzaj_robota"] for w in self.wizyty(baza)}
        self.assertEqual(wizyty, {"91.201.1.7": "ruch wewnętrzny", "5.39.69.152": None, "10.0.0.9": "ruch wewnętrzny"})

    def test_zmiana_adresow_wewnetrznych_przeklasyfikowuje_zapisane_wizyty_i_agregaty(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.1.7"), *czlowiek(POCZATEK + 1, ip="91.201.1.8"))
        baza = self.baza()
        self.zbieracz(baza, adresy_wewnetrzne=()).cykl()
        self.assertEqual(self.ludzie_dnia(baza), 2)
        self.zbieracz(baza, adresy_wewnetrzne=("91.201.1.7",)).cykl()
        self.assertEqual({w["ip"]: w["rodzaj_robota"] for w in self.wizyty(baza)}, {"91.201.1.7": "ruch wewnętrzny", "91.201.1.8": None})
        self.assertEqual(self.ludzie_dnia(baza), 1)
        self.zbieracz(baza, adresy_wewnetrzne=()).cykl()
        self.assertEqual(self.ludzie_dnia(baza), 2)

    def test_adres_z_logowania_wlasciciela_jest_ruchem_wlasnym_takze_dla_zapisanych_wizyt(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="178.43.1.1"), *czlowiek(POCZATEK + 1, ip="91.201.1.1"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.cykl()
        self.assertEqual(self.ludzie_dnia(baza), 2)
        adresy.dopisz(baza.katalog, "178.43.1.1", float(POCZATEK))
        dopisz(self.dziennik, *czlowiek(POCZATEK + 100, ip="178.43.1.1", uri="/cennik"))
        zbieracz.cykl()
        wizyty = {w["ip"]: w["rodzaj_robota"] for w in self.wizyty(baza)}
        self.assertEqual(wizyty, {"178.43.1.1": "ruch wewnętrzny", "91.201.1.1": None})
        self.assertEqual(self.ludzie_dnia(baza), 1)

    def test_historia_logowan_z_dziennikow_akcji_jest_wczytana_przy_pierwszym_cyklu(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="178.43.1.1"))
        logi = self.katalog / "logs"
        logi.mkdir()
        (logi / "akcje-2026-08.jsonl").write_text(
            json.dumps({"czas": "2026-08-12T08:00:00Z", "zdarzenie": "logowanie", "zrodlo": "178.43.1.1", "wynik": "ok"}) + "\n", encoding="utf-8")
        baza = self.baza()
        self.zbieracz(baza, katalog_logow=logi).cykl()
        self.assertEqual(self.wizyty(baza)[0]["rodzaj_robota"], "ruch wewnętrzny")

    def test_pomijanie_adresow_logowania_mozna_wylaczyc(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="178.43.1.1"))
        baza = self.baza()
        adresy.dopisz(baza.katalog, "178.43.1.1", float(POCZATEK))
        self.zbieracz(baza, pomijaj_adresy_logowania=False).cykl()
        self.assertEqual(self.ludzie_dnia(baza), 1)

    def test_adres_komorkowy_wlasciciela_wyklucza_tylko_wizyty_wokol_logowania(self) -> None:
        # 91.200.0.0/14 w bazie próbnej to Orange Polska (AS5617), czyli sieć, którą zalicza się do komórkowych.
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.1.1"), *czlowiek(POCZATEK + 5 * 86400, ip="91.201.1.1", uri="/cennik"))
        baza = self.baza()
        adresy.dopisz(baza.katalog, "91.201.1.1", float(POCZATEK + 3600))
        self.zbieracz(baza, self.geo()).cykl()
        rodzaje = [w["rodzaj_robota"] for w in self.wizyty(baza)]
        self.assertEqual(rodzaje, ["ruch wewnętrzny", None])

    def test_identyfikator_kampanii_z_zapytania_nie_trafia_do_bazy(self) -> None:
        dopisz(self.dziennik,
               *czlowiek(POCZATEK, ip="91.201.1.1", uri="/oferta?gclid=SEKRETNY-GCLID-123"),
               *czlowiek(POCZATEK + 1, ip="91.201.1.2", uri="/?fbclid=IwAR-SEKRETNY-FB"),
               *czlowiek(POCZATEK + 2, ip="91.201.1.3", uri="/?msclkid=SEKRETNY-MS"),
               *czlowiek(POCZATEK + 3, ip="91.201.1.4", odsylacz="android-app://com.google.android.googlequicksearchbox"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyty = {w["ip"]: (w["zrodlo_typ"], w["zrodlo"]) for w in self.wizyty(baza)}
        self.assertEqual(wizyty, {
            "91.201.1.1": ("kampania", "Google Ads"), "91.201.1.2": ("kampania", "Facebook"), "91.201.1.3": ("kampania", "Microsoft Ads"),
            "91.201.1.4": ("wyszukiwarka", "Google"),
        })
        zrzut = "\n".join(baza.polaczenie.iterdump())
        for sekret in ("SEKRETNY", "gclid", "fbclid", "msclkid"):
            self.assertNotIn(sekret, zrzut)
        self.assertEqual(baza.polaczenie.execute("SELECT wejscie FROM wizyty WHERE ip = '91.201.1.1'").fetchone()[0], "/oferta")

    def test_agregat_zrodla_zlicza_kampanie_google_ads(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.1.1", uri="/?gclid=a"), *czlowiek(POCZATEK + 1, ip="91.201.1.2", uri="/?gbraid=b"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wiersze = {w["wartosc"]: w["wizyty"] for w in baza.polaczenie.execute("SELECT wartosc, wizyty FROM agregaty WHERE wymiar = 'zrodlo' AND ludzie = 1")}
        self.assertEqual(wiersze, {"kampania|Google Ads": 2})


class TestRuchuDoSprawdzenia(PodstawaOdwiedzin):
    def test_zestawienie_nie_wyklucza_a_liczy_wejscia_spoza_ue_bez_odsylacza_i_bez_powrotu(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               *czlowiek(t, ip="8.8.8.8"),
               *czlowiek(t + 1, ip="8.8.8.9", odsylacz="https://www.google.com/"),
               *czlowiek(t + 2, ip="91.201.1.1"),
               *czlowiek(t + 3, ip="8.8.8.7"), *czlowiek(t + 3 * 3600, ip="8.8.8.7", uri="/cennik"))
        baza = self.baza()
        self.zbieracz(baza, self.geo()).cykl()
        dzien = "2026-10-03"
        wiersze = {w["wartosc"]: w["wizyty"] for w in baza.polaczenie.execute("SELECT wartosc, wizyty FROM agregaty WHERE dzien = ? AND wymiar = 'podejrzany' AND ludzie = 1", (dzien,))}
        self.assertEqual(wiersze, {"US": 1})
        self.assertEqual(self.ludzie(baza), 5)

    def ludzie(self, baza) -> int:
        return baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty WHERE robot IS NULL AND odslon >= 1").fetchone()[0]


class TestPomiaruCzasu(PodstawaOdwiedzin):
    @staticmethod
    def pomiar(t: float, identyfikator: str, zdarzenie: str, czas_ms: int, ip: str = "91.201.1.1", status: int = 204, wersja: str = "1", **pola: Any) -> bytes:
        uri = f"/_o?v={wersja}&e={zdarzenie}&i={identyfikator}&s=%2F&r=&c={czas_ms}&p=40&w=1200&h=800"
        return linia(t, ip=ip, uri=uri, metoda="POST", status=status, typ="", **pola)

    def wizyty(self, baza) -> list[Any]:
        return baza.polaczenie.execute("SELECT * FROM wizyty ORDER BY id").fetchall()

    def agregat(self, baza) -> Any:
        return baza.polaczenie.execute(
            "SELECT wizyty, odslony, odbicia, czas_s, czas_n FROM agregaty WHERE dzien = ? AND wymiar = 'razem' AND ludzie = 1", (baza_modul.dzien_z_czasu(POCZATEK),),
        ).fetchone()

    def test_czas_wizyty_jednostronicowej_pochodzi_z_pomiaru(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik, linia(t), self.pomiar(t, "abc123", "w", 0), self.pomiar(t + 12, "abc123", "k", 12000), self.pomiar(t + 14, "abc123", "k", 14400))
        baza = self.baza()
        wynik = self.zbieracz(baza).cykl()
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["odslon"], wizyta["pomiar_ms"], wizyta["pomiar_n"], wizyta["zasoby"], wizyta["robot"]), (1, 14400, 1, 1, None))
        self.assertEqual((wynik.odslony, wynik.bledy), (1, 0))
        agregat = self.agregat(baza)
        self.assertEqual((agregat["wizyty"], agregat["odbicia"], agregat["czas_s"], agregat["czas_n"]), (1, 1, 14, 1))

    def test_czas_wielu_stron_to_suma_czasow_odslon(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik, linia(t), self.pomiar(t + 10, "aaa", "k", 10000), linia(t + 10, uri="/cennik"), self.pomiar(t + 40, "bbb", "k", 30000))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["odslon"], wizyta["pomiar_ms"], wizyta["pomiar_n"]), (2, 40000, 2))
        agregat = self.agregat(baza)
        self.assertEqual((agregat["czas_s"], agregat["czas_n"]), (40, 1))

    def test_bez_pomiaru_zostaje_liczenie_z_dziennika(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik, *czlowiek(t, ip="91.201.1.1"), linia(t + 100, ip="91.201.1.1", uri="/cennik"), *czlowiek(t + 5, ip="91.201.1.2"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        agregat = self.agregat(baza)
        self.assertEqual((agregat["wizyty"], agregat["czas_s"], agregat["czas_n"]), (2, 100, 1))

    def test_mieszane_wizyty_licza_sredni_czas_z_pomiaru_i_z_dziennika(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               linia(t, ip="91.201.1.1"), self.pomiar(t + 20, "aaa", "k", 20000, ip="91.201.1.1"),
               linia(t, ip="91.201.1.2"), linia(t + 60, ip="91.201.1.2", uri="/cennik"), *[linia(t + 61, ip="91.201.1.2", **CSS)])
        baza = self.baza()
        self.zbieracz(baza).cykl()
        agregat = self.agregat(baza)
        self.assertEqual((agregat["czas_s"], agregat["czas_n"]), (80, 2))

    def test_pomiar_z_czasem_dowodzi_wczytania_strony_a_samo_wejscie_nie(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), self.pomiar(POCZATEK + 1, "aaa", "w", 0))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.cykl()
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["zasoby"], wizyta["rodzaj_robota"], wizyta["pomiar_n"]), (0, "prawdopodobny automat", 0))
        dopisz(self.dziennik, self.pomiar(POCZATEK + 9, "aaa", "k", 8000))
        zbieracz.cykl()
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["zasoby"], wizyta["robot"], wizyta["pomiar_n"]), (1, None, 1))

    def test_lista_wizyt_i_karta_pokazuja_zmierzony_czas(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik, linia(t, ip="91.201.1.1"), self.pomiar(t + 14, "abc123", "k", 14400),
               linia(t, ip="91.201.1.2"), linia(t + 60, ip="91.201.1.2", uri="/cennik"), *[linia(t + 61, ip="91.201.1.2", **CSS)])
        baza = self.baza()
        self.zbieracz(baza).cykl()
        parametry = zapytania.normalizuj({"okres": "wlasny", "od": "2026-10-03", "do": "2026-10-03"}, self.zegar.teraz)
        wizyty = {w["ip"]: w for w in zapytania.wizyty(baza.polaczenie, parametry, "danaco-nexus")["wizyty"]}
        self.assertEqual((wizyty["91.201.1.1"]["czas_s"], wizyty["91.201.1.1"]["czas_zmierzony"]), (14, True))
        self.assertEqual((wizyty["91.201.1.2"]["czas_s"], wizyty["91.201.1.2"]["czas_zmierzony"]), (60, False))
        numer = int(wizyty["91.201.1.1"]["id"].split(":")[1])
        self.assertEqual(zapytania.wizyta(baza.polaczenie, numer, "danaco-nexus")["wizyta"]["czas_s"], 14)

    def test_samo_wejscie_bez_czasu_nie_wchodzi_do_sredniej(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), self.pomiar(POCZATEK, "aaa", "w", 0))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual((self.wizyty(baza)[0]["pomiar_n"], self.wizyty(baza)[0]["rodzaj_robota"]), (0, "prawdopodobny automat"))

    def test_pomiar_bez_wizyty_i_niepoprawny_sa_pomijane(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               self.pomiar(t, "aaa", "k", 5000, ip="91.201.9.9"),
               linia(t + 1, ip="91.201.1.1"),
               self.pomiar(t + 2, "bbb", "k", 5000, wersja="2"), self.pomiar(t + 3, "BB B", "k", 5000), self.pomiar(t + 4, "ccc", "k", 5000, status=404),
               linia(t + 5, ip="91.201.1.1", uri="/_o?v=1&e=k&i=ddd&c=-5", metoda="POST", status=204, typ=""),
               linia(t + 6, ip="91.201.1.1", uri="/_o?v=1&e=k&i=eee", metoda="POST", status=204, typ=""),
               self.pomiar(t + 7, "fff", "k", 5000, ip="91.201.1.1", agent=CHROME_TELEFON))
        baza = self.baza()
        wynik = self.zbieracz(baza).cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 1)
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["pomiar_n"], wizyta["pomiar_ms"], wizyta["zasoby"]), (0, 0, 0))
        self.assertEqual((wynik.odslony, wynik.bledy), (1, 0))

    def test_czas_dluzszy_niz_wizyta_z_przerwa_jest_odrzucany(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), linia(POCZATEK + 10, uri="/cennik"), self.pomiar(POCZATEK + 1500, "aaa", "k", 1_500_000), self.pomiar(POCZATEK + 1700, "bbb", "k", 1_700_000))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["pomiar_n"], wizyta["pomiar_ms"]), (1, 1_500_000))

    def test_wizyta_jednej_strony_ma_kilkuminutowy_limit_czasu_z_pomiaru(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), self.pomiar(POCZATEK + 250, "aaa", "k", 250_000), self.pomiar(POCZATEK + 290, "bbb", "k", 200_000),
               self.pomiar(POCZATEK + 1500, "aaa", "k", 1_500_000))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["pomiar_n"], wizyta["pomiar_ms"]), (1, 250_000))

    def test_wizyta_jednej_strony_nie_przyjmuje_pomiaru_po_limicie(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), self.pomiar(POCZATEK + 1700, "aaa", "k", 1_700_000))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual((self.wizyty(baza)[0]["pomiar_n"], self.wizyty(baza)[0]["zasoby"]), (0, 0))

    def test_pomiar_dluzszy_niz_czas_od_wejscia_na_strone_jest_pomijany(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), self.pomiar(POCZATEK + 100, "aaa", "k", 5_000_000))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual((self.wizyty(baza)[0]["pomiar_n"], self.wizyty(baza)[0]["zasoby"]), (0, 0))

    def test_pomiar_z_kolejnego_przebiegu_dolicza_sie_do_otwartej_wizyty(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.cykl()
        dopisz(self.dziennik, self.pomiar(POCZATEK + 30, "aaa", "k", 30000))
        zbieracz.cykl()
        self.assertEqual((self.wizyty(baza)[0]["pomiar_ms"], self.agregat(baza)["czas_s"]), (30000, 30))

    def test_pomiar_nie_tworzy_wizyt_ani_odslon_ani_bledow(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), *[self.pomiar(POCZATEK + i, "aaa", "k", i * 1000) for i in range(1, 5)])
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 1)
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM odslony").fetchone()[0], 1)
        self.assertEqual(self.wizyty(baza)[0]["bledow"], 0)

    def test_stara_baza_dostaje_kolumny_pomiaru(self) -> None:
        stara = self.baza("stara")
        stara.polaczenie.execute("ALTER TABLE wizyty DROP COLUMN pomiar_ms")
        stara.polaczenie.execute("ALTER TABLE wizyty DROP COLUMN pomiar_n")
        stara.polaczenie.commit()
        stara.zamknij()
        otwarta = self.baza("stara")
        kolumny = {k["name"] for k in otwarta.polaczenie.execute("PRAGMA table_info(wizyty)")}
        self.assertTrue({"pomiar_ms", "pomiar_n"} <= kolumny)


class TestCzyszczeniaPamieciIPlikuWal(PodstawaOdwiedzin):
    def test_skracanie_wal_ponawiane_w_kolejnych_cyklach_az_sie_uda(self) -> None:
        stare = POCZATEK - 100 * 86400
        dopisz(self.dziennik, *czlowiek(stare, ip="91.201.6.1"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        with mock.patch.object(zbieranie_modul, "skroc_wal", side_effect=[False, False, True]) as skroc:
            zbieracz.cykl()
            self.assertEqual(skroc.call_count, 1)
            zbieracz.cykl()
            self.assertEqual(skroc.call_count, 2)
            zbieracz.cykl()
            self.assertEqual(skroc.call_count, 3)
            zbieracz.cykl()
            zbieracz.cykl()
            self.assertEqual(skroc.call_count, 3)

    def test_skracanie_wal_nie_rusza_bazy_gdy_nic_nie_usunieto(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.6.1"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        with mock.patch.object(zbieranie_modul, "skroc_wal", return_value=True) as skroc:
            zbieracz.cykl()
            zbieracz.cykl()
            zbieracz.cykl()
        # Jedno skrócenie wynika z odbudowy bazy przy pierwszym uruchomieniu nowej wersji; kolejne przebiegi nic nie usuwają.
        self.assertEqual(skroc.call_count, 1)

    def test_skroc_wal_zglasza_zajeta_baze(self) -> None:
        baza = self.baza()
        baza.polaczenie.execute("INSERT INTO meta (klucz, wartosc) VALUES ('x', 'y')")
        baza.polaczenie.commit()
        self.assertTrue(baza_modul.skroc_wal(baza.polaczenie))
        with baza.odczyt() as czytnik:
            czytnik.execute("BEGIN")
            czytnik.execute("SELECT * FROM meta").fetchall()
            baza.polaczenie.execute("INSERT INTO meta (klucz, wartosc) VALUES ('z', 'w')")
            baza.polaczenie.commit()
            self.assertFalse(baza_modul.skroc_wal(baza.polaczenie))
        self.assertTrue(baza_modul.skroc_wal(baza.polaczenie))

    def test_pamiec_agentow_jest_czyszczona_po_usunieciu_starych_wizyt(self) -> None:
        stare = POCZATEK - 100 * 86400
        dopisz(self.dziennik, *czlowiek(stare, ip="91.201.6.1", agent=CHROME_TELEFON))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM agenci").fetchone()[0], 0)
        self.assertEqual(zbieracz._agenci, {})
        dopisz(self.dziennik, *czlowiek(POCZATEK + 86400 * 5, ip="91.201.6.2", agent=CHROME_TELEFON))
        zbieracz.cykl()
        wiersze = baza.polaczenie.execute("SELECT w.id FROM wizyty w JOIN agenci a ON a.id = w.agent_id").fetchall()
        self.assertEqual(len(wiersze), 1)
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 1)

    def test_zwolnione_strony_sa_odzyskiwane_w_calosci(self) -> None:
        baza = self.baza()
        polaczenie = baza.polaczenie
        stare = POCZATEK - 100 * 86400
        for i in range(1, 400):
            polaczenie.execute(
                "INSERT INTO wizyty (id, witryna, poczatek, koniec, ip, agent_id) VALUES (?, 'example.pl', ?, ?, '91.201.1.1', 1)", (i, stare + i, stare + i),
            )
        polaczenie.executemany("INSERT INTO odslony (wizyta_id, t, sciezka, status, blad) VALUES (?, ?, ?, 200, 0)", [(i, stare + i, "/" + "x" * 800) for i in range(1, 400)])
        polaczenie.execute("INSERT INTO agenci (id, tekst, urzadzenie, system, przegladarka) VALUES (1, 'x', 'komputer', 'Linux', 'Firefox')")
        polaczenie.commit()
        baza_modul.usun_stare_wizyty(polaczenie, self.zegar.teraz, 90)
        self.assertEqual(polaczenie.execute("PRAGMA freelist_count").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
