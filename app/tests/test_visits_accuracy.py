# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dokładność statystyk odwiedzin: wizyty niepewne, odsłony, próby robotów, ochrona historii, źródła kampanii i właściciel."""

import json
from typing import Any

from danaco_diagnostic import official_addresses as modul_adresow
from danaco_diagnostic import agents
from danaco_diagnostic import visits_database as baza_modul
from danaco_diagnostic import visits_queries as zapytania
from danaco_diagnostic import visits_collection as zbieranie_modul
from danaco_diagnostic.visits_classification import NAZWA_SKANERA
from danaco_diagnostic.visits_collection import czy_dokument, czy_dowod_przegladarki

from .visits_help import CHROME, POCZATEK, POCZATEK_DOBY, PodstawaOdwiedzin, czlowiek, dopisz, linia, wpis_z_poczatku_doby, z_naglowkami

DZIEN = baza_modul.dzien_z_czasu(POCZATEK)
OBCY_ADRES = "8.8.8.8"
NAWIGACJA = {"Sec_Fetch_Dest": "document", "Sec_Fetch_Mode": "navigate"}


class PodstawaDokladnosci(PodstawaOdwiedzin):
    def zbierz(self, *wpisy: bytes, geo: bool = True, **pola: Any) -> baza_modul.Baza:
        dopisz(self.dziennik, *wpisy)
        baza = self.baza()
        self.zbieracz(baza, self.geo() if geo else None, **pola).cykl()
        return baza

    def wizyty(self, baza: baza_modul.Baza) -> list[Any]:
        return baza.polaczenie.execute("SELECT * FROM wizyty ORDER BY id").fetchall()

    def rodzaje(self, baza: baza_modul.Baza) -> list[str | None]:
        return [w["rodzaj_robota"] for w in self.wizyty(baza)]

    def razem(self, baza: baza_modul.Baza, klasa: int) -> int:
        wiersz = baza.polaczenie.execute(
            "SELECT COALESCE(SUM(wizyty), 0) FROM agregaty WHERE wymiar = 'razem' AND ludzie = ? AND dzien = ?", (klasa, DZIEN),
        ).fetchone()
        return int(wiersz[0])


