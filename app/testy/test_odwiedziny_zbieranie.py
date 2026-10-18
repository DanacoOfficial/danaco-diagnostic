import dataclasses
import threading
import time
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import odwiedziny as odwiedziny_modul
from danaco_diagnostic import odwiedziny_baza as baza_modul
from danaco_diagnostic import odwiedziny_zbieranie as zbieranie_modul
from danaco_diagnostic.odwiedziny_domeny import GRUPA_TESTOWE, GRUPA_USLUGI, GRUPA_WITRYNY, grupa_witryny
from danaco_diagnostic.odwiedziny_zbieranie import czy_dokument, czy_zasob_strony, sciezka_zadania
from danaco_diagnostic.odwiedziny import Odwiedziny
from danaco_diagnostic.ustawienia import Odwiedziny as UstawieniaOdwiedzin

from .podstawa import ustawienia_probne
from .odwiedziny_pomoc import CHROME_TELEFON, GOOGLEBOT, POCZATEK, PodstawaOdwiedzin, czlowiek, dopisz, linia, spakuj


class TestKlasyfikacji(unittest.TestCase):
    def test_dokument_po_typie_odpowiedzi_a_bez_typu_po_sciezce(self) -> None:
        self.assertTrue(czy_dokument("/x", "text/html; charset=utf-8"))
        self.assertFalse(czy_dokument("/x.png", "image/png"))
        self.assertFalse(czy_dokument("/api/a", "application/json"))
        self.assertTrue(czy_dokument("/strona", ""))
        self.assertTrue(czy_dokument("/", ""))
        self.assertFalse(czy_dokument("/_next/static/a.js", ""))
        self.assertFalse(czy_dokument("/styl.css", ""))
        self.assertFalse(czy_dokument("/api/stan", ""))

    def test_zasob_strony_to_css_i_js_po_typie_odpowiedzi_a_bez_typu_po_rozszerzeniu(self) -> None:
        for sciezka, typ in (("/styl.css", "text/css"), ("/a.js", "text/javascript; charset=utf-8"), ("/a.js", "application/javascript"),
                             ("/_next/static/x.js", ""), ("/styl.css", ""), ("/modul.MJS", "")):
            with self.subTest(sciezka=sciezka, typ=typ):
                self.assertTrue(czy_zasob_strony(sciezka, typ))
        for sciezka, typ in (("/logo.png", "image/png"), ("/", "text/html; charset=utf-8"), ("/api/x", "application/json"), ("/strona", ""),
                             ("/styl.css", "image/png"), ("/js/", "")):
            with self.subTest(sciezka=sciezka, typ=typ):
                self.assertFalse(czy_zasob_strony(sciezka, typ))

    def test_sciezka_bez_zapytania_i_z_dekodowaniem(self) -> None:
        self.assertEqual(sciezka_zadania("/instytucje/%C5%82%C3%B3d%C5%BA?a=1#x"), "/instytucje/łódź")
        self.assertEqual(sciezka_zadania("?a=1"), "/")
        self.assertEqual(len(sciezka_zadania("/" + "slowo-" * 200)), 300)

    def test_identyfikatory_w_sciezce_sa_maskowane(self) -> None:
        przypadki = {
            "/wynik/3f2504e0-4f89-11d3-9a0c-0305e82c3301": "/wynik/:id",
            "/dostep/0123456789abcdef0123": "/dostep/:id",
            "/s/Ab3dE5gH7jK9mN1pQ3": "/s/:id",
            "/t/AbCdEfGhIjKlMnOpQrSt1-": "/t/:id",
            "/instytucje/jednostka/1534": "/instytucje/jednostka/1534",
            "/cennik-i-zastosowania-programu": "/cennik-i-zastosowania-programu",
            "/abcdefghijklmnopqrstuvwxyz": "/abcdefghijklmnopqrstuvwxyz",
            "/a/deadbeef": "/a/deadbeef",
            "/odbierz?token=sekret&utm_source=x": "/odbierz",
            "/a/3f2504e0-4f89-11d3-9a0c-0305e82c3301/b/0123456789abcdef0123?x=1": "/a/:id/b/:id",
            "/wypisz/jan.kowalski%40example.pl": "/wypisz/:id",
            "/potwierdz/eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U": "/potwierdz/:id",
            "/blog/wersja-2.0.1": "/blog/wersja-2.0.1",
            "/kontakt@firma": "/kontakt@firma",
            "/api/strony/sklep-i-katalog-produktow/podglad/1790767275.5x7Ze3Fyoe18jlgS-DBEGhhywhT8V5o0/": "/api/strony/sklep-i-katalog-produktow/podglad/:id/",
            "/chmura/remote.php/dav/files/nexus-a4452b3a6781469f96353df116f0e333/": "/chmura/remote.php/dav/files/:id/",
            "/pliki/zestaw-A4452B3A6781469F/podglad": "/pliki/:id/podglad",
            "/sklep-i-katalog-produktow/": "/sklep-i-katalog-produktow/",
            "/aktualnosci/jak-wybrac-program-do-ksiegowosci-2026-roku": "/aktualnosci/jak-wybrac-program-do-ksiegowosci-2026-roku",
            "/Nowe-Zasady-2026-dla-Klientow-i-Partnerow": "/Nowe-Zasady-2026-dla-Klientow-i-Partnerow",
            "/wersja-2-0-1-dla-klientow-nowych": "/wersja-2-0-1-dla-klientow-nowych",
        }
        for wejscie, oczekiwane in przypadki.items():
            self.assertEqual(sciezka_zadania(wejscie), oczekiwane, wejscie)

    def test_strona_glowna_i_index_html_to_jedna_pozycja(self) -> None:
        przypadki = {
            "/index.html": "/", "/index.htm": "/", "/INDEX.HTML": "/", "/blog/index.html": "/blog/", "/": "/", "/blog/": "/blog/",
            "/index.html?utm_source=x": "/", "/regulamin.html": "/regulamin.html", "/index.php": "/index.php",
        }
        for wejscie, oczekiwane in przypadki.items():
            self.assertEqual(sciezka_zadania(wejscie), oczekiwane, wejscie)

    def test_grupy_witryn(self) -> None:
        ust = UstawieniaOdwiedzin(witryny=("example.pl", "www.example.pl"))
        self.assertEqual(grupa_witryny("example.pl", "produkcja", ust), GRUPA_WITRYNY)
        self.assertEqual(grupa_witryny("panel.example.pl", "produkcja", ust), GRUPA_USLUGI)
        self.assertEqual(grupa_witryny("test.example.pl", "produkcja", ust), GRUPA_TESTOWE)
        self.assertEqual(grupa_witryny("test-app.example.pl", None, ust), GRUPA_TESTOWE)
        self.assertEqual(grupa_witryny("www.test.example.pl", None, ust), GRUPA_TESTOWE)
        self.assertEqual(grupa_witryny("example.pl", "staging", ust), GRUPA_TESTOWE)
        self.assertEqual(grupa_witryny("app.example.pl", "test", ust), GRUPA_TESTOWE)


