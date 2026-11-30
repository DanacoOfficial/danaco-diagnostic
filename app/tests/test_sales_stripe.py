# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import sales_stripe as stripe
from danaco_diagnostic.sales_stripe import BladStripe, KlientStripe, pobierz_dane, wczytaj_klucz

from .sales_helpers import (
    KLUCZ_OGRANICZONY_PRODUKCYJNY,
    KLUCZ_OGRANICZONY_TESTOWY,
    KLUCZ_PELNY_PRODUKCYJNY,
    MockStripe,
    czas,
    oplata,
    zapisz_klucz,
)


class TestKlucz(unittest.TestCase):
    def setUp(self) -> None:
        self.katalog = Path(tempfile.mkdtemp(prefix="sales-klucz-"))
        self.addCleanup(shutil.rmtree, self.katalog, ignore_errors=True)

    def test_klucz_ograniczony_testowy_jest_rozpoznany_z_trybem(self) -> None:
        klucz = wczytaj_klucz(zapisz_klucz(self.katalog, KLUCZ_OGRANICZONY_TESTOWY))
        self.assertEqual((klucz.tryb, klucz.ograniczony), ("test", True))

    def test_klucz_ograniczony_produkcyjny_ma_tryb_live(self) -> None:
        klucz = wczytaj_klucz(zapisz_klucz(self.katalog, KLUCZ_OGRANICZONY_PRODUKCYJNY))
        self.assertEqual((klucz.tryb, klucz.ograniczony), ("live", True))

    def test_klucz_pelny_jest_odrzucany_bez_zgody(self) -> None:
        with self.assertRaises(BladStripe) as w:
            wczytaj_klucz(zapisz_klucz(self.katalog, KLUCZ_PELNY_PRODUKCYJNY))
        self.assertEqual(w.exception.kod, "stripe-full-key")
        self.assertNotIn(KLUCZ_PELNY_PRODUKCYJNY, w.exception.komunikat)

    def test_klucz_pelny_po_zgodzie_jest_oznaczony_jako_nieograniczony(self) -> None:
        klucz = wczytaj_klucz(zapisz_klucz(self.katalog, KLUCZ_PELNY_PRODUKCYJNY), dopusc_klucz_pelny=True)
        self.assertEqual((klucz.tryb, klucz.ograniczony), ("live", False))

    def test_brak_pliku_i_zly_ksztalt(self) -> None:
        with self.assertRaises(BladStripe) as brak:
            wczytaj_klucz(self.katalog / "nie-ma")
        self.assertEqual(brak.exception.kod, "stripe-no-key")
        for tresc in ("", "pk_live_" + "a" * 24, "rk_test_krotki", "cokolwiek"):
            with self.subTest(tresc=tresc), self.assertRaises(BladStripe) as zly:
                wczytaj_klucz(zapisz_klucz(self.katalog, tresc, "inny"))
            self.assertEqual(zly.exception.kod, "stripe-bad-key")

    def test_wartosc_klucza_nie_wychodzi_z_obiektu(self) -> None:
        klucz = wczytaj_klucz(zapisz_klucz(self.katalog, KLUCZ_OGRANICZONY_TESTOWY))
        self.assertNotIn(KLUCZ_OGRANICZONY_TESTOWY, repr(klucz))
        self.assertNotIn(KLUCZ_OGRANICZONY_TESTOWY, str(klucz))
        self.assertNotIn(KLUCZ_OGRANICZONY_TESTOWY, repr(KlientStripe(klucz, MockStripe())))

    def test_oczyszczanie_tekstu_z_ksztaltu_klucza(self) -> None:
        tekst = f"Invalid API Key provided: {KLUCZ_PELNY_PRODUKCYJNY} i {KLUCZ_OGRANICZONY_TESTOWY}"
        czysty = stripe.oczysc_tekst(tekst)
        self.assertNotIn("sk_live_", czysty)
        self.assertNotIn("rk_test_", czysty)