class TestWizytNiepewnych(PodstawaDokladnosci):
    def test_zagraniczne_wejscie_bezposrednie_bez_polskiego_jezyka_nie_jest_czlowiekiem(self) -> None:
        baza = self.zbierz(*czlowiek(POCZATEK, ip=OBCY_ADRES, jezyk="en-US,en;q=0.9"))
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["robot"], wizyta["rodzaj_robota"], wizyta["zasoby"]), (agents.NAZWA_NIEPEWNY_ZAGRANICZNY, agents.RODZAJ_NIEPEWNY, 1))
        self.assertEqual((self.razem(baza, 1), self.razem(baza, 2), self.razem(baza, 0)), (0, 1, 0))

    def test_zagraniczne_wejscie_z_polskim_jezykiem_odsylaczem_pomiarem_albo_powrotem_to_czlowiek(self) -> None:
        przypadki = {
            "polski język": czlowiek(POCZATEK, ip=OBCY_ADRES, jezyk="pl-PL,pl;q=0.9"),
            "odsyłacz z wyszukiwarki": czlowiek(POCZATEK, ip=OBCY_ADRES, jezyk="en-US", odsylacz="https://www.google.com/"),
            "kampania": czlowiek(POCZATEK, ip=OBCY_ADRES, jezyk="en-US", uri="/?utm_source=newsletter"),
            "kraj z listy polskiej": czlowiek(POCZATEK, ip="91.201.1.1", jezyk="en-US"),
            "powrót": (*czlowiek(POCZATEK, ip=OBCY_ADRES, jezyk="en-US"), *czlowiek(POCZATEK + 7200, ip=OBCY_ADRES, jezyk="en-US")),
        }
        for nazwa, wpisy in przypadki.items():
            with self.subTest(nazwa=nazwa):
                self.setUp()
                self.assertEqual(set(self.rodzaje(self.zbierz(*wpisy))), {None}, nazwa)

    def test_pomiar_czasu_czyni_zagraniczne_wejscie_czlowiekiem(self) -> None:
        pomiar = linia(POCZATEK + 5, ip=OBCY_ADRES, uri="/_o?v=1&e=k&i=aaa&c=4000", status=204, typ="", jezyk="en-US")
        self.assertEqual(self.rodzaje(self.zbierz(linia(POCZATEK, ip=OBCY_ADRES, jezyk="en-US"), pomiar)), [None])

    def test_powrot_odblokowuje_takze_wczesniejsza_wizyte(self) -> None:
        baza = self.zbierz(*czlowiek(POCZATEK, ip=OBCY_ADRES, jezyk="en-US"))
        self.assertEqual(self.razem(baza, 2), 1)
        dopisz(self.dziennik, *czlowiek(POCZATEK + 7200, ip=OBCY_ADRES, jezyk="en-US"))
        self.zbieracz(baza, self.geo()).cykl()
        self.assertEqual((self.rodzaje(baza), self.razem(baza, 1), self.razem(baza, 2)), ([None, None], 2, 0))

    def test_sama_nawigacja_albo_304_na_dokument_to_slaby_dowod_i_wizyta_niepewna(self) -> None:
        przypadki = {
            "nagłówki nawigacji": z_naglowkami(linia(POCZATEK), **NAWIGACJA),
            "304 na dokument": linia(POCZATEK, status=304, typ=""),
        }
        for nazwa, wpis in przypadki.items():
            with self.subTest(nazwa=nazwa):
                self.setUp()
                baza = self.zbierz(wpis)
                self.assertEqual(self.rodzaje(baza), [agents.RODZAJ_NIEPEWNY], nazwa)
                self.assertEqual(self.wizyty(baza)[0]["robot"], agents.NAZWA_NIEPEWNY_NAWIGACJA)
                self.assertEqual((self.razem(baza, 1), self.razem(baza, 2)), (0, 1))

    def test_nawigacja_z_plikiem_strony_to_czlowiek(self) -> None:
        baza = self.zbierz(z_naglowkami(linia(POCZATEK), **NAWIGACJA), linia(POCZATEK + 1, uri="/styl.css", typ="text/css"), linia(POCZATEK + 1, uri="/logo.png", typ="image/png"))
        self.assertEqual(self.rodzaje(baza), [None])

    def test_wiecej_niz_trzy_odslony_bez_dowodu_to_wizyta_niepewna_a_trzy_to_automat(self) -> None:
        cztery = [linia(POCZATEK + i * 60, uri=f"/s-{i}") for i in range(4)]
        trzy = [linia(POCZATEK + i * 60, ip="91.201.1.2", uri=f"/s-{i}") for i in range(3)]
        baza = self.zbierz(*cztery, *trzy)
        rodzaje = {w["ip"]: (w["robot"], w["rodzaj_robota"]) for w in self.wizyty(baza)}
        self.assertEqual(rodzaje["91.201.1.1"], (agents.NAZWA_NIEPEWNY_BEZ_DOWODU, agents.RODZAJ_NIEPEWNY))
        self.assertEqual(rodzaje["91.201.1.2"], (agents.NAZWA_PRAWDOPODOBNY_AUTOMAT, agents.RODZAJ_PRAWDOPODOBNY_AUTOMAT))

    def test_przegladarka_z_centrum_danych_z_samym_naglowkiem_nawigacji_to_centrum_danych(self) -> None:
        baza = self.zbierz(z_naglowkami(linia(POCZATEK, ip="45.32.1.1"), **NAWIGACJA))
        self.assertEqual(self.rodzaje(baza), [agents.RODZAJ_CENTRUM_DANYCH])

    def test_ludzie_i_niepewni_osobno_w_przegladzie_i_na_liscie_wizyt(self) -> None:
        baza = self.zbierz(*czlowiek(POCZATEK, ip="91.201.1.1"), *czlowiek(POCZATEK + 5, ip=OBCY_ADRES, jezyk="en-US"), z_naglowkami(linia(POCZATEK + 9, ip="91.201.1.3"), **NAWIGACJA))
        self.zegar.teraz = float(POCZATEK + 3600)
        parametry = zapytania.normalizuj({"okres": "dzis", "grupa": "wszystkie"}, self.zegar.teraz)
        wynik = zapytania.przeglad(baza.polaczenie, parametry, self.zegar.teraz, 90)
        self.assertEqual((wynik["ludzie"]["wizyty"], wynik["niepewni"]["wizyty"], wynik["roboty"]["wizyty"]), (1, 2, 0))
        self.assertEqual({p["klucz"] for p in wynik["listy_niepewni"]["robot"]}, {agents.NAZWA_NIEPEWNY_ZAGRANICZNY, agents.NAZWA_NIEPEWNY_NAWIGACJA})
        self.assertEqual(sum(p["ludzie"]["wizyty"] + p["roboty"]["wizyty"] for p in wynik["szereg"]["punkty"]), 1)
        niepewni = zapytania.wizyty(baza.polaczenie, zapytania.normalizuj({"okres": "dzis", "grupa": "wszystkie", "kto": "niepewni"}, self.zegar.teraz), "serwer")
        self.assertEqual({w["ip"] for w in niepewni["wizyty"]}, {OBCY_ADRES, "91.201.1.3"})
        ludzie = zapytania.wizyty(baza.polaczenie, zapytania.normalizuj({"okres": "dzis", "grupa": "wszystkie"}, self.zegar.teraz), "serwer")
        self.assertEqual({w["ip"] for w in ludzie["wizyty"]}, {"91.201.1.1"})


