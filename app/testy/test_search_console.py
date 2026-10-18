import base64
import importlib
import json
import os
import sys
import unittest
import urllib.parse
from typing import Any
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from danaco_diagnostic import search_console as sc
from danaco_diagnostic.odwiedziny_baza import Baza
from danaco_diagnostic.search_console import BladSearchConsole, Klient, KontoUslugi, Pobieranie
from danaco_diagnostic.ustawienia import SearchConsole

from .podstawa import FalszywyZegar, PrzypadekZKatalogiem

TERAZ = 1791000000.0  # 2026-10-03


def odkoduj(czesc: str) -> bytes:
    return base64.urlsafe_b64decode(czesc + "=" * (-len(czesc) % 4))


class PodstawaKonta(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.klucz_prywatny = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = self.klucz_prywatny.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
        self.plik_klucza = self.katalog / "search-console.json"
        self.plik_klucza.write_text(json.dumps({
            "type": "service_account", "client_email": "usluga@projekt.iam.gserviceaccount.com", "private_key": pem, "token_uri": "https://oauth2.example/token",
        }), encoding="utf-8")
        os.chmod(self.plik_klucza, 0o600)
        self.zegar = FalszywyZegar(TERAZ)
        self.zadania: list[tuple[str, str, dict[str, str], bytes | None]] = []
        self.odpowiedzi: dict[tuple[str, str], Any] = {}

    def transport(self, metoda: str, adres: str, naglowki: dict[str, str], tresc: bytes | None) -> tuple[int, bytes]:
        self.zadania.append((metoda, adres, naglowki, tresc))
        odpowiedz = self.odpowiedzi.get((metoda, adres.split("?")[0]))
        if callable(odpowiedz):
            odpowiedz = odpowiedz(tresc)
        if odpowiedz is None:
            return 404, b"{}"
        status, dane = odpowiedz
        return status, json.dumps(dane).encode() if not isinstance(dane, bytes) else dane

    def konto(self) -> KontoUslugi:
        self.odpowiedzi[("POST", "https://oauth2.example/token")] = (200, {"access_token": "token-1", "expires_in": 3600})
        return KontoUslugi(self.plik_klucza, self.transport, self.zegar)


class TestKonta(PodstawaKonta):
    def test_jwt_rs256_ma_poprawny_podpis_i_roszczenia(self) -> None:
        jwt = KontoUslugi(self.plik_klucza, self.transport, self.zegar).zlozony_jwt(TERAZ)
        naglowek, roszczenia, podpis = jwt.split(".")
        self.assertEqual(json.loads(odkoduj(naglowek)), {"alg": "RS256", "typ": "JWT"})
        dane = json.loads(odkoduj(roszczenia))
        self.assertEqual(dane, {"iss": "usluga@projekt.iam.gserviceaccount.com", "scope": sc.ZAKRES, "aud": "https://oauth2.example/token", "iat": int(TERAZ), "exp": int(TERAZ) + 3600})
        self.klucz_prywatny.public_key().verify(odkoduj(podpis), f"{naglowek}.{roszczenia}".encode(), padding.PKCS1v15(), hashes.SHA256())

    def test_token_jest_wymieniany_i_pamietany_do_wygasniecia(self) -> None:
        konto = self.konto()
        self.assertEqual(konto.token(), "token-1")
        self.assertEqual(konto.token(), "token-1")
        self.assertEqual(len(self.zadania), 1)
        metoda, adres, naglowki, tresc = self.zadania[0]
        formularz = urllib.parse.parse_qs(tresc.decode())
        self.assertEqual((metoda, adres, formularz["grant_type"]), ("POST", "https://oauth2.example/token", ["urn:ietf:params:oauth:grant-type:jwt-bearer"]))
        self.assertEqual(naglowki["Content-Type"], "application/x-www-form-urlencoded")
        self.zegar.przesun(3600 - 60)
        self.assertEqual(konto.token(), "token-1")
        self.assertEqual(len(self.zadania), 2)

    def test_bledy_klucza_i_odmowa_google(self) -> None:
        brak = KontoUslugi(self.katalog / "brak.json", self.transport, self.zegar)
        with self.assertRaisesRegex(BladSearchConsole, "Nie można odczytać"):
            brak.token()
        niepelny = self.katalog / "niepelny.json"
        niepelny.write_text(json.dumps({"client_email": "a@b"}), encoding="utf-8")
        with self.assertRaisesRegex(BladSearchConsole, "wymaganych pól"):
            KontoUslugi(niepelny, self.transport, self.zegar).token()
        zepsuty = self.katalog / "zepsuty.json"
        zepsuty.write_text(json.dumps({"client_email": "a@b", "private_key": "nie klucz", "token_uri": "https://x"}), encoding="utf-8")
        with self.assertRaisesRegex(BladSearchConsole, "nieczytelny"):
            KontoUslugi(zepsuty, self.transport, self.zegar).token()
        self.odpowiedzi[("POST", "https://oauth2.example/token")] = (400, {"error": "invalid_grant", "error_description": "tajny szczegół"})
        with self.assertRaises(BladSearchConsole) as kontekst:
            KontoUslugi(self.plik_klucza, self.transport, self.zegar).token()
        self.assertIn("400", str(kontekst.exception))
        self.assertNotIn("tajny", str(kontekst.exception))

    def test_tresc_klucza_nie_trafia_do_komunikatow(self) -> None:
        self.odpowiedzi[("POST", "https://oauth2.example/token")] = (500, b"<html>")
        with self.assertRaises(BladSearchConsole) as kontekst:
            KontoUslugi(self.plik_klucza, self.transport, self.zegar).token()
        pem = json.loads(self.plik_klucza.read_text())["private_key"]
        self.assertNotIn(pem.splitlines()[1], str(kontekst.exception))


class TestKlienta(PodstawaKonta):
    def test_lista_witryn_bez_niezweryfikowanych(self) -> None:
        self.odpowiedzi[("GET", f"{sc.ADRES_API}/sites")] = (200, {"siteEntry": [
            {"siteUrl": "sc-domain:a.pl", "permissionLevel": "siteOwner"}, {"siteUrl": "https://b.pl/", "permissionLevel": "siteUnverifiedUser"},
            {"siteUrl": "sc-domain:c.pl", "permissionLevel": "siteFullUser"},
        ]})
        klient = Klient(self.konto(), self.transport)
        self.assertEqual(klient.witryny(), ["sc-domain:a.pl", "sc-domain:c.pl"])
        self.assertEqual(self.zadania[-1][2]["Authorization"], "Bearer token-1")

    def test_brak_dostepu_i_blad_serwera(self) -> None:
        klient = Klient(self.konto(), self.transport)
        with self.assertRaises(BladSearchConsole) as kontekst:
            klient.witryny()
        self.assertTrue(kontekst.exception.brak_dostepu)
        self.odpowiedzi[("GET", f"{sc.ADRES_API}/sites")] = (503, {})
        with self.assertRaises(BladSearchConsole) as kontekst:
            klient.witryny()
        self.assertFalse(kontekst.exception.brak_dostepu)

    def test_stronicowanie_wynikow(self) -> None:
        adres = f"{sc.ADRES_API}/sites/{urllib.parse.quote('sc-domain:a.pl', safe='')}/searchAnalytics/query"
        strony = [[{"keys": ["2026-09-01"], "clicks": 1}, {"keys": ["2026-09-02"], "clicks": 2}], [{"keys": ["2026-09-03"], "clicks": 3}]]

        def odpowiedz(tresc: bytes | None):
            zadanie = json.loads(tresc)
            self.assertEqual((zadanie["dimensions"], zadanie["rowLimit"], zadanie["dataState"]), (["date"], 2, "final"))
            return 200, {"rows": strony[zadanie["startRow"] // 2]}
        self.odpowiedzi[("POST", adres)] = odpowiedz
        with mock.patch.object(sc, "WIERSZY_NA_STRONE", 2):
            wiersze = Klient(self.konto(), self.transport).wiersze("sc-domain:a.pl", "2026-09-01", "2026-09-03", ("date",))
        self.assertEqual([w["clicks"] for w in wiersze], [1, 2, 3])


class FalszywyKlient:
    def __init__(self) -> None:
        self.dostepne = ["sc-domain:a.pl", "https://b.pl/"]
        self.wywolania: list[tuple[str, str, str, tuple[str, ...]]] = []
        self.blad: dict[str, BladSearchConsole] = {}

    def witryny(self) -> list[str]:
        return list(self.dostepne)

    def wiersze(self, wlasciwosc: str, od: str, do: str, wymiary: tuple[str, ...]) -> list[dict[str, Any]]:
        self.wywolania.append((wlasciwosc, od, do, wymiary))
        if wlasciwosc in self.blad:
            raise self.blad[wlasciwosc]
        dzien = do
        if wymiary == ("date",):
            return [{"keys": [dzien], "clicks": 10, "impressions": 100, "ctr": 0.1, "position": 5.0}]
        if wymiary == ("date", "query"):
            return [{"keys": [dzien, "kancelaria"], "clicks": 6, "impressions": 40, "position": 2.0}, {"keys": [dzien, "adwokat"], "clicks": 4, "impressions": 60, "position": 7.0}]
        if wymiary == ("date", "page"):
            return [{"keys": [dzien, "https://a.pl/"], "clicks": 10, "impressions": 100, "position": 5.0}]
        if wymiary == ("date", "country"):
            return [{"keys": [dzien, "pol"], "clicks": 9, "impressions": 90, "position": 5.0}, {"keys": [dzien, "usa"], "clicks": 1, "impressions": 10, "position": 5.0}]
        return [{"keys": [dzien, "MOBILE"], "clicks": 7, "impressions": 70, "position": 5.0}, {"keys": [dzien, "DESKTOP"], "clicks": 3, "impressions": 30, "position": 5.0}]


class TestPobierania(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.baza = Baza(self.katalog / "dane")
        self.addCleanup(self.baza.zamknij)
        self.zegar = FalszywyZegar(TERAZ)
        self.klient = FalszywyKlient()
        patch = mock.patch("danaco_diagnostic.search_console.dziennik")
        patch.start()
        self.addCleanup(patch.stop)

    def pobieranie(self, **pola: Any) -> Pobieranie:
        return Pobieranie(self.baza, SearchConsole(self.katalog / "k.json", **pola), self.klient, self.zegar)

    def test_pierwsze_pobranie_siega_wstecz_do_16_miesiecy_z_opoznieniem(self) -> None:
        pobranie = self.pobieranie()
        self.assertTrue(pobranie.potrzebne())
        zapisane = pobranie.odswiez()
        self.assertGreater(zapisane, 0)
        pierwsze = self.klient.wywolania[0]
        self.assertEqual(pierwsze[0], "sc-domain:a.pl")
        self.assertEqual(pierwsze[1], "2025-06-04")  # 2026-10-03 minus 486 dni
        ostatnie = max(w[2] for w in self.klient.wywolania)
        self.assertEqual(ostatnie, "2026-09-30")  # dziś minus 3 dni opóźnienia
        # Zakres dzielony na porcje, każda z pięcioma zapytaniami o wymiary.
        porcje = len({(w[1], w[2]) for w in self.klient.wywolania if w[0] == "sc-domain:a.pl"})
        self.assertEqual(len(self.klient.wywolania), porcje * 5 * 2)
        stany = {w["wlasciwosc"]: (w["dostep"], w["od"], w["do_dnia"], w["blad"]) for w in self.baza.polaczenie.execute("SELECT * FROM gsc_stan")}
        self.assertEqual(stany["sc-domain:a.pl"], (1, "2025-06-04", "2026-09-30", None))

    def test_kolejne_pobranie_odswieza_tylko_ostatnie_dni(self) -> None:
        pobranie = self.pobieranie()
        pobranie.odswiez()
        self.klient.wywolania.clear()
        self.zegar.przesun(2 * 3600)
        self.assertFalse(pobranie.potrzebne())
        self.zegar.przesun(19 * 3600)
        self.assertTrue(pobranie.potrzebne())
        pobranie.odswiez()
        self.assertEqual({(w[1], w[2]) for w in self.klient.wywolania}, {("2026-09-23", "2026-10-01")})

    def test_bez_nowych_dni_nic_nie_pobiera(self) -> None:
        pobranie = self.pobieranie(uzupelnienie_dni=2)
        self.assertEqual(pobranie.odswiez(), 0)
        self.assertEqual(self.klient.wywolania, [])

    def test_wlasciwosci_z_ustawien_i_blad_jednej_nie_zatrzymuje_pozostalych(self) -> None:
        self.klient.blad["sc-domain:a.pl"] = BladSearchConsole("Konto usługi nie ma dostępu do tej właściwości (kod 403).", brak_dostepu=True)
        pobranie = self.pobieranie()
        pobranie.odswiez()
        stany = {w["wlasciwosc"]: (w["dostep"], w["blad"]) for w in self.baza.polaczenie.execute("SELECT wlasciwosc, dostep, blad FROM gsc_stan")}
        self.assertEqual(stany["sc-domain:a.pl"][0], 0)
        self.assertIn("403", stany["sc-domain:a.pl"][1])
        self.assertEqual(stany["https://b.pl/"], (1, None))
        self.assertFalse(pobranie.potrzebne())
        self.zegar.przesun(3700)
        self.assertTrue(pobranie.potrzebne())

    def test_blad_listy_witryn_jest_zapisany(self) -> None:
        klient = mock.Mock()
        klient.witryny.side_effect = BladSearchConsole("Google odrzucił logowanie konta usługi (kod 400).")
        pobranie = Pobieranie(self.baza, SearchConsole(self.katalog / "k.json"), klient, self.zegar)
        self.assertEqual(pobranie.odswiez(), 0)
        self.assertIn("400", self.baza.polaczenie.execute("SELECT wartosc FROM meta WHERE klucz = 'gsc_blad'").fetchone()[0])
        self.assertFalse(pobranie.potrzebne())
        self.zegar.przesun(3700)
        self.assertTrue(pobranie.potrzebne())

    def test_zestawienie_dla_strony(self) -> None:
        self.pobieranie(uzupelnienie_dni=10).odswiez()
        wynik = sc.zestawienie(self.baza.polaczenie, {"od": "2026-09-24", "do": "2026-09-30"})
        self.assertTrue(wynik["ok"])
        self.assertEqual([w["wlasciwosc"] for w in wynik["wlasciwosci"]], ["https://b.pl/", "sc-domain:a.pl"])
        razem = wynik["razem"]
        self.assertEqual((razem["klikniecia"], razem["wyswietlenia"]), (10 * 2 * 1, 100 * 2))  # jedna porcja: dzień końcowy, dwie właściwości
        self.assertAlmostEqual(razem["ctr"], 0.1)
        self.assertAlmostEqual(razem["pozycja"], 5.0)
        self.assertEqual(len(wynik["szereg"]), 7)
        self.assertEqual(wynik["szereg"][-1]["klikniecia"], 20)
        self.assertEqual(wynik["szereg"][0], {"dzien": "2026-09-24", "klikniecia": 0, "wyswietlenia": 0, "ctr": 0.0, "pozycja": None})
        zapytania = wynik["listy"]["zapytanie"]
        self.assertEqual([z["klucz"] for z in zapytania], ["kancelaria", "adwokat"])
        self.assertAlmostEqual(zapytania[0]["pozycja"], 2.0)
        self.assertAlmostEqual(zapytania[1]["ctr"], 4 / 60)
        self.assertEqual([(k["klucz"], k["nazwa"]) for k in wynik["listy"]["kraj"]], [("pol", "Polska"), ("usa", "Stany Zjednoczone")])
        self.assertEqual([(u["klucz"], u["nazwa"]) for u in wynik["listy"]["urzadzenie"]], [("MOBILE", "Telefon"), ("DESKTOP", "Komputer")])
        self.assertEqual(wynik["listy"]["strona"][0]["nazwa"], "a.pl/")
        jedna = sc.zestawienie(self.baza.polaczenie, {"od": "2026-09-24", "do": "2026-09-30", "wlasciwosc": "sc-domain:a.pl"})
        self.assertEqual(jedna["razem"]["klikniecia"], 10)

    def test_zestawienie_bez_danych(self) -> None:
        wynik = sc.zestawienie(self.baza.polaczenie, {"od": "2026-09-24", "do": "2026-09-30"})
        self.assertEqual((wynik["wlasciwosci"], wynik["razem"], wynik["szereg"], wynik["listy"]), ([], None, [], {}))



class TestBezBibliotekiCryptography(PodstawaKonta):
    def test_modul_importuje_sie_bez_biblioteki_a_podpis_zglasza_czytelny_brak(self) -> None:
        # `usluga` importuje `odwiedziny`, a ten Search Console: serwer bez biblioteki (i bez Search Console) musi wystartować (A06-04, D-12).
        nazwa = "danaco_diagnostic.domeny.odwiedziny.search_console"
        pakiet = sys.modules["danaco_diagnostic.domeny.odwiedziny"]
        obecny = pakiet.search_console
        brak = {m: None for m in ("cryptography", "cryptography.hazmat", "cryptography.hazmat.primitives", "cryptography.hazmat.primitives.asymmetric")}
        try:
            with mock.patch.dict(sys.modules, brak):
                del sys.modules[nazwa]
                swiezy = importlib.import_module(nazwa)
                konto = swiezy.KontoUslugi(self.plik_klucza, self.transport, self.zegar)
                with self.assertRaises(swiezy.BladSearchConsole) as kontekst:
                    konto.zlozony_jwt(TERAZ)
        finally:
            pakiet.search_console = obecny
        self.assertIn("python3-cryptography", str(kontekst.exception))
        self.assertEqual(self.zadania, [], "bez podpisu nie ma żadnego żądania do Google")


if __name__ == "__main__":
    unittest.main()
