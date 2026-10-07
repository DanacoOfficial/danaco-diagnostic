import json
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import agenci
from danaco_diagnostic import odwiedziny_baza as baza_modul
from danaco_diagnostic import odwiedziny_zapytania as zapytania
from danaco_diagnostic import odwiedziny_zbieranie as zbieranie_modul
from danaco_diagnostic.odwiedziny_klasyfikacja import SiecWlasna, adresy_logowania_wlasciciela, ustal_robota
from danaco_diagnostic.ustawienia import ADRESY_WEWNETRZNE_DOMYSLNE

from .odwiedziny_pomoc import CHROME_TELEFON, GOOGLEBOT, POCZATEK, PodstawaOdwiedzin, czlowiek, dopisz, linia

WLASNA = SiecWlasna.z_ustawien(ADRESY_WEWNETRZNE_DOMYSLNE)
CSS = {"uri": "/styl.css", "typ": "text/css"}


def ruch(**pola: Any):
    argumenty: dict[str, Any] = {
        "ip": "91.201.1.1", "asn": None, "odslon": 1, "zasoby": True, "skaner": False, "robot_agenta": None, "wlasna": WLASNA, "adresy_wlasciciela": frozenset(),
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
        self.assertIsNone(ruch(odslon=3, zasoby=False))
        self.assertIsNone(ruch(odslon=0, zasoby=False))

    def test_przegladarka_bez_zasobow_z_jedna_odslona_to_prawdopodobny_automat(self) -> None:
        oczekiwane = (agenci.NAZWA_PRAWDOPODOBNY_AUTOMAT, agenci.RODZAJ_PRAWDOPODOBNY_AUTOMAT)
        self.assertEqual(ruch(zasoby=False), oczekiwane)
        self.assertIsNone(ruch(zasoby=True))
        self.assertIsNone(ruch(zasoby=False, odslon=2))

    def test_centrum_danych_wedlug_numeru_sieci(self) -> None:
        self.assertEqual(ruch(asn=20473, zasoby=False)[1], agenci.RODZAJ_CENTRUM_DANYCH)
        self.assertEqual(ruch(asn=20473, zasoby=True)[1], agenci.RODZAJ_MOZLIWY_CZLOWIEK_VPN)
        self.assertEqual(ruch(asn=43515, zasoby=False, odslon=5)[1], agenci.RODZAJ_CENTRUM_DANYCH)

    def test_ruch_wlasny_wygrywa_ze_wszystkim(self) -> None:
        wlasny = (agenci.NAZWA_RUCH_WEWNETRZNY, agenci.RODZAJ_RUCH_WEWNETRZNY)
        self.assertEqual(ruch(ip="10.77.0.5"), wlasny)
        self.assertEqual(ruch(ip="5.39.69.152", asn=16276, zasoby=False, odslon=0), wlasny)
        self.assertEqual(ruch(ip="127.0.0.1", robot_agenta=("Googlebot", agenci.RODZAJ_WYSZUKIWARKA), skaner=True), wlasny)
        self.assertEqual(ruch(ip="91.201.1.1", adresy_wlasciciela=frozenset({"91.201.1.1"})), wlasny)
        self.assertEqual(ruch(ip="2001:41d0:303:c25:0:0:0:9"), wlasny)

    def test_robot_z_naglowka_i_skaner(self) -> None:
        robot = ("Googlebot", agenci.RODZAJ_WYSZUKIWARKA)
        self.assertEqual(ruch(robot_agenta=robot, asn=20473), robot)
        self.assertEqual(ruch(skaner=True)[1], agenci.RODZAJ_SKANER)
        self.assertEqual(ruch(skaner=True, robot_agenta=robot), robot)
        self.assertEqual(ruch(skaner=True, robot_agenta=("Inny robot", agenci.RODZAJ_INNY))[1], agenci.RODZAJ_SKANER)


class TestAdresowLogowania(PodstawaOdwiedzin):
    def zapisz(self, *wpisy: dict[str, Any], plik: str = "akcje-2026-10.jsonl") -> Path:
        katalog = self.katalog / "logs"
        katalog.mkdir(exist_ok=True)
        (katalog / plik).write_text("".join(json.dumps(w) + "\n" for w in wpisy) + "to nie json\n", encoding="utf-8")
        return katalog

    def test_tylko_udane_logowania_z_ostatnich_dni(self) -> None:
        katalog = self.zapisz(
            {"czas": "2026-10-10T10:00:00Z", "zdarzenie": "logowanie", "zrodlo": "178.43.1.1", "wynik": "ok"},
            {"czas": "2026-10-10T10:00:00Z", "zdarzenie": "logowanie", "zrodlo": "178.43.1.2", "wynik": "haslo-ok"},
            {"czas": "2026-10-10T10:00:00Z", "zdarzenie": "logowanie", "zrodlo": "91.201.9.9", "wynik": "odmowa:zle-haslo"},
            {"czas": "2026-10-10T10:00:00Z", "zdarzenie": "wykonanie", "zrodlo": "91.201.9.8", "wynik": "ok"},
            {"czas": "2026-08-01T10:00:00Z", "zdarzenie": "logowanie", "zrodlo": "91.201.9.7", "wynik": "ok"},
            {"czas": "wczoraj", "zdarzenie": "logowanie", "zrodlo": "91.201.9.6", "wynik": "ok"},
            {"czas": "2026-10-10T10:00:00Z", "zdarzenie": "logowanie", "zrodlo": "nie-adres", "wynik": "ok"},
        )
        self.assertEqual(adresy_logowania_wlasciciela(katalog, self.zegar.teraz), frozenset({"178.43.1.1", "178.43.1.2"}))

    def test_brak_katalogu_i_pustego_katalogu(self) -> None:
        self.assertEqual(adresy_logowania_wlasciciela(None, self.zegar.teraz), frozenset())
        self.assertEqual(adresy_logowania_wlasciciela(self.katalog / "brak", self.zegar.teraz), frozenset())
        (self.katalog / "pusty").mkdir()
        self.assertEqual(adresy_logowania_wlasciciela(self.katalog / "pusty", self.zegar.teraz), frozenset())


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
               linia(t + 2, ip="91.201.1.3"), linia(t + 3, ip="91.201.1.3", uri="/cennik"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyty = {w["ip"]: w for w in self.wizyty(baza)}
        self.assertEqual((wizyty["91.201.1.1"]["robot"], wizyty["91.201.1.1"]["rodzaj_robota"]), ("Przeglądarka bez pobranych zasobów strony", "prawdopodobny automat"))
        self.assertIsNone(wizyty["91.201.1.2"]["robot"])
        self.assertIsNone(wizyty["91.201.1.3"]["robot"])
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
            "45.32.1.2": "możliwy człowiek przez VPN", "91.201.1.1": None,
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
        logi = self.katalog / "logs"
        logi.mkdir()
        zbieracz = self.zbieracz(baza, katalog_logow=logi)
        zbieracz.cykl()
        self.assertEqual(self.ludzie_dnia(baza), 2)
        (logi / "akcje-2026-10.jsonl").write_text(
            json.dumps({"czas": "2026-10-12T08:00:00Z", "zdarzenie": "logowanie", "zrodlo": "178.43.1.1", "wynik": "ok"}) + "\n", encoding="utf-8")
        dopisz(self.dziennik, *czlowiek(POCZATEK + 100, ip="178.43.1.1", uri="/cennik"))
        zbieracz.cykl()
        wizyty = {w["ip"]: w["rodzaj_robota"] for w in self.wizyty(baza)}
        self.assertEqual(wizyty, {"178.43.1.1": "ruch wewnętrzny", "91.201.1.1": None})
        self.assertEqual(self.ludzie_dnia(baza), 1)

    def test_pomijanie_adresow_logowania_mozna_wylaczyc(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="178.43.1.1"))
        logi = self.katalog / "logs"
        logi.mkdir()
        (logi / "akcje-2026-10.jsonl").write_text(
            json.dumps({"czas": "2026-10-12T08:00:00Z", "zdarzenie": "logowanie", "zrodlo": "178.43.1.1", "wynik": "ok"}) + "\n", encoding="utf-8")
        baza = self.baza()
        self.zbieracz(baza, katalog_logow=logi, pomijaj_adresy_logowania=False).cykl()
        self.assertEqual(self.ludzie_dnia(baza), 1)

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

    def test_pomiar_dowodzi_wczytania_strony_i_zdejmuje_oznaczenie_automatu(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), self.pomiar(POCZATEK + 1, "aaa", "w", 0))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["zasoby"], wizyta["robot"], wizyta["pomiar_n"]), (1, None, 0))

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
        self.assertEqual(self.agregat(baza)["czas_n"], 0)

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

    def test_zbyt_dlugi_czas_odslony_jest_ograniczony(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), self.pomiar(POCZATEK + 10000, "aaa", "k", 9_000_000))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        self.assertEqual(self.wizyty(baza)[0]["pomiar_ms"], zbieranie_modul.MAKS_CZAS_ODSLONY_MS)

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
        with mock.patch.object(zbieranie_modul, "skroc_wal", return_value=True) as skroc:
            self.zbieracz(baza).cykl()
        skroc.assert_not_called()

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