class TestDowoduZKampaniiZaPamiecia(PodstawaDokladnosci):
    """Za pamięcią podręczną CDN pliki CSS i JS nie trafiają do dziennika, więc kliknięcie reklamy z polskiej sieci z polskim językiem jest dowodem człowieka."""

    CDN = (("example.pl", "2026-10-01", "Witryna jest za CDN.", True),)

    def rodzaje_dla(self, *wpisy: bytes, zmiany: tuple = CDN) -> list[str | None]:
        baza = self.zbierz(*wpisy, zmiany_zrodla=zmiany)
        return self.rodzaje(baza)

    def test_klikniecie_reklamy_z_polskiej_sieci_i_polskim_jezykiem_to_czlowiek_bez_plikow_strony(self) -> None:
        self.assertEqual(self.rodzaje_dla(z_naglowkami(linia(POCZATEK, uri="/?gclid=Cj0"), **NAWIGACJA)), [None])
        self.setUp()
        self.assertEqual(self.rodzaje_dla(linia(POCZATEK, uri="/?gbraid=0AAA")), [None])

    def test_bez_ktoregokolwiek_warunku_wizyta_zostaje_niepewna_albo_automatem(self) -> None:
        przypadki = {
            "bez kliknięcia reklamy": (z_naglowkami(linia(POCZATEK, uri="/?utm_source=google&utm_medium=cpc"), **NAWIGACJA),),
            "język angielski": (z_naglowkami(linia(POCZATEK, uri="/?gclid=Cj0", jezyk="en-US"), **NAWIGACJA),),
            "kraj spoza Polski": (z_naglowkami(linia(POCZATEK, ip=OBCY_ADRES, uri="/?gclid=Cj0", jezyk="pl-PL"), **NAWIGACJA),),
            "centrum danych": (z_naglowkami(linia(POCZATEK, ip="45.32.1.1", uri="/?gclid=Cj0"), **NAWIGACJA),),
        }
        for nazwa, wpisy in przypadki.items():
            with self.subTest(nazwa=nazwa):
                self.setUp()
                self.assertNotEqual(self.rodzaje_dla(*wpisy), [None], nazwa)

    def test_dowod_dotyczy_tylko_witryn_z_wpisem_i_czasu_od_jego_daty(self) -> None:
        wpis = z_naglowkami(linia(POCZATEK, uri="/?gclid=Cj0"), **NAWIGACJA)
        self.assertEqual(self.rodzaje_dla(wpis, zmiany=()), [agents.RODZAJ_NIEPEWNY])
        self.setUp()
        self.assertEqual(self.rodzaje_dla(wpis, zmiany=(("example.pl", "2026-10-04", "Później.", True),)), [agents.RODZAJ_NIEPEWNY])
        self.setUp()
        self.assertEqual(self.rodzaje_dla(wpis, zmiany=(("example.pl", "2026-10-01", "Bez wpływu na pliki.", False),)), [agents.RODZAJ_NIEPEWNY])
        self.setUp()
        self.assertEqual(self.rodzaje_dla(wpis, zmiany=(("inna.pl", "2026-10-01", "Inna witryna.", True),)), [agents.RODZAJ_NIEPEWNY])