class TestZapora(unittest.TestCase):
    """Twarda kontrola żądania: klucz jest pełny, więc do sieci nie może wyjść nic poza GET z listy ścieżek."""

    def setUp(self) -> None:
        katalog = Path(tempfile.mkdtemp(prefix="sales-zapora-"))
        self.addCleanup(shutil.rmtree, katalog, ignore_errors=True)
        self.klucz = wczytaj_klucz(zapisz_klucz(katalog, KLUCZ_PELNY_PRODUKCYJNY), dopusc_klucz_pelny=True)
        self.mock = MockStripe()
        self.klient = KlientStripe(self.klucz, self.mock, uspij=lambda _: None)

    def test_inne_metody_nigdy_nie_wychodza(self) -> None:
        for metoda in ("POST", "DELETE", "PUT", "PATCH", "get", "HEAD", ""):
            with self.subTest(metoda=metoda), self.assertRaises(BladStripe) as w:
                self.klient.pobierz("/v1/charges", None, metoda)
            self.assertEqual(w.exception.kod, "stripe-forbidden")
        self.assertEqual(self.mock.zapytania, [])
        self.assertEqual(self.klient.liczba_zapytan, 0)

    def test_sciezki_spoza_listy_nigdy_nie_wychodza(self) -> None:
        zle = ["/v1/charges/ch_1/capture", "/v1/charges/ch_1/refund", "/v1/refunds/re_1/cancel", "/v1/customers/cus_1/sources", "/v1/payouts", "/v1/transfers", "/v1/accounts",
               "/v1/account", "/v1/balance", "/v1/checkout/sessions", "/v1/webhook_endpoints", "/v1/api_keys", "/v1/files", "/v1/charges/search", "/v1/charges/../payouts",
               "/v1/charges/..%2fpayouts", "/v1/chargesX", "/v1", "/", "", "v1/charges", "//v1/charges", "/v1/charges#x", "/v1/charges/", "/v1/charges/ch 1",
               "/V1/charges", "/v2/charges", "@evil.example/v1/charges", ".evil.example/v1/charges", "/v1/charges\n/v1/payouts"]
        for sciezka in zle:
            with self.subTest(sciezka=sciezka), self.assertRaises(BladStripe) as w:
                self.klient.pobierz(sciezka)
            self.assertEqual(w.exception.kod, "stripe-forbidden")
        self.assertEqual(self.mock.zapytania, [])

    def test_wszystkie_dozwolone_sciezki_przechodza_jako_get(self) -> None:
        for nazwa in stripe.DOZWOLONE_SCIEZKI:
            self.mock.tabele["/v1/" + nazwa] = []
            self.klient.pobierz("/v1/" + nazwa)
            self.mock.tabele["/v1/" + nazwa + "/obj_123"] = []
            self.klient.pobierz("/v1/" + nazwa + "/obj_123")
        self.assertEqual(len(self.mock.zapytania), 2 * len(stripe.DOZWOLONE_SCIEZKI))
        self.assertEqual(stripe.DOZWOLONE_SCIEZKI, ("charges", "refunds", "customers", "subscriptions", "invoices", "products", "prices", "balance_transactions", "payment_intents"))

    def test_zapora_sprawdza_koncowy_adres(self) -> None:
        for adres in ("https://api.stripe.com/v1/charges", "https://api.stripe.com/v1/charges/ch_1"):
            stripe.sprawdz_zadanie("GET", adres)
        zle = ["http://api.stripe.com/v1/charges", "https://api.stripe.com.evil.example/v1/charges", "https://evil.example/v1/charges", "https://user@api.stripe.com/v1/charges",
               "https://api.stripe.com:444/v1/charges", "https://api.stripe.com/v1/charges#x", "https://api.stripe.com/v1/payouts", "ftp://api.stripe.com/v1/charges"]
        for adres in zle:
            with self.subTest(adres=adres), self.assertRaises(BladStripe):
                stripe.sprawdz_zadanie("GET", adres)

    def test_domyslny_transport_ma_wlasna_zapore(self) -> None:
        with mock.patch("danaco_diagnostic.sales_stripe._wyslij_get") as wysylka:
            for metoda_adres in ("https://api.stripe.com/v1/payouts", "https://evil.example/v1/charges", "http://api.stripe.com/v1/charges"):
                with self.subTest(adres=metoda_adres), self.assertRaises(BladStripe):
                    stripe.transport_http(metoda_adres, {"Authorization": "Bearer x"}, 5.0)
            wysylka.assert_not_called()
            wysylka.return_value = (200, b"{}")
            stripe.transport_http("https://api.stripe.com/v1/charges", {"Authorization": "Bearer x"}, 5.0)
            wysylka.assert_called_once()

    def test_przekierowania_nie_sa_wykonywane(self) -> None:
        przekierowanie = stripe._BezPrzekierowan()
        self.assertIsNone(przekierowanie.redirect_request(mock.Mock(), None, 302, "Found", {}, "https://evil.example/"))

    def test_klucz_nie_wycieka_do_bledow_ani_dziennika(self) -> None:
        for proba in (lambda: self.klient.pobierz("/v1/payouts"), lambda: self.klient.pobierz("/v1/charges", None, "POST")):
            with self.assertRaises(BladStripe) as w:
                proba()
            self.assertNotIn("sk_live", w.exception.komunikat)
            self.assertNotIn(KLUCZ_PELNY_PRODUKCYJNY, str(w.exception) + repr(w.exception.dodatkowe))
        dziennik_tekst = "\n".join(str(r) for r in (repr(self.klucz), str(self.klucz), repr(self.klient.__dict__.get("_klucz"))))
        self.assertNotIn(KLUCZ_PELNY_PRODUKCYJNY, dziennik_tekst)

    def test_zly_plik_klucza_nie_cytuje_zawartosci(self) -> None:
        katalog = Path(tempfile.mkdtemp(prefix="sales-zly-"))
        self.addCleanup(shutil.rmtree, katalog, ignore_errors=True)
        sciezka = zapisz_klucz(katalog, "sk_live_krotki! " + KLUCZ_PELNY_PRODUKCYJNY + " cos", "inny")
        with self.assertRaises(BladStripe) as w:
            wczytaj_klucz(sciezka, dopusc_klucz_pelny=True)
        self.assertEqual(w.exception.kod, "stripe-bad-key")
        self.assertNotIn("sk_live", w.exception.komunikat)

    def test_plik_z_kluczem_i_innymi_wierszami(self) -> None:
        katalog = Path(tempfile.mkdtemp(prefix="sales-wiersze-"))
        self.addCleanup(shutil.rmtree, katalog, ignore_errors=True)
        sciezka = zapisz_klucz(katalog, "# komentarz\nSTRIPE_KEY=" + KLUCZ_PELNY_PRODUKCYJNY + "\nwhsec_cokolwiek", "env")
        klucz = wczytaj_klucz(sciezka, dopusc_klucz_pelny=True)
        self.assertEqual((klucz.tryb, klucz.ograniczony), ("live", False))

    def test_brak_dostepu_do_pliku_daje_komunikat_o_danaco_config(self) -> None:
        with mock.patch("pathlib.Path.read_text", side_effect=PermissionError(13, "Permission denied")), self.assertRaises(BladStripe) as w:
            wczytaj_klucz(Path("/etc/danaco/secrets/x/stripe-key"), dopusc_klucz_pelny=True)
        self.assertEqual(w.exception.kod, "stripe-no-key")
        self.assertIn("danaco-config", w.exception.komunikat)


