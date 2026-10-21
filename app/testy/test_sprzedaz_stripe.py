import json
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic import sales_stripe as stripe
from danaco_diagnostic.sales_stripe import BladStripe, KlientStripe, pobierz_dane, wczytaj_klucz

from .sprzedaz_pomoc import (
    KLUCZ_OGRANICZONY_PRODUKCYJNY,
    KLUCZ_OGRANICZONY_TESTOWY,
    KLUCZ_PELNY_PRODUKCYJNY,
    AtrapaStripe,
    czas,
    oplata,
    zapisz_klucz,
)


class TestKlucz(unittest.TestCase):
    def setUp(self) -> None:
        self.katalog = Path(tempfile.mkdtemp(prefix="sprzedaz-klucz-"))

    def test_klucz_ograniczony_testowy_jest_rozpoznany_z_trybem(self) -> None:
        klucz = wczytaj_klucz(zapisz_klucz(self.katalog, KLUCZ_OGRANICZONY_TESTOWY))
        self.assertEqual((klucz.tryb, klucz.ograniczony), ("test", True))

    def test_klucz_ograniczony_produkcyjny_ma_tryb_live(self) -> None:
        klucz = wczytaj_klucz(zapisz_klucz(self.katalog, KLUCZ_OGRANICZONY_PRODUKCYJNY))
        self.assertEqual((klucz.tryb, klucz.ograniczony), ("live", True))

    def test_klucz_pelny_jest_odrzucany_bez_zgody(self) -> None:
        with self.assertRaises(BladStripe) as w:
            wczytaj_klucz(zapisz_klucz(self.katalog, KLUCZ_PELNY_PRODUKCYJNY))
        self.assertEqual(w.exception.kod, "stripe-klucz-pelny")
        self.assertNotIn(KLUCZ_PELNY_PRODUKCYJNY, w.exception.komunikat)

    def test_klucz_pelny_po_zgodzie_jest_oznaczony_jako_nieograniczony(self) -> None:
        klucz = wczytaj_klucz(zapisz_klucz(self.katalog, KLUCZ_PELNY_PRODUKCYJNY), dopusc_klucz_pelny=True)
        self.assertEqual((klucz.tryb, klucz.ograniczony), ("live", False))

    def test_brak_pliku_i_zly_ksztalt(self) -> None:
        with self.assertRaises(BladStripe) as brak:
            wczytaj_klucz(self.katalog / "nie-ma")
        self.assertEqual(brak.exception.kod, "stripe-brak-klucza")
        for tresc in ("", "pk_live_" + "a" * 24, "rk_test_krotki", "cokolwiek"):
            with self.subTest(tresc=tresc), self.assertRaises(BladStripe) as zly:
                wczytaj_klucz(zapisz_klucz(self.katalog, tresc, "inny"))
            self.assertEqual(zly.exception.kod, "stripe-klucz-niepoprawny")

    def test_wartosc_klucza_nie_wychodzi_z_obiektu(self) -> None:
        klucz = wczytaj_klucz(zapisz_klucz(self.katalog, KLUCZ_OGRANICZONY_TESTOWY))
        self.assertNotIn(KLUCZ_OGRANICZONY_TESTOWY, repr(klucz))
        self.assertNotIn(KLUCZ_OGRANICZONY_TESTOWY, str(klucz))
        self.assertNotIn(KLUCZ_OGRANICZONY_TESTOWY, repr(KlientStripe(klucz, AtrapaStripe())))

    def test_oczyszczanie_tekstu_z_ksztaltu_klucza(self) -> None:
        tekst = f"Invalid API Key provided: {KLUCZ_PELNY_PRODUKCYJNY} i {KLUCZ_OGRANICZONY_TESTOWY}"
        czysty = stripe.oczysc_tekst(tekst)
        self.assertNotIn("sk_live_", czysty)
        self.assertNotIn("rk_test_", czysty)