class TestOdslonITechnicznychZadan(PodstawaDokladnosci):
    def test_plik_techniczny_zwracajacy_html_nie_jest_dokumentem(self) -> None:
        for sciezka in ("/robots.txt", "/favicon.ico", "/sitemap.xml", "/.env", "/.git/config", "/manifest.json", "/ads.txt", "/api/x", "/wp-json/wp/v2/users"):
            with self.subTest(sciezka=sciezka):
                self.assertFalse(czy_dokument(sciezka, "text/html; charset=utf-8"))
        for sciezka in ("/", "/cennik", "/blog/wpis.html", "/index.php", "/blog/v1.2/"):
            with self.subTest(sciezka=sciezka):
                self.assertTrue(czy_dokument(sciezka, "text/html"))

    def test_zadania_z_kodu_strony_nie_sa_dokumentami(self) -> None:
        self.assertFalse(czy_dokument("/", "text/html", "empty|cors"))
        self.assertFalse(czy_dokument("/", "text/html", "script|no-cors"))
        self.assertFalse(czy_dokument("/", "", "empty|same-origin"))
        self.assertFalse(czy_dokument("/dane", "text/html", "|", "application/json, text/plain, */*"))
        self.assertTrue(czy_dokument("/", "text/html", "document|navigate"))
        self.assertTrue(czy_dokument("/", "text/html", "iframe|navigate"))
        self.assertTrue(czy_dokument("/", "text/html", "|", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"))
        self.assertFalse(czy_dowod_przegladarki("/", "text/html"))

    def test_robots_favicon_sitemap_i_fetch_nie_tworza_odslon_ani_wizyt(self) -> None:
        t = POCZATEK
        baza = self.zbierz(
            linia(t, uri="/robots.txt"), linia(t + 1, uri="/favicon.ico"), linia(t + 2, uri="/sitemap.xml"),
            z_naglowkami(linia(t + 3, uri="/"), Sec_Fetch_Dest="empty", Sec_Fetch_Mode="cors"),
            z_naglowkami(linia(t + 4, uri="/dane"), Accept="application/json"),
        )
        self.assertEqual(self.wizyty(baza), [])

    def test_fetch_w_trakcie_wizyty_nie_zwieksza_liczby_odslon_i_nie_jest_dowodem(self) -> None:
        t = POCZATEK
        baza = self.zbierz(linia(t), z_naglowkami(linia(t + 2, uri="/"), Sec_Fetch_Dest="empty", Sec_Fetch_Mode="cors"), linia(t + 3, status=304, typ="", uri="/", ip="91.201.1.1"))
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["odslon"], wizyta["zasoby"]), (2, 0))

    def test_proba_odczytu_ukrytego_pliku_z_odpowiedzia_zastepcza_to_blad_a_nie_odslona(self) -> None:
        t = POCZATEK
        baza = self.zbierz(linia(t, ip="198.51.100.7", uri="/.env"), linia(t + 1, ip="198.51.100.7", uri="/.git/config"))
        wizyta = self.wizyty(baza)[0]
        self.assertEqual((wizyta["odslon"], wizyta["bledow"], wizyta["rodzaj_robota"]), (0, 2, agents.RODZAJ_SKANER))
        bledy = baza.polaczenie.execute("SELECT sciezka, status, blad FROM odslony ORDER BY t").fetchall()
        self.assertEqual([(b["sciezka"], b["status"], b["blad"]) for b in bledy], [("/.env", 200, 1), ("/.git/config", 200, 1)])


class TestProbRobotow(PodstawaDokladnosci):
    def test_robot_bez_odslony_nie_jest_wizyta_ale_jest_proba(self) -> None:
        t = POCZATEK
        baza = self.zbierz(
            linia(t, ip="198.51.100.7", uri="/.env", status=404, typ=""), linia(t + 1, ip="198.51.100.7", uri="/wp-login.php", status=404, typ=""),
            linia(t + 5, ip="66.249.66.1", agent="Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", uri="/"),
        )
        self.assertEqual(self.razem(baza, 0), 1)
        self.zegar.teraz = float(POCZATEK + 3600)
        wynik = zapytania.przeglad(baza.polaczenie, zapytania.normalizuj({"okres": "dzis", "grupa": "wszystkie"}, self.zegar.teraz), self.zegar.teraz, 90)
        self.assertEqual((wynik["roboty"]["wizyty"], wynik["roboty"]["bledy"], wynik["roboty"]["proby"]), (1, 2, {"wizyty": 1, "bledy": 2}))
        self.assertEqual(wynik["listy_roboty"]["proby_robot"], [{"klucz": NAZWA_SKANERA, "wizyty": 1, "odslony": 0, "bledy": 2}])
        self.assertEqual(wynik["listy_roboty"]["blad_status"], [{"klucz": "404", "wizyty": 1, "odslony": 2}])
        self.assertEqual({p["klucz"] for p in wynik["listy_roboty"]["robot"]}, {"Googlebot"})
        self.assertEqual({p["klucz"] for p in wynik["listy_roboty"]["rodzaj_robota"]}, {agents.RODZAJ_WYSZUKIWARKA})

    def test_laczna_liczba_wizyt_ludzi_robotow_i_niepewnych_nie_zawiera_prob(self) -> None:
        baza = self.zbierz(linia(POCZATEK, ip="198.51.100.7", uri="/.env", status=404, typ=""), linia(POCZATEK + 1, ip="91.201.1.1", uri="/zly", status=404, typ=""))
        self.assertEqual((self.razem(baza, 0), self.razem(baza, 1), self.razem(baza, 2)), (0, 0, 0))
        self.assertEqual(baza.polaczenie.execute("SELECT SUM(bledy) FROM agregaty WHERE wymiar = 'razem' AND dzien = ?", (DZIEN,)).fetchone()[0], 2)