class TestWizyt(PodstawaOdwiedzin):
    def wizyty(self, baza, gdzie: str = "1=1") -> list[Any]:
        return baza.polaczenie.execute(f"SELECT * FROM wizyty WHERE {gdzie} ORDER BY id").fetchall()

    def test_wizyta_laczy_zadania_z_przerwami_krotszymi_niz_30_minut(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               linia(t, uri="/"), linia(t + 1, uri="/logo.png", typ="image/png"), linia(t + 60, uri="/cennik"), linia(t + 60 + 29 * 60, uri="/kontakt"),
               linia(t + 60 + 29 * 60 + 31 * 60, uri="/"))
        baza = self.baza()
        wynik = self.zbieracz(baza).cykl()
        wizyty = self.wizyty(baza)
        self.assertEqual((wynik.wiersze, wynik.odslony, wynik.nowe_wizyty), (5, 4, 2))
        self.assertEqual(len(wizyty), 2)
        pierwsza, druga = wizyty
        self.assertEqual((pierwsza["odslon"], pierwsza["wejscie"], pierwsza["wyjscie"], pierwsza["poczatek"], pierwsza["koniec"]), (3, "/", "/kontakt", t, t + 60 + 29 * 60))
        self.assertEqual(pierwsza["ostatnia_odslona"] - pierwsza["pierwsza_odslona"], 60 + 29 * 60)
        self.assertEqual((druga["odslon"], druga["wejscie"]), (1, "/"))
        sciezki = [w["sciezka"] for w in baza.polaczenie.execute("SELECT sciezka FROM odslony WHERE wizyta_id = ? ORDER BY t", (pierwsza["id"],))]
        self.assertEqual(sciezki, ["/", "/cennik", "/kontakt"])

    def test_blad_w_trakcie_porcji_nie_zostawia_czesciowych_wizyt(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik, linia(t, ip="91.201.1.1"), linia(t + 5, ip="91.201.1.2"), linia(t + 10, ip="91.201.1.3"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        prawdziwe = zbieranie_modul.modul_agentow.rozpoznaj
        wywolania = []

        def z_bledem(tekst: str) -> Any:
            wywolania.append(tekst)
            if len(wywolania) == 3:
                raise OSError("dysk niedostępny")
            return prawdziwe(tekst)

        with mock.patch.object(zbieranie_modul.modul_agentow, "rozpoznaj", side_effect=z_bledem), self.assertRaises(OSError):
            zbieracz.cykl()
        self.assertEqual(self.wizyty(baza), [])
        zbieracz.cykl()
        self.assertEqual([(w["ip"], w["odslon"]) for w in self.wizyty(baza)], [("91.201.1.1", 1), ("91.201.1.2", 1), ("91.201.1.3", 1)])

    def test_rozne_adresy_i_przegladarki_to_rozne_wizyty(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik, linia(t, ip="91.201.1.1"), linia(t + 1, ip="91.201.1.2"), linia(t + 2, ip="91.201.1.1", agent=CHROME_TELEFON), linia(t + 3, ip="91.201.1.1"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyty = self.wizyty(baza)
        self.assertEqual(sorted((w["ip"], w["odslon"]) for w in wizyty), [("91.201.1.1", 1), ("91.201.1.1", 2), ("91.201.1.2", 1)])

    def test_zasoby_api_i_pomiar_nie_sa_odslonami(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               linia(t, uri="/"), linia(t + 1, uri="/a.js", typ="text/javascript"), linia(t + 2, uri="/api/x", typ="application/json"),
               linia(t + 3, uri="/formularz", metoda="POST"), linia(t + 4, uri="/_o?t=12&p=/", typ=""), linia(t + 5, uri="/_o", status=404, typ=""),
               linia(t + 6, uri="/", status=304, typ=""), linia(t + 7, uri="/_next/static/x.js", status=304, typ=""), linia(t + 8, uri="/", metoda="HEAD"),
               linia(t + 9, uri="/przekierowanie", status=301, typ=""))
        baza = self.baza()
        wynik = self.zbieracz(baza).cykl()
        self.assertEqual((wynik.odslony, wynik.bledy), (2, 0))
        self.assertEqual(self.wizyty(baza)[0]["odslon"], 2)

    def test_bledy_liczone_osobno_a_404_ma_liste(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               *czlowiek(t, uri="/"), linia(t + 1, uri="/nie-ma", status=404, typ=""), linia(t + 2, uri="/nie-ma", status=404, typ=""),
               linia(t + 3, uri="/blad", status=500), linia(t + 4, uri="/ikona.png", status=404, typ="image/png"))
        baza = self.baza()
        wynik = self.zbieracz(baza).cykl()
        self.assertEqual((wynik.odslony, wynik.bledy), (1, 4))
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["odslon"], wizyta["bledow"]), (1, 4))
        dzien = baza_modul.dzien_z_czasu(t)
        wiersze = baza.polaczenie.execute("SELECT wartosc, odslony FROM agregaty WHERE dzien = ? AND wymiar = 'blad404' ORDER BY odslony DESC, wartosc", (dzien,)).fetchall()
        self.assertEqual([(w["wartosc"], w["odslony"]) for w in wiersze], [("/nie-ma", 2), ("/ikona.png", 1)])
        statusy = {w["wartosc"]: w["odslony"] for w in baza.polaczenie.execute("SELECT wartosc, odslony FROM agregaty WHERE dzien = ? AND wymiar = 'blad_status'", (dzien,))}
        self.assertEqual(statusy, {"404": 3, "500": 1})
        razem = baza.polaczenie.execute("SELECT wizyty, odslony, bledy FROM agregaty WHERE dzien = ? AND wymiar = 'razem' AND ludzie = 1", (dzien,)).fetchone()
        self.assertEqual(tuple(razem), (1, 1, 4))

    def test_zrodlo_jezyk_i_urzadzenie(self) -> None:
        dopisz(self.dziennik,
               linia(POCZATEK, ip="91.201.1.1", odsylacz="https://www.google.pl/", jezyk="pl-PL"),
               linia(POCZATEK + 1, ip="91.201.1.2", uri="/?utm_source=biuletyn", agent=CHROME_TELEFON, jezyk="en-US"),
               linia(POCZATEK + 2, ip="91.201.1.3", odsylacz="https://example.pl/inna"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyty = {w["ip"]: w for w in self.wizyty(baza)}
        self.assertEqual((wizyty["91.201.1.1"]["zrodlo_typ"], wizyty["91.201.1.1"]["zrodlo"], wizyty["91.201.1.1"]["jezyk"]), ("wyszukiwarka", "Google", "pl"))
        self.assertEqual((wizyty["91.201.1.2"]["zrodlo_typ"], wizyty["91.201.1.2"]["zrodlo"], wizyty["91.201.1.2"]["jezyk"]), ("kampania", "biuletyn", "en"))
        self.assertEqual(wizyty["91.201.1.3"]["zrodlo_typ"], "bezpośrednio")
        urzadzenia = {r["tekst"]: r["urzadzenie"] for r in baza.polaczenie.execute("SELECT tekst, urzadzenie FROM agenci")}
        self.assertEqual(urzadzenia[CHROME_TELEFON], "telefon")

    def test_lokalizacja_i_firma_oraz_automat_z_centrum_danych(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.1.1"), linia(POCZATEK + 1, ip="5.39.1.1"), linia(POCZATEK + 2, ip="203.0.113.9"))
        baza = self.baza()
        self.zbieracz(baza, self.geo()).cykl()
        wizyty = {w["ip"]: w for w in self.wizyty(baza)}
        warszawa = wizyty["91.201.1.1"]
        self.assertEqual((warszawa["kraj"], warszawa["miasto"], warszawa["asn"], warszawa["firma"], warszawa["robot"], warszawa["geo"]), ("PL", "Warsaw", 5617, "Orange Polska Spolka Akcyjna", None, 1))
        ovh = wizyty["5.39.1.1"]
        self.assertEqual((ovh["kraj"], ovh["robot"], ovh["rodzaj_robota"]), ("FR", "Automat z centrum danych", "centrum danych"))
        self.assertEqual((wizyty["203.0.113.9"]["kraj"], wizyty["203.0.113.9"]["geo"]), ("", 1))

    def test_wizyty_sprzed_pobrania_bazy_lokalizacji_sa_uzupelniane(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.1.1"), linia(POCZATEK + 1, ip="5.39.1.1"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza, self.geo("brak-geo", zapisz=False))
        zbieracz.cykl()
        self.assertEqual([w["geo"] for w in self.wizyty(baza)], [0, 0])
        zapisane = self.geo("geo-prawdziwe")
        zbieracz.geolokalizacja = zapisane
        dzien = baza_modul.dzien_z_czasu(POCZATEK)
        przed = {w["wartosc"] for w in baza.polaczenie.execute("SELECT wartosc FROM agregaty WHERE dzien = ? AND wymiar = 'kraj' AND ludzie = 1", (dzien,))}
        self.assertEqual(przed, {"?"})
        zbieracz.cykl()
        wizyty = {w["ip"]: w for w in self.wizyty(baza)}
        self.assertEqual((wizyty["91.201.1.1"]["kraj"], wizyty["91.201.1.1"]["miasto"], wizyty["91.201.1.1"]["geo"]), ("PL", "Warsaw", 1))
        self.assertEqual(wizyty["5.39.1.1"]["robot"], "Automat z centrum danych")
        kraje = {w["wartosc"] for w in baza.polaczenie.execute("SELECT wartosc FROM agregaty WHERE dzien = ? AND wymiar = 'kraj' AND ludzie = 1", (dzien,))}
        self.assertEqual(kraje, {"PL"})

    def rodzaje_robotow_dnia(self, baza: Any) -> dict[str, int]:
        dzien = baza_modul.dzien_z_czasu(POCZATEK)
        wiersze = baza.polaczenie.execute("SELECT wartosc, wizyty FROM agregaty WHERE dzien = ? AND wymiar = 'rodzaj_robota' AND ludzie = 0", (dzien,))
        return {w["wartosc"]: w["wizyty"] for w in wiersze}

    def test_przegladarka_z_centrum_danych_z_plikami_strony_to_automat_z_chmury_z_przegladarka(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               linia(t, ip="5.39.1.1"), linia(t + 1, ip="5.39.1.1", uri="/styl.css", typ="text/css"), linia(t + 2, ip="5.39.1.1", uri="/_next/static/a.js", status=304, typ=""),
               linia(t + 3, ip="5.39.1.2"),
               linia(t + 4, ip="91.201.1.1"), linia(t + 5, ip="91.201.1.1", uri="/styl.css", typ="text/css"),
               linia(t + 6, ip="5.39.1.3", uri="/styl.css", typ="text/css"))
        baza = self.baza()
        wynik = self.zbieracz(baza, self.geo()).cykl()
        wizyty = {w["ip"]: w for w in self.wizyty(baza)}
        self.assertEqual(sorted(wizyty), ["5.39.1.1", "5.39.1.2", "91.201.1.1"])
        self.assertEqual((wynik.odslony, wynik.nowe_wizyty), (3, 3))
        vpn = wizyty["5.39.1.1"]
        self.assertEqual((vpn["robot"], vpn["rodzaj_robota"], vpn["zasoby"], vpn["odslon"]), ("Automat z chmury z przeglądarką", "automat z chmury z przeglądarką", 1, 1))
        automat = wizyty["5.39.1.2"]
        self.assertEqual((automat["robot"], automat["rodzaj_robota"], automat["zasoby"]), ("Automat z centrum danych", "centrum danych", 0))
        czlowiek = wizyty["91.201.1.1"]
        self.assertEqual((czlowiek["robot"], czlowiek["rodzaj_robota"]), (None, None))
        self.assertEqual(self.rodzaje_robotow_dnia(baza), {"centrum danych": 1, "automat z chmury z przeglądarką": 1})

    def test_pliki_strony_pobrane_w_kolejnym_przebiegu_poprawiaja_rodzaj_otwartej_wizyty(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, ip="5.39.1.1"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza, self.geo())
        zbieracz.cykl()
        self.assertEqual(self.wizyty(baza)[0]["rodzaj_robota"], "centrum danych")
        self.assertEqual(self.rodzaje_robotow_dnia(baza), {"centrum danych": 1})
        dopisz(self.dziennik, linia(POCZATEK + 2, ip="5.39.1.1", uri="/styl.css", typ="text/css"))
        zbieracz.cykl()
        wizyty = self.wizyty(baza)
        self.assertEqual((len(wizyty), wizyty[0]["rodzaj_robota"], wizyty[0]["zasoby"], wizyty[0]["koniec"]), (1, "automat z chmury z przeglądarką", 1, POCZATEK))
        self.assertEqual(self.rodzaje_robotow_dnia(baza), {"automat z chmury z przeglądarką": 1})

    def test_pliki_strony_innej_przegladarki_lub_po_przerwie_nie_zmieniaja_wizyty(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               linia(t, ip="5.39.1.1"), linia(t + 1, ip="5.39.1.1", uri="/styl.css", typ="text/css", agent=CHROME_TELEFON),
               linia(t + 3 * 3600, ip="5.39.1.1", uri="/styl.css", typ="text/css"), linia(t + 4, ip="5.39.1.1", uri="/styl.css", status=404, typ="text/css"))
        baza = self.baza()
        self.zbieracz(baza, self.geo()).cykl()
        wizyty = self.wizyty(baza)
        self.assertEqual(len(wizyty), 1)
        # Plik z błędem 404 jest błędem wizyty, a nie pobraniem pliku strony.
        self.assertEqual((wizyty[0]["rodzaj_robota"], wizyty[0]["zasoby"], wizyty[0]["bledow"]), ("centrum danych", 0, 1))

    def test_pliki_strony_pobrane_przed_baza_lokalizacji_sa_uwzglednione_przy_uzupelnianiu(self) -> None:
        t = POCZATEK
        dopisz(self.dziennik,
               linia(t, ip="5.39.1.1"), linia(t + 1, ip="5.39.1.1", uri="/styl.css", typ="text/css"), linia(t + 2, ip="5.39.1.2"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza, self.geo("brak-geo", zapisz=False))
        zbieracz.cykl()
        wizyty = {w["ip"]: w for w in self.wizyty(baza)}
        self.assertEqual((wizyty["5.39.1.1"]["geo"], wizyty["5.39.1.1"]["robot"]), (0, None))
        self.assertEqual((wizyty["5.39.1.2"]["geo"], wizyty["5.39.1.2"]["rodzaj_robota"]), (0, "prawdopodobny automat"))
        self.assertEqual((wizyty["5.39.1.1"]["zasoby"], wizyty["5.39.1.2"]["zasoby"]), (1, 0))
        zbieracz.geolokalizacja = self.geo("geo-prawdziwe")
        zbieracz.cykl()
        wizyty = {w["ip"]: w for w in self.wizyty(baza)}
        self.assertEqual(wizyty["5.39.1.1"]["rodzaj_robota"], "automat z chmury z przeglądarką")
        self.assertEqual(wizyty["5.39.1.2"]["rodzaj_robota"], "centrum danych")
        self.assertEqual(self.rodzaje_robotow_dnia(baza), {"centrum danych": 1, "automat z chmury z przeglądarką": 1})

    def test_skaner_z_naglowkiem_przegladarki_jest_robotem(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, ip="198.51.100.7", uri="/wp-login.php", status=404, typ=""), linia(POCZATEK + 1, ip="198.51.100.7", uri="/.env", status=404, typ=""),
               linia(POCZATEK + 2, ip="91.201.1.1", uri="/zepsuty-link", status=404, typ=""))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyty = {w["ip"]: w for w in self.wizyty(baza)}
        self.assertEqual((wizyty["198.51.100.7"]["robot"], wizyty["198.51.100.7"]["rodzaj_robota"], wizyty["198.51.100.7"]["skaner"]), ("Skaner podatności", "skaner", 1))
        self.assertIsNone(wizyty["91.201.1.1"]["robot"])

    def test_skaner_bez_naglowka_przegladarki_ma_rodzaj_skaner(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, ip="198.51.100.8", uri="/.git/config", status=404, typ="", agent="xfa1"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["robot"], wizyta["rodzaj_robota"]), ("Skaner podatności", "skaner"))

    def test_witryna_spoza_konfiguracji_jest_pomijana_a_grupy_zapisane(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, host="example.pl"), linia(POCZATEK + 1, host="obcy.pl"), linia(POCZATEK + 2, host="panel.example.pl"), linia(POCZATEK + 3, host="test.example.pl"))
        baza = self.baza()
        wynik = self.zbieracz(baza).cykl()
        self.assertEqual((wynik.wpisy, wynik.pominiete_hosty), (3, 1))
        grupy = {w["host"]: (w["grupa"], w["pierwszy"] is not None) for w in baza.polaczenie.execute("SELECT host, grupa, pierwszy FROM witryny")}
        self.assertEqual(grupy, {"example.pl": ("witryny", True), "www.example.pl": ("witryny", False), "panel.example.pl": ("uslugi", True), "test.example.pl": ("testowe", True)})

    def test_bez_konfiguracji_caddy_przyjmuje_wszystkie_witryny(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, host="dowolny.pl"))
        baza = self.baza()
        wynik = self.zbieracz(baza, konfiguracje_caddy=(self.katalog / "brak",)).cykl()
        self.assertEqual(wynik.wpisy, 1)

    def test_agregaty_dnia(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.1.1", uri="/"), linia(POCZATEK + 100, ip="91.201.1.1", uri="/cennik"), *czlowiek(POCZATEK + 5, ip="91.201.1.2", uri="/"),
               linia(POCZATEK + 6, ip="66.249.66.1", agent=GOOGLEBOT, uri="/"))
        baza = self.baza()
        self.zbieracz(baza, self.geo()).cykl()
        dzien = baza_modul.dzien_z_czasu(POCZATEK)
        ludzie = baza.polaczenie.execute("SELECT wizyty, odslony, goscie, odbicia, czas_s, czas_n FROM agregaty WHERE dzien = ? AND wymiar = 'razem' AND ludzie = 1", (dzien,)).fetchone()
        roboty = baza.polaczenie.execute("SELECT wizyty, odslony FROM agregaty WHERE dzien = ? AND wymiar = 'razem' AND ludzie = 0", (dzien,)).fetchone()
        self.assertEqual(tuple(ludzie), (2, 3, 2, 1, 100, 1))
        self.assertEqual(tuple(roboty), (1, 1))
        strony = {w["wartosc"]: (w["wizyty"], w["odslony"]) for w in baza.polaczenie.execute("SELECT wartosc, wizyty, odslony FROM agregaty WHERE dzien = ? AND wymiar = 'strona' AND ludzie = 1", (dzien,))}
        self.assertEqual(strony, {"/": (2, 2), "/cennik": (1, 1)})
        wejscia = {w["wartosc"]: w["wizyty"] for w in baza.polaczenie.execute("SELECT wartosc, wizyty FROM agregaty WHERE dzien = ? AND wymiar = 'wejscie' AND ludzie = 1", (dzien,))}
        self.assertEqual(wejscia, {"/": 2})
        godziny = {w["wartosc"]: w["wizyty"] for w in baza.polaczenie.execute("SELECT wartosc, wizyty FROM agregaty WHERE dzien = ? AND wymiar = 'godzina' AND ludzie = 1", (dzien,))}
        self.assertEqual(sum(godziny.values()), 2)


class TestPrzyrostowegoCzytania(PodstawaOdwiedzin):
    def liczba_wizyt(self, baza) -> int:
        return baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0]

    def test_kolejne_przebiegi_czytaja_tylko_nowe_wpisy(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), linia(POCZATEK + 1, uri="/a"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        self.assertEqual(zbieracz.cykl().wiersze, 2)
        self.assertEqual(zbieracz.cykl().wiersze, 0)
        pelna = linia(POCZATEK + 2, uri="/b")
        dopisz(self.dziennik, pelna[:40])
        self.assertEqual(zbieracz.cykl().wiersze, 0)
        dopisz(self.dziennik, pelna[40:], linia(POCZATEK + 3, uri="/c"))
        self.assertEqual(zbieracz.cykl().wiersze, 2)
        self.assertEqual(baza.polaczenie.execute("SELECT odslon FROM wizyty").fetchone()[0], 4)
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM odslony").fetchone()[0], 4)

    def test_nowy_zbieracz_na_tej_samej_bazie_nie_czyta_ponownie_i_kontynuuje_wizyte(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), linia(POCZATEK + 1, uri="/a"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        dopisz(self.dziennik, linia(POCZATEK + 60, uri="/b"))
        po_restarcie = self.zbieracz(baza)
        wynik = po_restarcie.cykl()
        self.assertEqual((wynik.wiersze, wynik.pierwsze_wczytywanie), (1, False))
        self.assertEqual(self.liczba_wizyt(baza), 2)

    def test_rotacja_przemianowanie_i_kompresja_nie_dubluja_wpisow(self) -> None:
        pierwsze = [linia(POCZATEK + i, ip=f"91.201.2.{i}", uri="/") for i in range(5)]
        dopisz(self.dziennik, *pierwsze)
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        self.assertEqual(zbieracz.cykl().wiersze, 5)
        # Caddy przemianowuje pełny plik i zakłada nowy; dopisujemy też wpis, którego nie zdążono przeczytać przed rotacją.
        dopisz(self.dziennik, linia(POCZATEK + 10, ip="91.201.3.1"))
        przemianowany = self.dziennik.rename(self.dziennik.with_name("example.access-2026-10-03T06-00-00.000.log"))
        dopisz(self.dziennik, linia(POCZATEK + 20, ip="91.201.3.2"))
        self.assertEqual(zbieracz.cykl().wiersze, 2)
        self.assertEqual(self.liczba_wizyt(baza), 7)
        spakowany = spakuj(przemianowany)
        self.assertTrue(spakowany.exists())
        self.assertEqual(zbieracz.cykl().wiersze, 0)
        dopisz(self.dziennik, linia(POCZATEK + 30, ip="91.201.3.3"))
        self.assertEqual(zbieracz.cykl().wiersze, 1)
        self.assertEqual(self.liczba_wizyt(baza), 8)
        # Po restarcie (czysta pamięć) spakowany plik nadal nie jest czytany drugi raz.
        self.assertEqual(self.zbieracz(baza).cykl().wiersze, 0)

    def test_spakowany_plik_czytany_od_miejsca_przerwania(self) -> None:
        linie = [linia(POCZATEK + i, ip=f"91.201.4.{i}") for i in range(10)]
        dopisz(self.dziennik, *linie[:6])
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.cykl()
        dopisz(self.dziennik, *linie[6:])
        spakuj(self.dziennik)
        self.assertEqual(zbieracz.cykl().wiersze, 4)
        self.assertEqual(self.liczba_wizyt(baza), 10)

    def test_pierwsze_uruchomienie_wczytuje_cala_historie_w_kolejnosci_czasu(self) -> None:
        katalog = self.dziennik.parent
        starszy = katalog / "example.access-przed-2026-10-01T01-00.log"
        nowszy = katalog / "example.access-2026-10-02T01-00-00.000-size.log.gz"
        dopisz(starszy, linia(POCZATEK - 3 * 86400, ip="91.201.5.1"), linia(POCZATEK - 3 * 86400 + 60, ip="91.201.5.1", uri="/b"))
        dopisz(nowszy.with_suffix(""), linia(POCZATEK - 3 * 86400 + 120, ip="91.201.5.1", uri="/c"))
        spakuj(nowszy.with_suffix(""))
        dopisz(self.dziennik, linia(POCZATEK, ip="91.201.5.1", uri="/d"))
        baza = self.baza()
        wynik = self.zbieracz(baza).cykl()
        self.assertEqual((wynik.pliki, wynik.wiersze, wynik.pierwsze_wczytywanie, wynik.zakonczono_wczytywanie), (3, 4, True, True))
        self.assertEqual([(w["odslon"], w["wejscie"]) for w in baza.polaczenie.execute("SELECT odslon, wejscie FROM wizyty ORDER BY poczatek")], [(3, "/"), (1, "/d")])
        self.assertIsNotNone(baza.polaczenie.execute("SELECT 1 FROM meta WHERE klucz = 'historia_wczytana'").fetchone())

    def test_plik_krotszy_niz_zapamietana_pozycja_jest_czytany_od_poczatku(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), linia(POCZATEK + 1))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.cykl()
        baza.polaczenie.execute("UPDATE pliki_dziennikow SET pozycja = pozycja * 10")
        baza.polaczenie.commit()
        zbieracz2 = self.zbieracz(baza)
        self.assertEqual(zbieracz2.cykl().wiersze, 2)

    def test_dziennik_bez_pelnego_pierwszego_wiersza_jest_pomijany(self) -> None:
        self.dziennik.write_bytes(linia(POCZATEK)[:30])
        self.assertEqual(self.zbieracz().cykl().wiersze, 0)

    def sprawdz_blad_odczytu(self, zalozenie: Any) -> None:
        dopisz(self.dziennik, linia(POCZATEK), linia(POCZATEK + 1, uri="/a"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        with zalozenie, mock.patch.object(zbieranie_modul.dziennik, "blad_zrodla") as zapis:
            wynik = zbieracz.cykl()
        self.assertEqual((wynik.pliki, wynik.wiersze), (1, 0))
        zapis.assert_called_once()
        self.assertEqual(zapis.call_args.args[0], "odwiedziny-odczyt")
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 0)
        # Plik z błędem odczytu nie jest oznaczony jako przetworzony, więc następny przebieg czyta go od początku.
        self.assertEqual(zbieracz.cykl().wiersze, 2)

    def test_blad_czytania_pliku_trafia_do_dziennika_a_plik_wraca_w_nastepnym_przebiegu(self) -> None:
        self.sprawdz_blad_odczytu(mock.patch.object(zbieranie_modul.dzienniki.CzytnikWierszy, "czytaj", side_effect=OSError("odczyt przerwany")))

    def test_blad_otwarcia_pliku_trafia_do_dziennika_a_plik_wraca_w_nastepnym_przebiegu(self) -> None:
        self.sprawdz_blad_odczytu(mock.patch.object(zbieranie_modul.dzienniki, "CzytnikWierszy", side_effect=OSError("brak dostępu")))

    def test_spakowany_plik_w_wielu_porcjach_jest_otwierany_tylko_raz_przez_czytnik(self) -> None:
        dopisz(self.dziennik, *[linia(POCZATEK + i, ip=f"91.201.4.{i % 200}", uri=f"/s{i}") for i in range(300)])
        archiwum = spakuj(self.dziennik)
        prawdziwa = zbieranie_modul.dzienniki._otworz
        otwarcia = []

        def otworz(sciezka: Any) -> Any:
            otwarcia.append(sciezka)
            return prawdziwa(sciezka)

        with (mock.patch.object(zbieranie_modul, "PORCJA_ODCZYTU_B", 3000), mock.patch.object(zbieranie_modul, "PRZERWA_MIEDZY_PORCJAMI_S", 0),
              mock.patch.object(zbieranie_modul.dzienniki, "_otworz", otworz)):
            wynik = self.zbieracz(self.baza()).cykl()
        self.assertEqual(wynik.wiersze, 300)
        # Raz przy ustalaniu odcisku pliku i raz dla czytnika, choć porcji jest kilkadziesiąt.
        self.assertEqual(otwarcia, [archiwum, archiwum])


class Rozwiazywacz:
    """Odwrotny DNS z góry zadanymi odpowiedziami; zapamiętuje, o które adresy pytano."""

    def __init__(self, odpowiedzi: dict[str, Any]) -> None:
        self.odpowiedzi = odpowiedzi
        self.zapytane: list[str] = []

    def __call__(self, ip: str) -> Any:
        self.zapytane.append(ip)
        return self.odpowiedzi.get(ip)


class TestRobotow(PodstawaOdwiedzin):
    @staticmethod
    def rozwiazywacz(odpowiedzi: dict[str, Any]) -> "Rozwiazywacz":
        return Rozwiazywacz(odpowiedzi)

    def test_prawdziwy_googlebot_potwierdzony_a_podszywka_nie(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, ip="66.249.66.1", agent=GOOGLEBOT), linia(POCZATEK + 1, ip="203.0.113.50", agent=GOOGLEBOT),
               linia(POCZATEK + 2, ip="66.249.66.2", agent=GOOGLEBOT))
        rozwiaz = self.rozwiazywacz({
            "66.249.66.1": ("crawl-66-249-66-1.googlebot.com", True), "203.0.113.50": ("host.obcy.example.com", True), "66.249.66.2": ("crawl-2.googlebot.com", False),
        })
        baza = self.baza()
        self.zbieracz(baza, rozwiaz=rozwiaz).cykl()
        weryfikacja = {w["ip"]: w["weryfikacja"] for w in baza.polaczenie.execute("SELECT ip, weryfikacja FROM wizyty")}
        self.assertEqual(weryfikacja, {"66.249.66.1": 1, "203.0.113.50": 0, "66.249.66.2": 0})
        dzien = baza_modul.dzien_z_czasu(POCZATEK)
        roboty = {w["wartosc"]: w["wizyty"] for w in baza.polaczenie.execute("SELECT wartosc, wizyty FROM agregaty WHERE dzien = ? AND wymiar = 'robot'", (dzien,))}
        self.assertEqual(roboty, {"Googlebot": 1, "Googlebot (niepotwierdzony)": 2})

    def test_wynik_dns_jest_zapamietany_i_tymczasowy_blad_ponawiany(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, ip="66.249.66.1", agent=GOOGLEBOT))
        odpowiedzi: dict[str, Any] = {}
        rozwiaz = self.rozwiazywacz(odpowiedzi)
        baza = self.baza()
        zbieracz = self.zbieracz(baza, rozwiaz=rozwiaz)
        zbieracz.cykl()
        self.assertIsNone(baza.polaczenie.execute("SELECT weryfikacja FROM wizyty").fetchone()[0])
        odpowiedzi["66.249.66.1"] = ("crawl.googlebot.com", True)
        zbieracz.cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT weryfikacja FROM wizyty").fetchone()[0], 1)
        zbieracz.cykl()
        self.assertEqual(rozwiaz.zapytane, ["66.249.66.1", "66.249.66.1"])
        # Nowa wizyta z tego samego adresu dostaje wynik z pamięci, bez pytania DNS.
        dopisz(self.dziennik, linia(POCZATEK + 7200, ip="66.249.66.1", agent=GOOGLEBOT))
        nowy = self.zbieracz(baza, rozwiaz=rozwiaz)
        nowy.cykl()
        self.assertEqual([w[0] for w in baza.polaczenie.execute("SELECT weryfikacja FROM wizyty ORDER BY id")], [1, 1])
        self.assertEqual(len(rozwiaz.zapytane), 2)

    def test_roboty_bez_domen_nie_sa_sprawdzane(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK, ip="198.51.100.1", agent="curl/8.18.0"), linia(POCZATEK + 1, ip="198.51.100.2", agent=""))
        rozwiaz = self.rozwiazywacz({})
        baza = self.baza()
        self.zbieracz(baza, rozwiaz=rozwiaz).cykl()
        self.assertEqual(rozwiaz.zapytane, [])
        self.assertEqual(sorted(w[0] for w in baza.polaczenie.execute("SELECT robot FROM wizyty")), ["Bez nazwy programu", "curl"])


class TestSchematuBazy(PodstawaOdwiedzin):
    def test_baza_sprzed_dodania_kolumny_zasoby_dostaje_ja_przy_otwarciu(self) -> None:
        stara = self.baza("stara")
        stara.polaczenie.execute("ALTER TABLE wizyty DROP COLUMN zasoby")
        stara.polaczenie.commit()
        stara.zamknij()
        otwarta = self.baza("stara")
        self.assertIn("zasoby", {kolumna["name"] for kolumna in otwarta.polaczenie.execute("PRAGMA table_info(wizyty)")})
        dopisz(self.dziennik, linia(POCZATEK), linia(POCZATEK + 1, uri="/styl.css", typ="text/css"))
        self.zbieracz(otwarta).cykl()
        self.assertEqual(otwarta.polaczenie.execute("SELECT zasoby FROM wizyty").fetchone()[0], 1)


class TestCzyszczenia(PodstawaOdwiedzin):
    def test_po_90_dniach_znika_adres_ip_a_agregaty_zostaja(self) -> None:
        stare = POCZATEK - 100 * 86400
        dopisz(self.dziennik, *czlowiek(stare, ip="91.201.6.1", uri="/stara"), linia(stare + 60, ip="91.201.6.1", uri="/stara2"), linia(self.zegar.teraz - 5 * 86400, ip="91.201.6.2", uri="/nowa"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza, self.geo())
        zbieracz.ostatnie_czyszczenie = self.zegar.teraz
        zbieracz.cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 2)
        usunieto = baza_modul.usun_stare_wizyty(baza.polaczenie, self.zegar.teraz, 90)
        self.assertEqual(usunieto, 1)
        self.assertEqual([w["ip"] for w in baza.polaczenie.execute("SELECT ip FROM wizyty")], ["91.201.6.2"])
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM odslony WHERE sciezka LIKE '/stara%'").fetchone()[0], 0)
        dzien = baza_modul.dzien_z_czasu(stare)
        razem = baza.polaczenie.execute("SELECT wizyty, odslony FROM agregaty WHERE dzien = ? AND wymiar = 'razem' AND ludzie = 1", (dzien,)).fetchone()
        self.assertEqual(tuple(razem), (1, 2))
        miasta = [w["wartosc"] for w in baza.polaczenie.execute("SELECT wartosc FROM agregaty WHERE dzien = ? AND wymiar = 'miasto'", (dzien,))]
        self.assertEqual(miasta, ["PL|Warsaw"])
        self.assertNotIn("91.201.6.1", "\n".join(baza.polaczenie.iterdump()))

    def test_dzien_na_granicy_przechowywania_znika_w_calosci_a_jego_agregat_zostaje(self) -> None:
        granica = self.zegar.teraz - 90 * 86400
        dzien = baza_modul.dzien_z_czasu(granica)
        poczatek_dnia = baza_modul.poczatek_dnia(dzien)
        przed, po = max(poczatek_dnia + 60, granica - 3600), granica + 60
        self.assertEqual(baza_modul.dzien_z_czasu(po), dzien)
        dopisz(self.dziennik, *czlowiek(przed, ip="91.201.7.1"), *czlowiek(po, ip="91.201.7.2"), *czlowiek(self.zegar.teraz - 86400, ip="91.201.7.3"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.ostatnie_czyszczenie = self.zegar.teraz
        zbieracz.cykl()
        baza_modul.usun_stare_wizyty(baza.polaczenie, self.zegar.teraz, 90)
        self.assertEqual([w["ip"] for w in baza.polaczenie.execute("SELECT ip FROM wizyty")], ["91.201.7.3"])
        baza_modul.przelicz_dzien(baza.polaczenie, dzien, "example.pl")
        razem = baza.polaczenie.execute("SELECT wizyty FROM agregaty WHERE dzien = ? AND wymiar = 'razem' AND ludzie = 1", (dzien,)).fetchone()
        self.assertEqual(razem[0], 2)

    def test_usuniete_adresy_ip_nie_zostaja_w_plikach_bazy(self) -> None:
        stare = POCZATEK - 100 * 86400
        dopisz(self.dziennik, *[linia(stare + i, ip=f"91.201.8.{i}") for i in range(1, 50)], *czlowiek(self.zegar.teraz - 86400, ip="91.201.9.9"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.ostatnie_czyszczenie = self.zegar.teraz
        zbieracz.cykl()
        self.assertEqual(baza_modul.usun_stare_wizyty(baza.polaczenie, self.zegar.teraz, 90), 49)
        self.assertTrue(baza_modul.skroc_wal(baza.polaczenie))
        pliki = [p for p in baza.katalog.iterdir() if p.name.startswith(baza_modul.NAZWA_PLIKU)]
        tresc = b"".join(p.read_bytes() for p in pliki)
        self.assertIn(b"91.201.9.9", tresc)
        self.assertNotIn(b"91.201.8.", tresc)

    def test_czyszczenie_przelicza_dni_bez_agregatu_przed_usunieciem(self) -> None:
        stare = POCZATEK - 100 * 86400
        dopisz(self.dziennik, *czlowiek(stare, ip="91.201.6.1"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.ostatnie_czyszczenie = self.zegar.teraz
        zbieracz.cykl()
        baza.polaczenie.execute("DELETE FROM agregaty")
        baza.polaczenie.commit()
        baza_modul.usun_stare_wizyty(baza.polaczenie, self.zegar.teraz, 90)
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 0)
        self.assertEqual(baza.polaczenie.execute("SELECT wizyty FROM agregaty WHERE wymiar = 'razem' AND ludzie = 1").fetchone()[0], 1)

    def test_cykl_czysci_raz_na_kilka_godzin(self) -> None:
        stare = POCZATEK - 100 * 86400
        dopisz(self.dziennik, linia(stare, ip="91.201.6.1"))
        baza = self.baza()
        zbieracz = self.zbieracz(baza)
        zbieracz.cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 0)
        dopisz(self.dziennik, linia(stare + 10, ip="91.201.6.9", uri="/dopisana-pozniej"))
        zbieracz.cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 1)
        self.zegar.przesun(7 * 3600)
        zbieracz.cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 0)


class TestWatku(PodstawaOdwiedzin):
    def ustawienia_uslugi(self, **odwiedziny: Any):
        return ustawienia_probne(self.katalog / "usluga", odwiedziny={
            "katalog_danych": str(self.katalog / "usluga-dane"), "katalogi_dziennikow": [str(self.logi)], "konfiguracje_caddy": [str(self.caddyfile)],
            "witryny": ["example.pl"], "geolokalizacja": False, "co_ile_s": 10, **odwiedziny,
        })

    def czekaj(self, warunek, opis: str) -> None:
        koniec = time.monotonic() + 15
        while time.monotonic() < koniec:
            if warunek():
                return
            time.sleep(0.05)
        raise AssertionError(f"Nie doczekano się: {opis}")

    def test_watek_zbiera_odwiedziny_i_konczy_prace(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK), linia(POCZATEK + 5, uri="/a"))
        ustawienia = self.ustawienia_uslugi(wlaczone=True)
        odwiedziny = Odwiedziny(lambda: ustawienia, zegar=self.zegar)
        odwiedziny.uruchom()
        try:
            self.czekaj(lambda: any(w["ma_dane"] for w in odwiedziny.lokalnie("witryny", {})["witryny"]), "pierwsze dane z dziennika")
            wizyty = odwiedziny.lokalnie("wizyty", {"okres": "wlasny", "od": "2026-10-03", "do": "2026-10-03", "grupa": "wszystkie"})
            self.assertEqual((wizyty["razem"], wizyty["wizyty"][0]["odslon"]), (1, 2))
        finally:
            odwiedziny.zatrzymaj()
        self.assertIsNone(odwiedziny._watek)

    def czekaj_na_dane(self, odwiedziny: Odwiedziny) -> None:
        self.czekaj(lambda: any(w["ma_dane"] for w in odwiedziny.lokalnie("witryny", {})["witryny"]), "dane z dziennika")

    def test_pobieranie_baz_lokalizacji_ma_osobny_watek_i_nie_wstrzymuje_zbierania(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), linia(POCZATEK + 5, uri="/a"))
        ustawienia = self.ustawienia_uslugi(wlaczone=True, geolokalizacja=True)
        odwiedziny = Odwiedziny(lambda: ustawienia, zegar=self.zegar)
        pobieranie_trwa, koniec_pobierania = threading.Event(), threading.Event()

        def dlugie_pobieranie() -> bool:
            pobieranie_trwa.set()
            koniec_pobierania.wait(15)
            return False

        with mock.patch("danaco_diagnostic.odwiedziny.AktualizacjaGeolokalizacji.aktualizuj", side_effect=dlugie_pobieranie):
            odwiedziny.uruchom()
            watek_zbierania, watek_geolokalizacji = odwiedziny._watek, odwiedziny._watek_geolokalizacji
            try:
                self.assertIsNotNone(watek_geolokalizacji)
                self.assertIsNot(watek_zbierania, watek_geolokalizacji)
                self.assertTrue(pobieranie_trwa.wait(15))
                self.czekaj_na_dane(odwiedziny)
                self.assertTrue(watek_geolokalizacji.is_alive())
            finally:
                koniec_pobierania.set()
                odwiedziny.zatrzymaj()
        self.assertFalse(watek_geolokalizacji.is_alive())
        self.assertFalse(watek_zbierania.is_alive())
        self.assertIsNone(odwiedziny._watek_geolokalizacji)

    def test_blad_pobierania_baz_lokalizacji_nie_zatrzymuje_zbierania_ani_wlasnego_watku(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK), linia(POCZATEK + 5, uri="/a"))
        ustawienia = self.ustawienia_uslugi(wlaczone=True, geolokalizacja=True)
        odwiedziny = Odwiedziny(lambda: ustawienia, zegar=self.zegar)
        with (mock.patch("danaco_diagnostic.odwiedziny.AktualizacjaGeolokalizacji.aktualizuj", side_effect=RuntimeError("awaria próbna")) as aktualizuj,
              mock.patch.object(odwiedziny_modul.dziennik, "blad_zrodla") as zapis):
            odwiedziny.uruchom()
            try:
                self.czekaj(lambda: aktualizuj.call_count >= 1, "pierwsza próba pobrania baz")
                self.czekaj_na_dane(odwiedziny)
                self.assertTrue(odwiedziny._watek.is_alive())
                self.assertTrue(odwiedziny._watek_geolokalizacji.is_alive())
            finally:
                odwiedziny.zatrzymaj()
        self.assertIn("odwiedziny-geolokalizacja", [wywolanie.args[0] for wywolanie in zapis.call_args_list])

    def test_zmiana_co_ile_s_w_ustawieniach_dziala_bez_restartu_watku(self) -> None:
        ustawienia = self.ustawienia_uslugi(wlaczone=True, co_ile_s=120)
        biezace = [ustawienia]
        odwiedziny = Odwiedziny(lambda: biezace[0], zegar=self.zegar)
        czasy: list[float] = []

        class Zatrzymanie:
            """Zamiast `threading.Event`: zapisuje czas każdego oczekiwania, po pierwszym podmienia ustawienia, po drugim kończy pętlę."""

            def is_set(self) -> bool:
                return len(czasy) >= 2

            def wait(self, sekundy: float) -> bool:
                czasy.append(sekundy)
                biezace[0] = dataclasses.replace(ustawienia, odwiedziny=dataclasses.replace(ustawienia.odwiedziny, co_ile_s=7))
                return False

        odwiedziny._zatrzymaj = Zatrzymanie()  # type: ignore[assignment]
        odwiedziny._petla()
        self.assertEqual(len(czasy), 2)
        self.assertGreater(czasy[0], 100)
        self.assertLessEqual(czasy[1], 7)
        self.assertGreater(czasy[1], 6)

    def test_pusty_wynik_liczy_okres_od_zegara_uslugi(self) -> None:
        ustawienia = self.ustawienia_uslugi(wlaczone=False)
        wynik = odwiedziny_modul.pusty_wynik_dla(ustawienia, "przeglad", {"okres": "dzis"}, "Zbieranie wyłączone.", POCZATEK)
        self.assertEqual((wynik["od"], wynik["do"], wynik["powod"]), ("2026-10-03", "2026-10-03", "Zbieranie wyłączone."))
        self.assertEqual(odwiedziny_modul.wykonaj_na_bazie(ustawienia, "przeglad", {"okres": "dzis"}, POCZATEK)["od"], "2026-10-03")

    def test_bez_geolokalizacji_nie_ma_jej_watku(self) -> None:
        ustawienia = self.ustawienia_uslugi(wlaczone=True, geolokalizacja=False)
        odwiedziny = Odwiedziny(lambda: ustawienia, zegar=self.zegar)
        odwiedziny.uruchom()
        try:
            self.assertIsNotNone(odwiedziny._watek)
            self.assertIsNone(odwiedziny._watek_geolokalizacji)
        finally:
            odwiedziny.zatrzymaj()

    def test_wylaczone_odwiedziny_nie_tworza_bazy_ani_watku(self) -> None:
        ustawienia = self.ustawienia_uslugi(wlaczone=False)
        odwiedziny = Odwiedziny(lambda: ustawienia, zegar=self.zegar)
        odwiedziny.uruchom()
        odwiedziny.zatrzymaj()
        self.assertFalse((self.katalog / "usluga-dane").exists())

    def test_blad_jednego_kroku_nie_zatrzymuje_watku(self) -> None:
        dopisz(self.dziennik, linia(POCZATEK))
        ustawienia = self.ustawienia_uslugi(wlaczone=True)
        odwiedziny = Odwiedziny(lambda: ustawienia, zegar=self.zegar)
        with mock.patch("danaco_diagnostic.odwiedziny_zbieranie.Zbieracz.cykl", side_effect=RuntimeError("awaria próbna")) as cykl:
            odwiedziny.uruchom()
            try:
                self.czekaj(lambda: cykl.call_count >= 1, "pierwsza próba zbierania")
                self.assertTrue(odwiedziny._watek.is_alive())
            finally:
                odwiedziny.zatrzymaj()


if __name__ == "__main__":
    unittest.main()
