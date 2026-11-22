# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import subprocess
from unittest import mock

from danaco_diagnostic.server_files import Pobranie
from danaco_diagnostic.server_mail import PocztaSerwerow
from danaco_diagnostic.authentication import BladAkcji

from .test_server import PodstawaSerwera

TRASY_ODCZYTU = ("przeglad", "domena-dns", "foldery", "wiadomosci", "wiadomosc")
TRASY_ZMIAN = ("konto-utworz", "konto-haslo", "konto-limit", "alias-dodaj", "alias-usun", "konto-wlacz", "konto-usun", "domena-dodaj", "domena-usun")
TRASY_CLOUDFLARE = ("regula-dodaj", "regula-usun", "adres-dodaj", "adres-usun")


class PodstawaPoczty(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.poczta = mock.Mock(spec=PocztaSerwerow)
        self.usluga.zarzadzanie_poczta = self.poczta
        self.poczta.wykonaj.return_value = {"domeny": []}
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def dziennik_poczty(self) -> list[str]:
        return [tekst for _, tekst in self.wpisy if "akcja=poczta-" in tekst]


class TestSesjiPoczty(PodstawaPoczty):
    def test_kazda_trasa_wymaga_sesji_takze_od_narzedzi_lokalnych(self) -> None:
        sciezki = [("POST", "/api/poczta/" + o) for o in (*TRASY_ODCZYTU, *TRASY_ZMIAN, "zalacznik", "cloudflare")]
        sciezki += [("POST", "/api/poczta/cloudflare/" + o) for o in TRASY_CLOUDFLARE]
        for naglowki in ({}, {"Origin": "null"}):
            for metoda, sciezka in sciezki:
                with self.subTest(sciezka=sciezka, naglowki=naglowki):
                    status, _, dane = self.json(metoda, sciezka, {"id": "j"}, naglowki)
                    self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.poczta.odbierz_pobranie.side_effect = BladAkcji("token-niewazny", "Link do pobrania wygasł.")
        status, _, dane = self.json("GET", "/api/poczta/zalacznik/plik?t=zly")
        self.assertEqual((status, dane["kod"]), (403, "token-niewazny"))
        self.poczta.wykonaj.assert_not_called()
        self.poczta.cloudflare.assert_not_called()

    def test_obce_zrodlo_jest_odrzucone_z_wpisem_w_dzienniku(self) -> None:
        naglowki = {**self.naglowki, "Origin": "https://obca.example"}
        status, _, dane = self.json("POST", "/api/poczta/konto-usun", {"id": "j"}, naglowki)
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        self.poczta.wykonaj.assert_not_called()


class TestOdczytuPoczty(PodstawaPoczty):
    def test_odczyty_przekazuja_parametry_do_serwera_pocztowego(self) -> None:
        for operacja in TRASY_ODCZYTU:
            with self.subTest(operacja=operacja):
                self.poczta.wykonaj.reset_mock()
                status, _, dane = self.json("POST", "/api/poczta/" + operacja, {"konto": "j", "folder": "i1"}, self.naglowki)
                self.assertEqual((status, dane["ok"]), (200, True))
                self.poczta.wykonaj.assert_called_once_with(operacja, {"konto": "j", "folder": "i1"})
        wpisy = self.dziennik_poczty()
        self.assertEqual([w.split()[0] for w in wpisy], ["akcja=poczta-foldery", "akcja=poczta-wiadomosci", "akcja=poczta-wiadomosc"])
        self.assertTrue(all("konto" in w and "wynik=ok" in w for w in wpisy))

    def test_odczyt_cudzej_skrzynki_zapisuje_konto_i_wiadomosc_bez_tematu_i_tresci(self) -> None:
        self.poczta.wykonaj.return_value = {"temat": "TajnyTemat", "tekst": "TajnaTresc"}
        self.json("POST", "/api/poczta/wiadomosc", {"konto": "j", "id": "m1", "temat": "x"}, self.naglowki)
        wpis = self.dziennik_poczty()[0]
        self.assertIn('"wiadomosc":"m1"', wpis)
        self.assertNotIn("TajnyTemat", wpis + json.dumps(self.wpisy))
        self.assertNotIn("TajnaTresc", json.dumps(self.wpisy))
        self.poczta.wykonaj.side_effect = BladAkcji("konto-nieznane", "Nie ma takiego konta.")
        status, _, _ = self.json("POST", "/api/poczta/foldery", {"konto": "zzz"}, self.naglowki)
        self.assertEqual(status, 404)
        self.assertIn("wynik=blad:konto-nieznane", self.dziennik_poczty()[-1])

    def test_blad_serwera_pocztowego_ma_status_i_komunikat(self) -> None:
        for kod, status_http in (("stalwart-niedostepny", 502), ("konto-nieznane", 404), ("poczta-nieskonfigurowana", 503), ("domena-nieznana", 404)):
            with self.subTest(kod=kod):
                self.poczta.wykonaj.side_effect = BladAkcji(kod, "Opis.")
                status, _, dane = self.json("POST", "/api/poczta/przeglad", {}, self.naglowki)
                self.assertEqual((status, dane["kod"], dane["komunikat"]), (status_http, kod, "Opis."))

    def test_zalacznik_daje_jednorazowy_token_a_plik_idzie_strumieniem(self) -> None:
        self.poczta.token_zalacznika.return_value = "token-1"
        status, _, dane = self.json("POST", "/api/poczta/zalacznik", {"konto": "j", "blob": "blob1", "nazwa": "oferta.pdf", "typ": "application/pdf"}, self.naglowki)
        self.assertEqual((status, dane["token"]), (200, "token-1"))
        self.poczta.token_zalacznika.assert_called_once_with("127.0.0.1", "j", "blob1", "oferta.pdf", "application/pdf")
        proces = subprocess.Popen(["printf", "%%PDF-1.4"], stdout=subprocess.PIPE)
        self.poczta.odbierz_pobranie.return_value = Pobranie("danaco-server", "j/blob1", "127.0.0.1", 0.0, False, "zalacznik", {})
        self.poczta.otworz_pobranie.return_value = (proces, {"nazwa": "oferta ż.pdf", "rozmiar": 8, "typ": "application/pdf"})
        status, naglowki, tresc = self.zapytanie("GET", "/api/poczta/zalacznik/plik?t=token-1")
        self.assertEqual((status, tresc), (200, b"%PDF-1.4"))
        self.assertEqual(naglowki["content-type"], "application/octet-stream")
        self.assertTrue(naglowki["content-disposition"].startswith("attachment;"))
        self.assertIn("filename*=UTF-8''oferta%20%C5%BC.pdf", naglowki["content-disposition"])
        self.assertTrue(any("akcja=poczta-zalacznik" in t for _, t in self.wpisy))

    def test_zalacznik_bez_konta_i_bloba(self) -> None:
        status, _, dane = self.json("POST", "/api/poczta/zalacznik", {"konto": "j"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))


class TestZmianPoczty(PodstawaPoczty):
    def test_zmiana_trafia_do_dziennika_z_adresem_bez_hasla(self) -> None:
        self.poczta.wykonaj.return_value = {"id": "q", "adres": "nowy@danaco-core.pl", "haslo": "Tajne-Haslo-Do-Zobaczenia-Raz"}
        status, _, dane = self.json("POST", "/api/poczta/konto-utworz", {"nazwa": "nowy", "domena_id": "c", "haslo": "Wpisane-Haslo-12345"}, self.naglowki)
        self.assertEqual((status, dane["haslo"]), (200, "Tajne-Haslo-Do-Zobaczenia-Raz"))
        wpisy = self.dziennik_poczty()
        self.assertEqual(len(wpisy), 1)
        self.assertIn("akcja=poczta-konto-utworz", wpisy[0])
        self.assertIn("nowy@danaco-core.pl", wpisy[0])
        self.assertIn("wynik=ok", wpisy[0])
        wszystko = json.dumps(self.wpisy)
        for tajne in ("Tajne-Haslo-Do-Zobaczenia-Raz", "Wpisane-Haslo-12345"):
            self.assertNotIn(tajne, wszystko)

    def test_odmowa_jest_w_dzienniku_bez_hasla(self) -> None:
        self.poczta.wykonaj.side_effect = BladAkcji("konto-chronione", "To konto jest chronione.")
        status, _, dane = self.json("POST", "/api/poczta/konto-usun", {"id": "j", "haslo": "Sekret-Sekret-12"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (409, "konto-chronione"))
        wpis = self.dziennik_poczty()[0]
        self.assertIn("wynik=blad:konto-chronione", wpis)
        self.assertNotIn("Sekret-Sekret-12", json.dumps(self.wpisy))

    def test_wszystkie_zmiany_sa_dostepne_i_zapisywane(self) -> None:
        for operacja in TRASY_ZMIAN:
            with self.subTest(operacja=operacja):
                self.poczta.wykonaj.reset_mock()
                self.poczta.wykonaj.return_value = {"id": "j", "adres": "support@danaco-core.pl"}
                status, _, _ = self.json("POST", "/api/poczta/" + operacja, {"id": "j"}, self.naglowki)
                self.assertEqual(status, 200)
                self.assertEqual(self.poczta.wykonaj.call_args.args[0], operacja)
        self.assertEqual(len(self.dziennik_poczty()), len(TRASY_ZMIAN))

    def test_zla_metoda_i_nieznana_operacja(self) -> None:
        status, _, dane = self.json("GET", "/api/poczta/konto-usun")
        self.assertEqual(dane["kod"], "zla-metoda")
        status, _, dane = self.json("POST", "/api/poczta/nic", {}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (404, "nie-ma"))


class TestCloudflareWApi(PodstawaPoczty):
    def setUp(self) -> None:
        super().setUp()
        self.cf = mock.Mock()
        self.poczta.cloudflare.return_value = self.cf
        self.poczta.przeglad_cloudflare.return_value = {"dostepny": False, "kod": "cloudflare-brak-tokenu", "powod": "Brak tokenu.", "strefy": [], "adresy": []}

    def test_przeglad_bez_tokenu_to_stan(self) -> None:
        status, _, dane = self.json("POST", "/api/poczta/cloudflare", {}, self.naglowki)
        self.assertEqual((status, dane["dostepny"], dane["kod"]), (200, False, "cloudflare-brak-tokenu"))

    def test_zmiany_wywoluja_klienta_i_zapisuja_w_dzienniku(self) -> None:
        self.cf.regula_dodaj.return_value = {"regula": {"id": "r"}, "domena": "e-kancelaria.app"}
        status, _, _ = self.json("POST", "/api/poczta/cloudflare/regula-dodaj", {"strefa_id": "s" * 32, "adres": "a@e-kancelaria.app", "cele": ["x@example.pl"], "nazwa": "Biuro"}, self.naglowki)
        self.assertEqual(status, 200)
        self.cf.regula_dodaj.assert_called_once_with("s" * 32, "a@e-kancelaria.app", ["x@example.pl"], "Biuro")
        self.cf.regula_usun.return_value = {"regula": {"id": "r"}}
        self.json("POST", "/api/poczta/cloudflare/regula-usun", {"strefa_id": "s" * 32, "regula_id": "r" * 32}, self.naglowki)
        self.cf.regula_usun.assert_called_once_with("s" * 32, "r" * 32)
        self.cf.adres_dodaj.return_value = {"id": "1"}
        self.json("POST", "/api/poczta/cloudflare/adres-dodaj", {"konto_id": "k" * 32, "email": "x@example.pl"}, self.naglowki)
        self.cf.adres_dodaj.assert_called_once_with("k" * 32, "x@example.pl")
        self.cf.adres_usun.return_value = {"id": "1"}
        self.json("POST", "/api/poczta/cloudflare/adres-usun", {"konto_id": "k" * 32, "adres_id": "a" * 32}, self.naglowki)
        self.cf.adres_usun.assert_called_once_with("k" * 32, "a" * 32)
        akcje = self.dziennik_poczty()
        self.assertEqual(len(akcje), 4)
        self.assertTrue(all("wynik=ok" in a for a in akcje))
        self.assertIn("akcja=poczta-cloudflare-regula-dodaj", akcje[0])

    def test_odmowa_cloudflare_jest_w_dzienniku(self) -> None:
        self.cf.regula_usun.side_effect = BladAkcji("cloudflare-odmowa", "Token nie ma uprawnień.")
        status, _, dane = self.json("POST", "/api/poczta/cloudflare/regula-usun", {"strefa_id": "s" * 32, "regula_id": "r" * 32}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (502, "cloudflare-odmowa"))
        self.assertIn("wynik=blad:cloudflare-odmowa", self.dziennik_poczty()[0])