class TestHistoriiPrzyZmianieWersji(PodstawaDokladnosci):
    def stare_dni(self, baza: baza_modul.Baza) -> None:
        """Dzień sprzed dzienników: wizyta ze szczegółami i agregat, które istnieją już tylko w bazie."""
        t = POCZATEK - 5 * 86400
        agent = baza.polaczenie.execute("INSERT INTO agenci (tekst, urzadzenie, system, przegladarka) VALUES (?, 'komputer', 'Windows', 'Chrome')", (CHROME,)).lastrowid
        baza.polaczenie.execute(
            "INSERT INTO wizyty (witryna, poczatek, koniec, ip, agent_id, odslon, zasoby) VALUES ('example.pl', ?, ?, '203.0.113.10', ?, 2, 1)", (t, t + 60, agent),
        )
        baza_modul.przelicz_dzien(baza.polaczenie, baza_modul.dzien_z_czasu(t), "example.pl")
        baza.polaczenie.commit()

    def agregaty(self, baza: baza_modul.Baza, dzien: str) -> list[Any]:
        return baza.polaczenie.execute("SELECT wymiar, wartosc, ludzie, wizyty, odslony FROM agregaty WHERE dzien = ? ORDER BY wymiar, wartosc, ludzie", (dzien,)).fetchall()

    def test_zmiana_wersji_zachowuje_agregaty_i_wizyty_dni_bez_dziennika(self) -> None:
        baza = self.baza()
        self.stare_dni(baza)
        stary_dzien = baza_modul.dzien_z_czasu(POCZATEK - 5 * 86400)
        przed = [tuple(w) for w in self.agregaty(baza, stary_dzien)]
        self.assertTrue(przed)
        baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        baza.polaczenie.commit()
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.1.1"))
        self.zbieracz(baza).cykl()
        self.assertEqual([tuple(w) for w in self.agregaty(baza, stary_dzien)], przed)
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty WHERE ip = '203.0.113.10'").fetchone()[0], 1)
        self.assertEqual(self.razem(baza, 1), 1)
        self.assertEqual(baza.polaczenie.execute("SELECT wartosc FROM meta WHERE klucz = 'wersja_zbierania'").fetchone()[0], zbieranie_modul.WERSJA_ZBIERANIA)

    def test_dni_z_dziennika_sa_przeliczane_od_nowa_bez_podwajania(self) -> None:
        dopisz(self.dziennik, wpis_z_poczatku_doby(), *czlowiek(POCZATEK, ip="91.201.1.1"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        przed = [tuple(w) for w in self.agregaty(baza, DZIEN)]
        baza.polaczenie.execute("UPDATE agregaty SET wizyty = 99 WHERE dzien = ? AND wymiar = 'razem'", (DZIEN,))
        baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        baza.polaczenie.commit()
        self.zbieracz(baza).cykl()
        self.assertEqual([tuple(w) for w in self.agregaty(baza, DZIEN)], przed)
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 1)

    def test_dzien_w_ktorym_dziennik_ma_wyraznie_mniej_zadan_niz_zapisala_baza_zostaje_ze_starymi_danymi(self) -> None:
        # Dziennik ma tylko żądanie, które nowe reguły pomijają, a baza zapisała z tego dnia odsłonę: to dziura w dzienniku albo zmiana reguł; dane z bazy zostają.
        dopisz(self.dziennik, wpis_z_poczatku_doby(), linia(POCZATEK, uri="/robots.txt"))
        baza = self.baza()
        agent = baza.polaczenie.execute("INSERT INTO agenci (tekst, urzadzenie, system, przegladarka) VALUES (?, 'komputer', 'Windows', 'Chrome')", (CHROME,)).lastrowid
        baza.polaczenie.execute("INSERT INTO wizyty (witryna, poczatek, koniec, ip, agent_id, odslon, zasoby) VALUES ('example.pl', ?, ?, '203.0.113.10', ?, 1, 1)", (POCZATEK, POCZATEK, agent))
        baza_modul.przelicz_dzien(baza.polaczenie, DZIEN, "example.pl")
        przed = [tuple(w) for w in self.agregaty(baza, DZIEN)]
        baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        baza.polaczenie.commit()
        self.zbieracz(baza).cykl()
        self.assertEqual([tuple(w) for w in self.agregaty(baza, DZIEN)], przed)
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 1)

    def test_dziura_w_dzienniku_w_srodku_dnia_nie_kasuje_dnia_z_bazy(self) -> None:
        # Początek doby jest w dzienniku, ale reszty dnia (brak pliku) nie ma: żądań jest mniej niż 70% zapisanych w bazie.
        granica = POCZATEK_DOBY
        wpisy = [wpis_z_poczatku_doby(), *[w for i in range(10) for w in czlowiek(granica + 3600 + i * 600, ip=f"91.201.2.{i}")]]
        dopisz(self.dziennik, *wpisy)
        baza = self.baza()
        self.zbieracz(baza).cykl()
        przed = [tuple(w) for w in self.agregaty(baza, DZIEN)]
        self.assertEqual(self.razem(baza, 1), 10)
        self.dziennik.write_bytes(b"".join([wpisy[0], *wpisy[1:5]]))
        baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        baza.polaczenie.commit()
        self.zbieracz(baza).cykl()
        self.assertEqual([tuple(w) for w in self.agregaty(baza, DZIEN)], przed)
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 10)

    def test_dzien_ktorego_dziennik_zaczyna_sie_w_srodku_dnia_zostaje_ze_starymi_danymi(self) -> None:
        dzien2 = POCZATEK + 86400
        wpisy = [
            *czlowiek(POCZATEK, ip="91.201.1.1"), *czlowiek(POCZATEK + 3600, ip="91.201.1.2"), *czlowiek(POCZATEK + 10 * 3600, ip="91.201.1.3"),
            *czlowiek(dzien2, ip="91.201.1.4"), *czlowiek(dzien2 + 60, ip="91.201.1.5"),
        ]
        dopisz(self.dziennik, *wpisy)
        baza = self.baza()
        self.zbieracz(baza).cykl()
        pierwszy, drugi = baza_modul.dzien_z_czasu(POCZATEK), baza_modul.dzien_z_czasu(dzien2)
        przed = {d: [tuple(w) for w in self.agregaty(baza, d)] for d in (pierwszy, drugi)}
        self.assertEqual(self.razem(baza, 1), 3)
        # Rotacja usuwa początek dziennika: pierwszy dzień zaczyna się dopiero od trzeciej wizyty.
        self.dziennik.write_bytes(b"".join(wpisy[4:]))
        baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        baza.polaczenie.commit()
        self.zbieracz(baza).cykl()
        self.assertEqual({d: [tuple(w) for w in self.agregaty(baza, d)] for d in (pierwszy, drugi)}, przed)
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 5)
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM przebudowane_dni").fetchone()[0], 0)

    def test_wizyta_z_pominietego_dnia_przechodzaca_przez_polnoc_nie_dubluje_sie_w_nastepnym_dniu(self) -> None:
        granica = POCZATEK_DOBY + 86400
        wpisy = [*czlowiek(granica - 7200, ip="91.201.1.1"), *czlowiek(granica - 120, ip="91.201.1.2"), *czlowiek(granica + 120, ip="91.201.1.2"), *czlowiek(granica + 3600, ip="91.201.1.3")]
        dopisz(self.dziennik, *wpisy)
        baza = self.baza()
        self.zbieracz(baza).cykl()
        nastepny = baza_modul.dzien_z_czasu(granica + 3600)
        przed = [tuple(w) for w in self.agregaty(baza, nastepny)]
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 3)
        self.dziennik.write_bytes(b"".join(wpisy[4:]))
        baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        baza.polaczenie.commit()
        self.zbieracz(baza).cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 3)
        self.assertEqual([tuple(w) for w in self.agregaty(baza, nastepny)], przed)

    def test_wizyta_trwajaca_dlugo_po_polnocy_nie_dubluje_sie_mimo_ze_przekracza_pol_godziny(self) -> None:
        granica = POCZATEK_DOBY + 86400
        # Człowiek siedzi od 22:40 do 01:47 (kolejne strony co 20 minut): dawna wizyta kończy się 107 minut po północy.
        wpisy = [*czlowiek(granica - 86400 + 3600, ip="91.201.1.1")]
        wpisy += [w for t in range(granica - 4800, granica + 107 * 60 + 1, 1200) for w in czlowiek(t, ip="91.201.1.2", uri=f"/s-{t}")]
        wpisy += czlowiek(granica + 4 * 3600, ip="91.201.1.2", uri="/pozniej")
        dopisz(self.dziennik, *wpisy)
        baza = self.baza()
        self.zbieracz(baza).cykl()
        nastepny = baza_modul.dzien_z_czasu(granica + 3600)
        przed = [tuple(w) for w in self.agregaty(baza, nastepny)]
        liczba = baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0]
        # Dziennik traci początek: pierwszy dzień jest niepełny (wpis tuż po 22:00), a ciąg dalszy wizyty trwa ponad pół godziny po północy.
        self.dziennik.write_bytes(b"".join(wpisy[2:]))
        baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        baza.polaczenie.commit()
        self.zbieracz(baza).cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], liczba)
        self.assertEqual([tuple(w) for w in self.agregaty(baza, nastepny)], przed)

    def test_dzien_pelny_z_zawyzonymi_odslonami_w_bazie_jest_przebudowywany(self) -> None:
        # Miara kompletności nie zależy od reguł odsłon: odwiedzający z bazy mają wpisy w dzienniku, więc dzień jest pełny mimo innej liczby odsłon.
        dopisz(self.dziennik, wpis_z_poczatku_doby(), *czlowiek(POCZATEK, ip="91.201.1.1"), *czlowiek(POCZATEK + 60, ip="91.201.1.2"))
        baza = self.baza()
        self.zbieracz(baza).cykl()
        baza.polaczenie.execute("UPDATE wizyty SET odslon = 40, bledow = 9")
        baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        baza.polaczenie.commit()
        self.zbieracz(baza).cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT SUM(odslon), SUM(bledow) FROM wizyty").fetchone()[:], (2, 0))

    def test_niepelny_dzien_bez_danych_w_bazie_jest_przebudowywany(self) -> None:
        dopisz(self.dziennik, *czlowiek(POCZATEK + 10 * 3600, ip="91.201.1.3"))
        baza = self.baza()
        baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        baza.polaczenie.commit()
        self.zbieracz(baza).cykl()
        self.assertEqual(self.razem(baza, 1), 1)

    def test_przebudowa_przerwana_w_polowie_konczy_sie_w_nastepnym_przebiegu(self) -> None:
        baza = self.baza()
        self.stare_dni(baza)
        dopisz(self.dziennik, *czlowiek(POCZATEK, ip="91.201.1.1"))
        baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('wersja_zbierania', '1')")
        baza.polaczenie.commit()
        zbieracz = self.zbieracz(baza)
        zbieracz.cykl()
        self.assertEqual(baza.polaczenie.execute("SELECT COUNT(*) FROM przebudowane_dni").fetchone()[0], 0)
        self.assertIsNone(baza.polaczenie.execute("SELECT 1 FROM meta WHERE klucz = 'przebudowa'").fetchone())