class TestKlient(unittest.TestCase):
    def setUp(self) -> None:
        katalog = Path(tempfile.mkdtemp(prefix="sales-klient-"))
        self.addCleanup(shutil.rmtree, katalog, ignore_errors=True)
        self.klucz = wczytaj_klucz(zapisz_klucz(katalog, KLUCZ_OGRANICZONY_TESTOWY))
        self.uspienia: list[float] = []

    def klient(self, mock: MockStripe) -> KlientStripe:
        return KlientStripe(self.klucz, mock, uspij=self.uspienia.append)

    def test_zapytanie_ma_naglowek_wersji_i_autoryzacji_ale_nie_klucz_w_adresie(self) -> None:
        mock = MockStripe()
        self.klient(mock).pobierz("/v1/charges", {"created": {"gte": 123}, "expand": ["data.invoice", "data.customer"], "limit": 100})
        sciezka, naglowki, zapytanie = mock.zapytania[0]
        self.assertEqual(sciezka, "/v1/charges")
        self.assertEqual(naglowki["Authorization"], "Bearer " + KLUCZ_OGRANICZONY_TESTOWY)
        self.assertEqual(naglowki["Stripe-Version"], stripe.WERSJA_API_DOMYSLNA)
        self.assertEqual(zapytanie["created[gte]"], ["123"])
        self.assertEqual(zapytanie["expand[]"], ["data.invoice", "data.customer"])
        self.assertNotIn(KLUCZ_OGRANICZONY_TESTOWY, json.dumps(zapytanie))

    def test_wysylane_sa_tylko_zadania_get(self) -> None:
        metody: list[str] = []

        def transport(adres: str, naglowki: dict[str, str], limit: float) -> tuple[int, bytes]:
            metody.append("GET")
            return 200, b'{"data": [], "has_more": false}'

        KlientStripe(self.klucz, transport).lista("/v1/refunds")
        self.assertEqual(metody, ["GET"])
        zrodlo = Path(stripe.__file__).read_text(encoding="utf-8")
        for zakazane in ('method="POST"', 'method="DELETE"', 'method="PUT"', "urlencode(dane", "data="):
            self.assertNotIn(zakazane, zrodlo)

    def test_lista_przechodzi_wszystkie_strony(self) -> None:
        mock = MockStripe(rozmiar_strony=3)
        wiersze, obcieto = self.klient(mock).lista("/v1/charges", {"created": {"gte": czas(60)}})
        self.assertEqual(len(wiersze), 10)
        self.assertFalse(obcieto)
        self.assertEqual(len(mock.zapytania), 4)

    def test_lista_zaznacza_obciecie_po_limicie_stron(self) -> None:
        wiersze, obcieto = self.klient(MockStripe(rozmiar_strony=3)).lista("/v1/charges", {"created": {"gte": czas(60)}}, maks_stron=2)
        self.assertEqual((len(wiersze), obcieto), (6, True))

    def test_ponawia_429_z_przerwa_a_potem_zwraca_dane(self) -> None:
        odpowiedzi = [(429, b'{"error": {"message": "slow down"}}'), (503, b"{}"), (200, b'{"data": [{"id": "x"}], "has_more": false}')]

        def transport(adres: str, naglowki: dict[str, str], limit: float) -> tuple[int, bytes]:
            return odpowiedzi.pop(0)

        wiersze, _ = KlientStripe(self.klucz, transport, uspij=self.uspienia.append).lista("/v1/charges")
        self.assertEqual(wiersze, [{"id": "x"}])
        self.assertEqual(len(self.uspienia), 2)

    def test_odmowa_stripe_nie_zdradza_klucza_w_komunikacie(self) -> None:
        mock = MockStripe()
        mock.odmowa_dla = {"/v1/charges"}
        with self.assertRaises(BladStripe) as w:
            self.klient(mock).pobierz("/v1/charges")
        self.assertEqual(w.exception.kod, "stripe-denied")
        self.assertNotIn("rk_test_", w.exception.komunikat)

    def test_zepsuta_odpowiedz_to_blad_stripe(self) -> None:
        for status, tresc in ((200, b"to nie jest json"), (200, b"[1, 2]"), (500, b"<html>")):
            with self.subTest(status=status), self.assertRaises(BladStripe):
                KlientStripe(self.klucz, lambda a, n, limit, s=status, t=tresc: (s, t), uspij=lambda _: None).pobierz("/v1/charges")


