import unittest

from danaco_diagnostic import odwiedziny_baza as baza_modul
from danaco_diagnostic import odwiedziny_zapytania as q
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .odwiedziny_pomoc import CHROME_TELEFON, GOOGLEBOT, POCZATEK, PodstawaOdwiedzin, czlowiek, dopisz, linia

DZIEN = "2026-10-03"


def wypelnij(dziennik) -> None:
    """Ruch jednego dnia: dwóch gości z Polski (jeden z wyszukiwarki, dwie strony), jeden z USA, Googlebot, skaner i błędy 404."""
    t = POCZATEK
    dopisz(
        dziennik,
        *czlowiek(t, ip="91.201.1.1", uri="/", odsylacz="https://www.google.pl/"), linia(t + 120, ip="91.201.1.1", uri="/cennik"),
        *czlowiek(t + 10, ip="91.201.1.2", uri="/", agent=CHROME_TELEFON, jezyk="en-US"), *czlowiek(t + 3600, ip="91.201.1.2", uri="/", agent=CHROME_TELEFON, jezyk="en-US"),
        *czlowiek(t + 20, ip="8.8.8.8", uri="/kontakt"), linia(t + 30, ip="91.201.1.1", uri="/nie-ma", status=404, typ=""),
        linia(t + 40, ip="66.249.66.1", agent=GOOGLEBOT, uri="/"), linia(t + 41, ip="198.51.100.9", uri="/.env", status=404, typ=""),
        *czlowiek(t + 50, ip="91.201.1.3", host="panel.example.pl", uri="/logowanie"),
        *czlowiek(t + 60, ip="91.201.1.4", host="test.example.pl", uri="/"),
    )


class TestNormalizacji(unittest.TestCase):
    def test_okresy(self) -> None:
        teraz = POCZATEK + 3600  # 2026-10-03 04:20 czasu polskiego
        self.assertEqual(q.okres_dni("dzis", None, None, teraz), (DZIEN, DZIEN))
        self.assertEqual(q.okres_dni("wczoraj", None, None, teraz), ("2026-10-02", "2026-10-02"))
        self.assertEqual(q.okres_dni("7", None, None, teraz), ("2026-09-27", DZIEN))
        self.assertEqual(q.okres_dni("30", None, None, teraz), ("2026-09-04", DZIEN))
        self.assertEqual(q.okres_dni("90", None, None, teraz), ("2026-07-06", DZIEN))
        self.assertEqual(q.okres_dni("wlasny", "2026-09-01", "2026-09-10", teraz), ("2026-09-01", "2026-09-10"))

    def test_niepoprawne_dane(self) -> None:
        przypadki = [
            {"okres": "tydzien"}, {"okres": "wlasny"}, {"okres": "wlasny", "od": "2026-09-10", "do": "2026-09-01"}, {"okres": "wlasny", "od": "2026-13-01", "do": "2026-13-02"},
            {"okres": "wlasny", "od": "2000-01-01", "do": "2026-09-01"}, {"grupa": "wszyscy"}, {"witryna": "../etc/passwd"}, {"kto": "kosmici"}, {"strona": 0}, {"strona": "2"},
            {"na_stronie": 7}, {"strona": 1000, "na_stronie": 25}, {"q": 5},
        ]
        for dane in przypadki:
            with self.subTest(dane=dane), self.assertRaises(BladAkcji) as kontekst:
                q.normalizuj(dane, POCZATEK)
            self.assertEqual(kontekst.exception.kod, "dane-niepoprawne")

    def test_domyslne_wartosci(self) -> None:
        wynik = q.normalizuj({}, POCZATEK)
        self.assertEqual((wynik["okres"], wynik["grupa"], wynik["kto"], wynik["strona"], wynik["na_stronie"], wynik["od"], wynik["do"]), ("7", "witryny", "ludzie", 1, 25, "2026-09-27", DZIEN))