class TestZrodelKampanii(PodstawaDokladnosci):
    def test_ta_sama_kampania_google_ads_to_jedna_pozycja_zrodla_z_rozbiciem_na_kampanie(self) -> None:
        t = POCZATEK
        baza = self.zbierz(
            *czlowiek(t, ip="91.201.1.1", uri="/?gclid=Cj0&utm_source=google&utm_medium=cpc&utm_campaign=wiosna"),
            *czlowiek(t + 1, ip="91.201.1.2", uri="/?utm_source=google&utm_medium=cpc&utm_campaign=wiosna"),
            *czlowiek(t + 2, ip="91.201.1.3", uri="/?gclid=Cj1"),
            *czlowiek(t + 3, ip="91.201.1.4", uri="/?utm_source=google&utm_medium=cpc&utm_campaign=lato"),
        )
        self.zegar.teraz = float(POCZATEK + 3600)
        wynik = zapytania.przeglad(baza.polaczenie, zapytania.normalizuj({"okres": "dzis", "grupa": "wszystkie"}, self.zegar.teraz), self.zegar.teraz, 90)
        zrodla = {p["klucz"]: p["wizyty"] for p in wynik["listy"]["zrodlo"]}
        self.assertEqual(zrodla, {"kampania|Google Ads": 4})
        kampanie = {zapytania.nazwa_pozycji("kampania", p["klucz"]): p["wizyty"] for p in wynik["listy"]["kampania"]}
        self.assertEqual(kampanie, {"wiosna (Google Ads)": 2, "lato (Google Ads)": 1})