class TestPobieranieDanych(unittest.TestCase):
    def setUp(self) -> None:
        katalog = Path(tempfile.mkdtemp(prefix="sales-dane-"))
        self.addCleanup(shutil.rmtree, katalog, ignore_errors=True)
        self.klucz = wczytaj_klucz(zapisz_klucz(katalog, KLUCZ_OGRANICZONY_TESTOWY))

    def test_pobiera_oplaty_zwroty_subskrypcje_i_produkty(self) -> None:
        mock = MockStripe()
        odczyt = pobierz_dane(KlientStripe(self.klucz, mock), czas(70))
        self.assertEqual((len(odczyt.oplaty), len(odczyt.zwroty), len(odczyt.subskrypcje)), (10, 2, 4))
        self.assertEqual(odczyt.produkty["prod_nexus_pro"], "Nexus Pro")
        self.assertEqual(odczyt.bledy, [])
        sciezki = [z[0] for z in mock.zapytania]
        self.assertEqual(sorted(set(sciezki)), ["/v1/charges", "/v1/products", "/v1/refunds", "/v1/subscriptions"])
        oplaty = next(z for z in mock.zapytania if z[0] == "/v1/charges")[2]
        self.assertEqual(oplaty["expand[]"], ["data.invoice", "data.customer"])

    def test_brak_uprawnienia_do_zasobu_pobocznego_to_ostrzezenie_a_nie_przerwanie(self) -> None:
        mock = MockStripe()
        mock.odmowa_dla = {"/v1/refunds"}
        odczyt = pobierz_dane(KlientStripe(self.klucz, mock), czas(70))
        self.assertEqual(odczyt.zwroty, [])
        self.assertEqual(len(odczyt.oplaty), 10)
        self.assertTrue(any(b.startswith("zwroty:") for b in odczyt.bledy))
        self.assertNotIn("rk_test_", " ".join(odczyt.bledy))

    def test_brak_uprawnienia_do_oplat_przerywa(self) -> None:
        mock = MockStripe()
        mock.odmowa_dla = {"/v1/charges"}
        with self.assertRaises(BladStripe) as w:
            pobierz_dane(KlientStripe(self.klucz, mock), czas(70))
        self.assertEqual(w.exception.kod, "stripe-denied")

    def test_pusta_lista_to_pusty_odczyt(self) -> None:
        odczyt = pobierz_dane(KlientStripe(self.klucz, MockStripe(oplaty=[])), czas(70))
        self.assertEqual(odczyt.oplaty, [])
        self.assertTrue(oplata("ch_x", czas(1), 100)["id"])


if __name__ == "__main__":
    unittest.main()