class TestZapytan(PodstawaOdwiedzin):
    def setUp(self) -> None:
        super().setUp()
        wypelnij(self.dziennik)
        self.baza_wiz = self.baza()
        self.zbieracz(self.baza_wiz, self.geo()).cykl()
        self.zegar.teraz = float(POCZATEK + 3600)

    def przeglad(self, **parametry) -> dict:
        normalne = q.normalizuj({"okres": "dzis", **parametry}, self.zegar.teraz)
        return q.przeglad(self.baza_wiz.polaczenie, normalne, self.zegar.teraz, 90)

    def test_liczby_ludzi_i_robotow(self) -> None:
        wynik = self.przeglad()
        self.assertEqual(wynik["witryny"], ["example.pl", "www.example.pl"])
        # Ludzie: trzy wizyty z odsłonami (91.201.1.1 z dwiema stronami, dwie wizyty telefonu po przerwie, gość z USA).
        self.assertEqual({k: wynik["ludzie"][k] for k in ("wizyty", "odslony", "goscie", "odbicia", "bledy")}, {"wizyty": 4, "odslony": 5, "goscie": 3, "odbicia": 3, "bledy": 1})
        self.assertEqual((wynik["ludzie"]["czas_s"], wynik["ludzie"]["czas_n"]), (120, 1))
        self.assertEqual({k: wynik["roboty"][k] for k in ("wizyty", "odslony", "bledy")}, {"wizyty": 1, "odslony": 1, "bledy": 1})
        # Skaner z samymi błędami to próba, a nie wizyta robota.
        self.assertEqual(wynik["roboty"]["proby"], {"wizyty": 1, "bledy": 1})
        self.assertEqual(wynik["niepewni"]["wizyty"], 0)

    def test_zestawienia(self) -> None:
        wynik = self.przeglad()
        listy = wynik["listy"]
        self.assertEqual(listy["kraj"], [{"klucz": "PL", "wizyty": 3, "odslony": 4}, {"klucz": "US", "wizyty": 1, "odslony": 1}])
        self.assertEqual(listy["miasto"][0], {"klucz": "PL|Warsaw", "wizyty": 3, "odslony": 4})
        self.assertEqual(listy["zrodlo"][0]["klucz"], "bezpośrednio|")
        self.assertIn({"klucz": "wyszukiwarka|Google", "wizyty": 1, "odslony": 2}, listy["zrodlo"])
        self.assertEqual({p["klucz"]: p["wizyty"] for p in listy["urzadzenie"]}, {"komputer": 2, "telefon": 2})
        self.assertEqual([p["klucz"] for p in listy["strona"]][:2], ["/", "/cennik"])
        self.assertEqual(listy["blad404"], [{"klucz": "/nie-ma", "wizyty": 1, "odslony": 1}])
        self.assertEqual([p["klucz"] for p in listy["jezyk"]], ["pl", "en"])
        self.assertEqual({p["klucz"] for p in wynik["listy_roboty"]["robot"]}, {"Googlebot"})
        self.assertEqual(wynik["listy_roboty"]["proby_robot"], [{"klucz": "Skaner podatności", "wizyty": 1, "odslony": 0, "bledy": 1}])
        self.assertEqual(wynik["listy_roboty"]["blad404"], [{"klucz": "/.env", "wizyty": 1, "odslony": 1}])

    def test_wykres_godzinowy_i_dzienny(self) -> None:
        godzinowy = self.przeglad()["szereg"]
        self.assertEqual(godzinowy["krok"], "godzina")
        self.assertEqual(len(godzinowy["punkty"]), 24)
        self.assertEqual([p["t"] for p in godzinowy["punkty"]], [f"{DZIEN} {g:02d}" for g in range(24)])
        self.assertEqual(sum(p["ludzie"]["wizyty"] for p in godzinowy["punkty"]), 4)
        self.assertEqual(sum(p["roboty"]["wizyty"] for p in godzinowy["punkty"]), 1)
        dzienny = self.przeglad(okres="7")["szereg"]
        self.assertEqual((dzienny["krok"], len(dzienny["punkty"])), ("dzien", 7))
        self.assertEqual(dzienny["punkty"][-1]["t"], DZIEN)
        self.assertEqual(dzienny["punkty"][-1]["ludzie"], {"wizyty": 4, "odslony": 5})
        self.assertEqual(dzienny["punkty"][0]["ludzie"], {"wizyty": 0, "odslony": 0})

    def test_polaczenie_odczytu_innego_procesu_ma_te_same_pragmy_co_baza(self) -> None:
        polaczenie = baza_modul.polaczenie_odczytu(self.baza_wiz.sciezka)
        self.addCleanup(polaczenie.close)
        self.assertEqual(polaczenie.execute("PRAGMA temp_store").fetchone()[0], 2)
        self.assertEqual(polaczenie.execute("PRAGMA cache_size").fetchone()[0], -16000)
        self.assertEqual(q.nastepny_dzien(DZIEN), "2026-10-04")

    def test_grupy_i_wybrana_witryna(self) -> None:
        self.assertEqual(self.przeglad(grupa="uslugi")["ludzie"]["wizyty"], 1)
        self.assertEqual(self.przeglad(grupa="wszystkie")["ludzie"]["wizyty"], 5)
        self.assertEqual(self.przeglad(grupa="testowe")["ludzie"]["wizyty"], 1)
        self.assertEqual(self.przeglad(witryna="panel.example.pl")["witryny"], ["panel.example.pl"])
        self.assertEqual(self.przeglad(witryna="nie-ma.example.pl")["ludzie"]["wizyty"], 0)

    def test_unikalni_goscie_dla_dni_starszych_niz_przechowywanie_to_suma_dzienna(self) -> None:
        conn = self.baza_wiz.polaczenie
        teraz = self.zegar.teraz + 120 * 86400
        wynik = q._unikalni_ludzie(conn, ["example.pl"], DZIEN, DZIEN, teraz, 90)
        self.assertEqual(wynik, 3)
        conn.execute("DELETE FROM wizyty")
        conn.commit()
        self.assertEqual(q._unikalni_ludzie(conn, ["example.pl"], DZIEN, DZIEN, teraz, 90), 3)
        self.assertEqual(q._unikalni_ludzie(conn, ["example.pl"], DZIEN, DZIEN, self.zegar.teraz, 90), 0)

    def test_lista_wizyt_filtry_i_stronicowanie(self) -> None:
        def lista(**p) -> dict:
            return q.wizyty(self.baza_wiz.polaczenie, q.normalizuj({"okres": "dzis", **p}, self.zegar.teraz), "danaco-nexus")
        wszystkie = lista()
        self.assertEqual(wszystkie["razem"], 4)
        self.assertEqual([w["poczatek"] for w in wszystkie["wizyty"]], sorted((w["poczatek"] for w in wszystkie["wizyty"]), reverse=True))
        self.assertTrue(all(w["id"].startswith("danaco-nexus:") for w in wszystkie["wizyty"]))
        self.assertEqual({w["ip"] for w in lista(kraj="Polska")["wizyty"]}, {"91.201.1.1", "91.201.1.2"})
        self.assertEqual({w["ip"] for w in lista(kraj="us")["wizyty"]}, {"8.8.8.8"})
        self.assertEqual(lista(miasto="Warszawa")["razem"], 3)
        self.assertEqual(lista(miasto="Mountain")["razem"], 1)
        self.assertEqual(lista(ip="91.201.1.1")["razem"], 1)
        self.assertEqual(lista(ip="91.201.")["razem"], 3)
        self.assertEqual(lista(ip="1.1")["razem"], 0)
        self.assertEqual(lista(zrodlo="google")["razem"], 1)
        self.assertEqual(lista(sciezka="cennik")["razem"], 1)
        self.assertEqual(lista(q="orange")["razem"], 3)
        self.assertEqual(lista(q="Mountain View")["razem"], 1)
        self.assertEqual(lista(q="Stany")["razem"], 1)
        roboty = lista(kto="roboty")
        self.assertEqual((roboty["razem"], {w["robot"] for w in roboty["wizyty"]}), (1, {"Googlebot"}))
        proby = lista(kto="proby")
        self.assertEqual((proby["razem"], {w["robot"] for w in proby["wizyty"]}), (1, {"Skaner podatności"}))
        self.assertEqual(lista(kto="wszyscy")["razem"], 6)
        self.assertEqual(lista(witryna="panel.example.pl")["razem"], 1)
        self.assertEqual(lista(na_stronie=25, q="%")["razem"], 0)
        druga = lista(strona=2, na_stronie=25)
        self.assertEqual(len(druga["wizyty"]), 4)  # pierwsze strona * na_stronie pozycji do scalenia
        scalona = q.scal_wizyty([wszystkie], 1, 25)
        self.assertEqual((scalona["razem"], len(scalona["wizyty"])), (4, 4))
        self.assertEqual(q.scal_wizyty([wszystkie], 2, 25)["wizyty"], [])

    def test_robot_potwierdzony_i_pola_wizyty(self) -> None:
        roboty = q.wizyty(self.baza_wiz.polaczenie, q.normalizuj({"okres": "dzis", "kto": "roboty"}, self.zegar.teraz), "danaco-nexus")["wizyty"]
        googlebot = next(w for w in roboty if w["robot"] == "Googlebot")
        self.assertEqual((googlebot["rodzaj_robota"], googlebot["robot_potwierdzony"], googlebot["kraj"], googlebot["firma"]), ("wyszukiwarka", None, "US", "Google LLC"))
        self.assertEqual((googlebot["kraj_nazwa"], googlebot["miasto_nazwa"]), ("Stany Zjednoczone", "Mountain View"))
        polak = q.wizyty(self.baza_wiz.polaczenie, q.normalizuj({"okres": "dzis", "ip": "91.201.1.1"}, self.zegar.teraz), "x")["wizyty"][0]
        self.assertEqual((polak["kraj_nazwa"], polak["miasto_nazwa"]), ("Polska", "Warszawa"))

    def test_szczegoly_wizyty(self) -> None:
        wizyty = q.wizyty(self.baza_wiz.polaczenie, q.normalizuj({"okres": "dzis", "ip": "91.201.1.1"}, self.zegar.teraz), "danaco-nexus")["wizyty"]
        numer = int(wizyty[0]["id"].split(":")[1])
        szczegoly = q.wizyta(self.baza_wiz.polaczenie, numer, "danaco-nexus")["wizyta"]
        self.assertEqual((szczegoly["jezyk"], szczegoly["jezyk_nazwa"]), ("pl", "polski"))
        self.assertEqual([(o["sciezka"], o["blad"]) for o in szczegoly["odslony"]], [("/", False), ("/nie-ma", True), ("/cennik", False)])
        self.assertEqual((szczegoly["czas_s"], szczegoly["wejscie"], szczegoly["wyjscie"], szczegoly["ucieto"], szczegoly["zrodlo"]), (120, "/", "/cennik", False, "Google"))
        self.assertIn("Chrome", szczegoly["agent"])
        with self.assertRaises(BladAkcji) as kontekst:
            q.wizyta(self.baza_wiz.polaczenie, 99999, "danaco-nexus")
        self.assertEqual(kontekst.exception.kod, "nie-ma")

    def test_lista_witryn(self) -> None:
        wynik = q.witryny(self.baza_wiz.polaczenie, "danaco-nexus")
        przez_nazwe = {w["host"]: w for w in wynik["witryny"]}
        self.assertEqual((przez_nazwe["example.pl"]["grupa"], przez_nazwe["example.pl"]["ma_dane"]), ("witryny", True))
        self.assertEqual((przez_nazwe["www.example.pl"]["ma_dane"], przez_nazwe["panel.example.pl"]["grupa"], przez_nazwe["test.example.pl"]["grupa"]), (False, "uslugi", "testowe"))
        self.assertTrue(wynik["historia_wczytana"])

    def test_scalanie_przegladow_dwoch_serwerow(self) -> None:
        a = self.przeglad(grupa="wszystkie")
        b = self.przeglad(witryna="panel.example.pl")
        scalony = q.scal_przeglad([a, b])
        self.assertEqual(scalony["ludzie"]["wizyty"], a["ludzie"]["wizyty"] + b["ludzie"]["wizyty"])
        self.assertEqual(scalony["witryny"], sorted(set(a["witryny"]) | set(b["witryny"])))
        self.assertEqual({p["klucz"]: p["wizyty"] for p in scalony["listy"]["kraj"]}["PL"], 3 + 1 + 1)
        self.assertEqual(sum(p["ludzie"]["wizyty"] for p in scalony["szereg"]["punkty"]), scalony["ludzie"]["wizyty"])

    def test_nazwy_pozycji_po_polsku(self) -> None:
        przypadki = {
            ("kraj", "PL"): "Polska", ("kraj", "?"): "Nieznany kraj", ("kraj", "ZZ"): "ZZ", ("miasto", "PL|Warsaw"): "Warszawa, Polska", ("miasto", "PL|Warsaw (Praga-Północ)"): "Warszawa (Praga-Północ), Polska",
            ("miasto", "US|Mountain View"): "Mountain View, Stany Zjednoczone", ("miasto", "PL|?"): "Nieznane miasto, Polska", ("miasto", "?|?"): "Nieznane miejsce",
            ("firma", "16276|OVH SAS"): "OVH SAS (AS16276)", ("firma", "0|"): "Nieznany dostawca", ("zrodlo", "bezpośrednio|"): "Wejście bezpośrednie",
            ("zrodlo", "wyszukiwarka|Google"): "Google (wyszukiwarka)", ("zrodlo_typ", "serwis społecznościowy"): "Serwisy społecznościowe", ("urzadzenie", "telefon"): "Telefon",
            ("jezyk", "pl"): "polski", ("jezyk", "?"): "Nieznany", ("jezyk", "xx"): "xx", ("blad_status", "404"): "404 — nie znaleziono", ("blad_status", "418"): "418",
            ("strona", "/cennik"): "/cennik",
        }
        for (wymiar, klucz), oczekiwana in przypadki.items():
            self.assertEqual(q.nazwa_pozycji(wymiar, klucz), oczekiwana, (wymiar, klucz))
        wynik = q.scal_przeglad([self.przeglad(grupa="wszystkie")])
        self.assertEqual(wynik["listy"]["kraj"][0]["nazwa"], "Polska")
        self.assertEqual(wynik["listy"]["miasto"][0]["nazwa"], "Warszawa, Polska")
        self.assertTrue(all("nazwa" in p for lista in wynik["listy_roboty"].values() for p in lista))

    def test_scalanie_witryn_wybiera_serwer_z_danymi(self) -> None:
        pusty = {"ok": True, "serwer": "danaco-server", "historia_wczytana": False, "ostatni_cykl": None,
                 "witryny": [{"host": "example.pl", "grupa": "witryny", "serwer": "danaco-server", "pierwszy": None, "ostatni": None, "ma_dane": False}]}
        wynik = q.scal_witryny([pusty, q.witryny(self.baza_wiz.polaczenie, "danaco-nexus")])
        przez_nazwe = {w["host"]: w for w in wynik["witryny"]}
        self.assertEqual(przez_nazwe["example.pl"]["serwer"], "danaco-nexus")
        self.assertFalse(wynik["historia_wczytana"])

    def test_pusty_przeglad_ma_ten_sam_ksztalt(self) -> None:
        pusty = q.pusty_przeglad(DZIEN, DZIEN, "powód")
        pelny = self.przeglad()
        self.assertEqual(set(pusty), set(pelny) | {"powod"})
        self.assertEqual(set(pusty["listy"]), set(pelny["listy"]))
        self.assertEqual(len(q.scal_przeglad([pelny, pusty])["szereg"]["punkty"]), 24)

    def test_wstrzykniecie_w_filtrach_jest_nieszkodliwe(self) -> None:
        for wartosc in ("' OR 1=1 --", "%", "_", "\\", "a" * 500):
            with self.subTest(wartosc=wartosc):
                wynik = q.wizyty(self.baza_wiz.polaczenie, q.normalizuj({"okres": "dzis", "q": wartosc, "miasto": wartosc, "zrodlo": wartosc, "sciezka": wartosc}, self.zegar.teraz), "x")
                self.assertEqual(wynik["razem"], 0)
        self.assertEqual(self.baza_wiz.polaczenie.execute("SELECT COUNT(*) FROM wizyty").fetchone()[0], 8)

    def test_zestawienia_stron_i_bledow_sortuja_sie_po_odslonach_a_reszta_po_odwiedzinach(self) -> None:
        polaczenie = self.baza_wiz.polaczenie
        polaczenie.execute("DELETE FROM agregaty")
        for dzien, wymiar, wartosc, wizyty, odslony in (
            (DZIEN, "strona", "/rzadko-ale-gleboko", 1, 9), (DZIEN, "strona", "/czesto-plytko", 5, 5),
            (DZIEN, "blad404", "/jeden-gosc", 1, 7), (DZIEN, "blad404", "/wielu-gosci", 4, 4),
            (DZIEN, "blad_status", "500", 1, 8), (DZIEN, "blad_status", "404", 3, 3),
            (DZIEN, "wejscie", "/a", 1, 9), (DZIEN, "wejscie", "/b", 5, 5),
        ):
            polaczenie.execute(
                "INSERT INTO agregaty (dzien, witryna, ludzie, wymiar, wartosc, wizyty, odslony) VALUES (?, 'example.pl', 1, ?, ?, ?, ?)", (dzien, wymiar, wartosc, wizyty, odslony),
            )
        polaczenie.commit()
        listy = self.przeglad()["listy"]
        self.assertEqual([p["klucz"] for p in listy["strona"]], ["/rzadko-ale-gleboko", "/czesto-plytko"])
        self.assertEqual([p["klucz"] for p in listy["blad404"]], ["/jeden-gosc", "/wielu-gosci"])
        self.assertEqual([p["klucz"] for p in listy["blad_status"]], ["500", "404"])
        self.assertEqual([p["klucz"] for p in listy["wejscie"]], ["/b", "/a"])

    def test_scalanie_dwoch_serwerow_zachowuje_kolejnosc_po_odslonach(self) -> None:
        def przeglad(strony: dict[str, tuple[int, int]]) -> dict:
            wynik = q.pusty_przeglad(DZIEN, DZIEN, "x")
            wynik["listy"]["strona"] = [{"klucz": k, "wizyty": w, "odslony": o} for k, (w, o) in strony.items()]
            return wynik
        scalony = q.scal_przeglad([przeglad({"/a": (1, 5), "/b": (3, 3)}), przeglad({"/a": (1, 5), "/c": (4, 4)})])
        self.assertEqual([(p["klucz"], p["odslony"]) for p in scalony["listy"]["strona"]], [("/a", 10), ("/c", 4), ("/b", 3)])

    def test_strona_glowna_i_index_html_z_dawnych_agregatow_to_jedna_pozycja(self) -> None:
        polaczenie = self.baza_wiz.polaczenie
        polaczenie.execute("DELETE FROM agregaty")
        for wartosc, wizyty, odslony in (("/", 4, 6), ("/index.html", 2, 3), ("/blog/", 1, 1), ("/blog/index.html", 1, 2), ("/inna.html", 1, 1)):
            for wymiar in ("strona", "wejscie"):
                polaczenie.execute(
                    "INSERT INTO agregaty (dzien, witryna, ludzie, wymiar, wartosc, wizyty, odslony) VALUES (?, 'example.pl', 1, ?, ?, ?, ?)", (DZIEN, wymiar, wartosc, wizyty, odslony),
                )
        polaczenie.commit()
        listy = self.przeglad()["listy"]
        for wymiar in ("strona", "wejscie"):
            self.assertEqual([(p["klucz"], p["wizyty"], p["odslony"]) for p in listy[wymiar]], [("/", 6, 9), ("/blog/", 2, 3), ("/inna.html", 1, 1)], wymiar)

    def test_witryny_obok_siebie_z_informacja_o_braku_dziennika(self) -> None:
        wynik = self.przeglad(grupa="wszystkie")
        po = {w["host"]: w for w in wynik["po_witrynach"]}
        self.assertEqual(set(po), {"example.pl", "www.example.pl", "panel.example.pl"})
        self.assertEqual({k: po["example.pl"][k] for k in ("wizyty", "goscie", "odslony", "ma_dane")}, {"wizyty": 4, "goscie": 3, "odslony": 5, "ma_dane": True})
        self.assertEqual({k: po["panel.example.pl"][k] for k in ("wizyty", "goscie", "odslony", "ma_dane")}, {"wizyty": 1, "goscie": 1, "odslony": 1, "ma_dane": True})
        self.assertEqual({k: po["www.example.pl"][k] for k in ("wizyty", "goscie", "odslony", "ma_dane")}, {"wizyty": 0, "goscie": 0, "odslony": 0, "ma_dane": False})
        self.assertEqual([w["host"] for w in wynik["po_witrynach"]], ["example.pl", "panel.example.pl", "www.example.pl"])
        self.assertEqual(po["example.pl"]["roboty"], 1)

    def test_zestawienie_witryn_robi_stala_liczbe_zapytan_i_zgadza_sie_z_liczeniem_osobnym(self) -> None:
        zapytania = []
        polaczenie = self.baza_wiz.polaczenie
        lista = ["example.pl", "www.example.pl", "panel.example.pl", "test.example.pl", "nie-ma.example.pl"]
        polaczenie.set_trace_callback(zapytania.append)
        wynik = q.po_witrynach(polaczenie, lista, DZIEN, DZIEN, self.zegar.teraz, 90)
        polaczenie.set_trace_callback(None)
        self.assertLessEqual(len(zapytania), 6)
        for w in wynik:
            ludzie = q._sumy_razem(polaczenie, [w["host"]], DZIEN, DZIEN, 1)
            self.assertEqual((w["wizyty"], w["odslony"], w["goscie"]), (ludzie["wizyty"], ludzie["odslony"], q._unikalni_ludzie(polaczenie, [w["host"]], DZIEN, DZIEN, self.zegar.teraz, 90)), w["host"])
        starsze = q.po_witrynach(polaczenie, ["example.pl"], DZIEN, DZIEN, self.zegar.teraz + 120 * 86400, 90)
        self.assertEqual((starsze[0]["wizyty"], starsze[0]["goscie"]), (4, 3))

    def test_scalanie_witryn_dwoch_serwerow_sumuje_i_zachowuje_znacznik_dziennika(self) -> None:
        a = {**q.pusty_przeglad(DZIEN, DZIEN, "x"), "po_witrynach": [
            {"host": "a.pl", "wizyty": 2, "goscie": 1, "odslony": 3, "roboty": 0, "ma_dane": False}, {"host": "b.pl", "wizyty": 5, "goscie": 4, "odslony": 6, "roboty": 1, "ma_dane": True}]}
        b = {**q.pusty_przeglad(DZIEN, DZIEN, "x"), "po_witrynach": [{"host": "a.pl", "wizyty": 1, "goscie": 1, "odslony": 1, "roboty": 2, "ma_dane": True}]}
        scalone = q.scal_przeglad([a, b])["po_witrynach"]
        self.assertEqual(scalone, [
            {"host": "b.pl", "wizyty": 5, "goscie": 4, "odslony": 6, "roboty": 1, "niepewni": 0, "ma_dane": True, "grupa": "uslugi", "nadrzedna": None, "dolaczone": []},
            {"host": "a.pl", "wizyty": 3, "goscie": 2, "odslony": 4, "roboty": 2, "niepewni": 0, "ma_dane": True, "grupa": "uslugi", "nadrzedna": None, "dolaczone": []},
        ])

    def test_poprzedni_okres_ma_te_sama_dlugosc_i_konczy_sie_dzien_przed_poczatkiem(self) -> None:
        self.assertEqual(q.poprzedni_okres("2026-10-03", "2026-10-03"), ("2026-10-02", "2026-10-02"))
        self.assertEqual(q.poprzedni_okres("2026-09-27", "2026-10-03"), ("2026-09-20", "2026-09-26"))
        self.assertEqual(q.poprzedni_okres("2026-03-01", "2026-03-31"), ("2026-01-29", "2026-02-28"))

    def test_przeglad_zawiera_poprzedni_okres_z_liczbami_i_wykresem(self) -> None:
        polaczenie = self.baza_wiz.polaczenie
        polaczenie.execute(
            "INSERT INTO agregaty (dzien, witryna, ludzie, wymiar, wartosc, wizyty, odslony, goscie) VALUES ('2026-10-02', 'example.pl', 1, 'razem', '', 7, 11, 6)",
        )
        polaczenie.execute(
            "INSERT INTO agregaty (dzien, witryna, ludzie, wymiar, wartosc, wizyty, odslony, goscie) VALUES ('2026-10-02', 'example.pl', 1, 'godzina', '10', 7, 11, 6)",
        )
        polaczenie.commit()
        wynik = self.przeglad()
        poprzedni = wynik["poprzedni"]
        self.assertEqual((poprzedni["od"], poprzedni["do"]), ("2026-10-02", "2026-10-02"))
        self.assertEqual((poprzedni["ludzie"]["wizyty"], poprzedni["ludzie"]["odslony"]), (7, 11))
        self.assertEqual(len(poprzedni["szereg"]["punkty"]), len(wynik["szereg"]["punkty"]))
        self.assertEqual(poprzedni["szereg"]["punkty"][10]["ludzie"], {"wizyty": 7, "odslony": 11})
        siedem = self.przeglad(okres="7")
        self.assertEqual((siedem["poprzedni"]["od"], siedem["poprzedni"]["do"]), ("2026-09-20", "2026-09-26"))
        self.assertEqual(len(siedem["poprzedni"]["szereg"]["punkty"]), 7)
        scalony = q.scal_przeglad([wynik, wynik])
        self.assertEqual(scalony["poprzedni"]["ludzie"]["wizyty"], 14)
        self.assertEqual(scalony["poprzedni"]["szereg"]["punkty"][10]["ludzie"]["wizyty"], 14)

    def test_teraz_na_stronach_to_ludzie_z_ostatnich_30_minut(self) -> None:
        def teraz(moment: float, **p) -> dict:
            return q.teraz_na_stronach(self.baza_wiz.polaczenie, q.normalizuj({"okres": "dzis", **p}, moment), moment, "danaco-nexus")
        wynik = teraz(POCZATEK + 3600)
        self.assertEqual((wynik["okno_min"], wynik["razem"], wynik["goscie"]), (30, 1, 1))
        self.assertEqual([w["ip"] for w in wynik["wizyty"]], ["91.201.1.2"])
        self.assertEqual(wynik["wizyty"][0]["koniec"], POCZATEK + 3600)
        wynik = teraz(POCZATEK + 100)
        self.assertEqual(wynik["razem"], 4)
        self.assertEqual([w["koniec"] for w in wynik["wizyty"]], sorted((w["koniec"] for w in wynik["wizyty"]), reverse=True))
        self.assertTrue(all(w["robot"] is None for w in wynik["wizyty"]))
        self.assertEqual(teraz(POCZATEK + 100, grupa="uslugi")["razem"], 1)
        self.assertEqual(teraz(POCZATEK + 100, witryna="nie-ma.example.pl")["razem"], 0)
        self.assertEqual(teraz(POCZATEK + 100 * 86400)["razem"], 0)

    def test_scalanie_teraz_sumuje_serwery_i_obcina_liste(self) -> None:
        def wizyty(prefiks: str, ile: int) -> dict:
            return {"ok": True, "razem": ile, "goscie": ile, "wizyty": [{"id": f"{prefiks}:{i}", "koniec": 1000 + i} for i in range(ile)]}
        scalone = q.scal_teraz([wizyty("a", 15), wizyty("b", 15)])
        self.assertEqual((scalone["razem"], scalone["goscie"], len(scalone["wizyty"])), (30, 30, q.MAKS_WIZYT_TERAZ))
        self.assertEqual(scalone["wizyty"][0]["koniec"], 1014)
        self.assertEqual(q.scal_teraz([q.puste_teraz("powód")])["powody"], ["powód"])

    def test_chrome_komputer_w_zestawieniu_systemow(self) -> None:
        systemy = {p["klucz"]: p["wizyty"] for p in self.przeglad()["listy"]["system"]}
        self.assertEqual(systemy, {"Windows": 2, "Android": 2})


if __name__ == "__main__":
    unittest.main()