class TestRuchuWlasciciela(PodstawaDokladnosci):
    def test_adres_z_logowania_do_diagnostyki_wyklucza_wizyty_a_zalogowany_w_aplikacji_nie(self) -> None:
        t = POCZATEK
        self.zegar.teraz = float(t + 600)
        baza = self.baza("dane")
        modul_adresow.dopisz(baza.katalog, "91.201.1.1", t - 60)
        dopisz(self.dziennik,
               *czlowiek(t, ip="91.201.1.1"), *czlowiek(t + 1, ip="91.201.1.2"),
               linia(t + 2, ip="91.201.1.2", host="example.pl", uri="/api/auth/me", status=200, typ="application/json"))
        self.zbieracz(baza).cykl()
        rodzaje = {w["ip"]: w["rodzaj_robota"] for w in self.wizyty(baza)}
        self.assertEqual(rodzaje, {"91.201.1.1": agents.RODZAJ_RUCH_WEWNETRZNY, "91.201.1.2": None})

    def test_zalogowany_klient_nexusa_nie_trafia_do_pliku_adresow_wlasciciela(self) -> None:
        self.caddyfile.write_text(self.caddyfile.read_text(encoding="utf-8") + '\ndanaco-nexus.pl {\n\trespond "ok"\n}\n', encoding="utf-8")
        t = POCZATEK
        dopisz(self.dziennik, linia(t, ip="91.201.1.9", host="danaco-nexus.pl", uri="/api/auth/me", status=200, typ="application/json"), *czlowiek(t + 1, ip="91.201.1.9", host="danaco-nexus.pl"))
        baza = self.baza("dane")
        self.zbieracz(baza).cykl()
        self.assertEqual(self.rodzaje(baza), [agents.RODZAJ_UZYTKOWNIK_APLIKACJI])
        self.assertEqual(modul_adresow.wczytaj(baza.katalog), {})