class TestKlient(unittest.TestCase):
    def setUp(self) -> None:
        katalog = Path(tempfile.mkdtemp(prefix="sprzedaz-klient-"))
        self.klucz = wczytaj_klucz(zapisz_klucz(katalog, KLUCZ_OGRANICZONY_TESTOWY))
        self.uspienia: list[float] = []

    def klient(self, atrapa: AtrapaStripe) -> KlientStripe:
        return KlientStripe(self.klucz, atrapa, uspij=self.uspienia.append)

    def test_zapytanie_ma_naglowek_wersji_i_autoryzacji_ale_nie_klucz_w_adresie(self) -> None:
        atrapa = AtrapaStripe()
        self.klient(atrapa).pobierz("/v1/charges", {"created": {"gte": 123}, "expand": ["data.invoice", "data.customer"], "limit": 100})
        sciezka, naglowki, zapytanie = atrapa.zapytania[0]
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
        atrapa = AtrapaStripe(rozmiar_strony=3)
        wiersze, obcieto = self.klient(atrapa).lista("/v1/charges", {"created": {"gte": czas(60)}})
        self.assertEqual(len(wiersze), 10)
        self.assertFalse(obcieto)
        self.assertEqual(len(atrapa.zapytania), 4)

    def test_lista_zaznacza_obciecie_po_limicie_stron(self) -> None:
        wiersze, obcieto = self.klient(AtrapaStripe(rozmiar_strony=3)).lista("/v1/charges", {"created": {"gte": czas(60)}}, maks_stron=2)
        self.assertEqual((len(wiersze), obcieto), (6, True))

    def test_ponawia_429_z_przerwa_a_potem_zwraca_dane(self) -> None:
        odpowiedzi = [(429, b'{"error": {"message": "slow down"}}'), (503, b"{}"), (200, b'{"data": [{"id": "x"}], "has_more": false}')]

        def transport(adres: str, naglowki: dict[str, str], limit: float) -> tuple[int, bytes]:
            return odpowiedzi.pop(0)

        wiersze, _ = KlientStripe(self.klucz, transport, uspij=self.uspienia.append).lista("/v1/charges")
        self.assertEqual(wiersze, [{"id": "x"}])
        self.assertEqual(len(self.uspienia), 2)

    def test_odmowa_stripe_nie_zdradza_klucza_w_komunikacie(self) -> None:
        atrapa = AtrapaStripe()
        atrapa.odmowa_dla = {"/v1/charges"}
        with self.assertRaises(BladStripe) as w:
            self.klient(atrapa).pobierz("/v1/charges")
        self.assertEqual(w.exception.kod, "stripe-odmowa")
        self.assertNotIn("rk_test_", w.exception.komunikat)

    def test_zepsuta_odpowiedz_to_blad_stripe(self) -> None:
        for status, tresc in ((200, b"to nie jest json"), (200, b"[1, 2]"), (500, b"<html>")):
            with self.subTest(status=status), self.assertRaises(BladStripe):
                KlientStripe(self.klucz, lambda a, n, l, s=status, t=tresc: (s, t), uspij=lambda _: None).pobierz("/v1/charges")


class TestPobieranieDanych(unittest.TestCase):
    def setUp(self) -> None:
        katalog = Path(tempfile.mkdtemp(prefix="sprzedaz-dane-"))
        self.klucz = wczytaj_klucz(zapisz_klucz(katalog, KLUCZ_OGRANICZONY_TESTOWY))

    def test_pobiera_oplaty_zwroty_subskrypcje_i_produkty(self) -> None:
        atrapa = AtrapaStripe()
        odczyt = pobierz_dane(KlientStripe(self.klucz, atrapa), czas(70))
        self.assertEqual((len(odczyt.oplaty), len(odczyt.zwroty), len(odczyt.subskrypcje)), (10, 2, 4))
        self.assertEqual(odczyt.produkty["prod_nexus_pro"], "Nexus Pro")
        self.assertEqual(odczyt.bledy, [])
        sciezki = [z[0] for z in atrapa.zapytania]
        self.assertEqual(sorted(set(sciezki)), ["/v1/charges", "/v1/products", "/v1/refunds", "/v1/subscriptions"])
        oplaty = next(z for z in atrapa.zapytania if z[0] == "/v1/charges")[2]
        self.assertEqual(oplaty["expand[]"], ["data.invoice", "data.customer"])

    def test_brak_uprawnienia_do_zasobu_pobocznego_to_ostrzezenie_a_nie_przerwanie(self) -> None:
        atrapa = AtrapaStripe()
        atrapa.odmowa_dla = {"/v1/refunds"}
        odczyt = pobierz_dane(KlientStripe(self.klucz, atrapa), czas(70))
        self.assertEqual(odczyt.zwroty, [])
        self.assertEqual(len(odczyt.oplaty), 10)
        self.assertTrue(any(b.startswith("zwroty:") for b in odczyt.bledy))
        self.assertNotIn("rk_test_", " ".join(odczyt.bledy))

    def test_brak_uprawnienia_do_oplat_przerywa(self) -> None:
        atrapa = AtrapaStripe()
        atrapa.odmowa_dla = {"/v1/charges"}
        with self.assertRaises(BladStripe) as w:
            pobierz_dane(KlientStripe(self.klucz, atrapa), czas(70))
        self.assertEqual(w.exception.kod, "stripe-odmowa")

    def test_pusta_lista_to_pusty_odczyt(self) -> None:
        odczyt = pobierz_dane(KlientStripe(self.klucz, AtrapaStripe(oplaty=[])), czas(70))
        self.assertEqual(odczyt.oplaty, [])
        self.assertTrue(oplata("ch_x", czas(1), 100)["id"])


if __name__ == "__main__":
    unittest.main()