class TestKlasZalogowanychIMaskowaniaKampanii(PodstawaDokladnosci):
    def test_zalogowani_w_aplikacji_to_osobna_liczba_a_nie_roboty(self) -> None:
        self.caddyfile.write_text(self.caddyfile.read_text(encoding="utf-8") + '\ndanaco-nexus.pl {\n\trespond "ok"\n}\n', encoding="utf-8")
        t = POCZATEK
        dopisz(self.dziennik, linia(t, ip="91.201.1.9", host="danaco-nexus.pl", uri="/api/auth/me", status=200, typ="application/json"),
               *czlowiek(t + 1, ip="91.201.1.9", host="danaco-nexus.pl"), linia(t + 5, ip="198.51.100.7", host="danaco-nexus.pl", uri="/.env", status=404, typ=""),
               linia(t + 6, ip="66.249.66.1", host="danaco-nexus.pl", agent="Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"))
        baza = self.baza()
        self.zbieracz(baza, witryny=("danaco-nexus.pl",)).cykl()
        self.zegar.teraz = float(t + 3600)
        wynik = zapytania.przeglad(baza.polaczenie, zapytania.normalizuj({"okres": "dzis", "grupa": "wszystkie"}, self.zegar.teraz), self.zegar.teraz, 90)
        self.assertEqual((wynik["ludzie"]["wizyty"], wynik["uzytkownicy"]["wizyty"], wynik["roboty"]["wizyty"]), (0, 1, 1))
        self.assertNotIn(agents.RODZAJ_UZYTKOWNIK_APLIKACJI, {p["klucz"] for p in wynik["listy_roboty"]["rodzaj_robota"]})
        self.assertEqual(sum(p["roboty"]["wizyty"] for p in wynik["szereg"]["punkty"]), 1)
        lista = zapytania.wizyty(baza.polaczenie, zapytania.normalizuj({"okres": "dzis", "grupa": "wszystkie", "kto": "uzytkownicy"}, self.zegar.teraz), "serwer")
        self.assertEqual([w["ip"] for w in lista["wizyty"]], ["91.201.1.9"])
        roboty = zapytania.wizyty(baza.polaczenie, zapytania.normalizuj({"okres": "dzis", "grupa": "wszystkie", "kto": "roboty"}, self.zegar.teraz), "serwer")
        self.assertEqual([w["robot"] for w in roboty["wizyty"]], ["Googlebot"])

    def test_nazwa_kampanii_z_adresem_email_albo_tokenem_jest_maskowana(self) -> None:
        t = POCZATEK
        baza = self.zbierz(
            *czlowiek(t, ip="91.201.1.1", uri="/?utm_source=newsletter&utm_campaign=jan.kowalski%40example.pl"),
            *czlowiek(t + 1, ip="91.201.1.2", uri="/?utm_source=<script>alert(1)</script>&utm_campaign=Ab3dE5gH7jK9mN1pQ3"),
            *czlowiek(t + 2, ip="91.201.1.3", uri="/?utm_campaign=wiosna-2026"),
        )
        wizyty = {w["ip"]: (w["zrodlo"], w["kampania"]) for w in self.wizyty(baza)}
        self.assertEqual(wizyty["91.201.1.1"], ("newsletter", ":id"))
        self.assertEqual(wizyty["91.201.1.2"][1], ":id")
        self.assertEqual(wizyty["91.201.1.3"], ("wiosna-2026", "wiosna-2026"))
        self.assertNotIn("example.pl", json.dumps([tuple(w) for w in baza.polaczenie.execute("SELECT wartosc FROM agregaty")]))
