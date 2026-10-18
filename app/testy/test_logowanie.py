import base64
import hashlib
import json
import secrets
from typing import Any
from unittest import mock

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from danaco_diagnostic import cbor, klucze_dostepu
from danaco_diagnostic.dziennik import Dziennik
from danaco_diagnostic.klucze_dostepu import b64url
from danaco_diagnostic.logowanie import Logowanie
from danaco_diagnostic.poczta import Poczta
from danaco_diagnostic.profil import Profil, maska_email
from danaco_diagnostic.ustawienia import Poczta as UstawieniaPoczty
from danaco_diagnostic.uwierzytelnianie import BladAkcji, Uwierzytelnianie

from .podstawa import HASLO_PROBNE, ustawienia_probne
from .test_uwierzytelnianie import PodstawaUwierzytelniania

PUBLICZNY = "https://diagnostyka.example.pl"
RP_ID = "diagnostyka.example.pl"


def base64_url_dekoduj(tekst: str) -> bytes:
    return base64.urlsafe_b64decode(tekst + "=" * (-len(tekst) % 4))


def koduj_cbor(wartosc: Any) -> bytes:
    """Koder CBOR tylko dla testów: liczby całkowite, bajty, tekst, mapy."""
    def naglowek(typ: int, dlugosc: int) -> bytes:
        if dlugosc < 24:
            return bytes([typ << 5 | dlugosc])
        if dlugosc < 256:
            return bytes([typ << 5 | 24, dlugosc])
        return bytes([typ << 5 | 25]) + dlugosc.to_bytes(2, "big")
    if isinstance(wartosc, int):
        return naglowek(0, wartosc) if wartosc >= 0 else naglowek(1, -1 - wartosc)
    if isinstance(wartosc, bytes):
        return naglowek(2, len(wartosc)) + wartosc
    if isinstance(wartosc, str):
        dane = wartosc.encode()
        return naglowek(3, len(dane)) + dane
    if isinstance(wartosc, dict):
        return naglowek(5, len(wartosc)) + b"".join(koduj_cbor(k) + koduj_cbor(v) for k, v in wartosc.items())
    raise TypeError(wartosc)


class Uwierzytelniacz:
    """Symulowane urządzenie z kluczem dostępu (jak Windows Hello): klucz EC P-256 i licznik podpisów."""

    def __init__(self, rp_id: str = RP_ID, pochodzenie: str = PUBLICZNY) -> None:
        self.klucz = ec.generate_private_key(ec.SECP256R1())
        self.identyfikator = secrets.token_bytes(16)
        self.licznik = 0
        self.rp_id = rp_id
        self.pochodzenie = pochodzenie

    def _dane_klienta(self, typ: str, wyzwanie: str) -> bytes:
        return json.dumps({"type": typ, "challenge": wyzwanie, "origin": self.pochodzenie}).encode()

    def utworz(self, opcje: dict[str, Any], flagi: int = 0x45) -> dict[str, Any]:
        liczby = self.klucz.public_key().public_numbers()
        cose = koduj_cbor({1: 2, 3: -7, -1: 1, -2: liczby.x.to_bytes(32, "big"), -3: liczby.y.to_bytes(32, "big")})
        dane = (hashlib.sha256(self.rp_id.encode()).digest() + bytes([flagi]) + (0).to_bytes(4, "big") + bytes(16)
                + len(self.identyfikator).to_bytes(2, "big") + self.identyfikator + cose)
        atestacja = koduj_cbor({"fmt": "none", "attStmt": {}, "authData": dane})
        return {
            "id": b64url(self.identyfikator), "clientDataJSON": b64url(self._dane_klienta("webauthn.create", opcje["challenge"])),
            "attestationObject": b64url(atestacja),
        }

    def podpisz(self, opcje: dict[str, Any], flagi: int = 0x05, licznik: int | None = None) -> dict[str, Any]:
        self.licznik = self.licznik + 1 if licznik is None else licznik
        dane = hashlib.sha256(self.rp_id.encode()).digest() + bytes([flagi]) + self.licznik.to_bytes(4, "big")
        klient = self._dane_klienta("webauthn.get", opcje["challenge"])
        podpis = self.klucz.sign(dane + hashlib.sha256(klient).digest(), ec.ECDSA(hashes.SHA256()))
        return {
            "id": b64url(self.identyfikator), "clientDataJSON": b64url(klient),
            "authenticatorData": b64url(dane), "signature": b64url(podpis),
        }


class TestCbor(PodstawaUwierzytelniania):
    def test_dekoduje_mapy_bajty_liczby_ujemne(self) -> None:
        self.assertEqual(cbor.dekoduj(koduj_cbor({1: 2, -7: b"ab", "x": "zażółć"})), {1: 2, -7: b"ab", "x": "zażółć"})

    def test_odrzuca_urwane_i_nadmiarowe_dane(self) -> None:
        for dane in (b"\x5f", b"\x42a", koduj_cbor(1) + b"\x00", b"\xfb" + bytes(8)):
            with self.subTest(dane=dane), self.assertRaises(cbor.BladCbor):
                cbor.dekoduj(dane)


class PodstawaLogowania(PodstawaUwierzytelniania):
    def setUp(self) -> None:
        super().setUp()
        self.wpisy: list[tuple[int, str]] = []
        zalozenie = mock.patch("danaco_diagnostic.logowanie.dziennik", Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t))))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), adres_publiczny=PUBLICZNY)
        self.uw = Uwierzytelnianie(self.u, self.zegar, self.zegar_unix)
        self.uw.zwloka_po_bledzie_s = 0.0
        self.wiadomosci: list[Any] = []
        self.profil = Profil(self.katalog / "wlasciciel.json", "wlasciciel@example.pl")
        poczta = Poczta(UstawieniaPoczty("poczta.example.pl", 587, "noreply@example.pl", self.katalog / "haslo"), wyslij_smtp=self.wiadomosci.append)
        self.logowanie = Logowanie(self.u, self.uw, self.profil, poczta)

    def kod_bledu(self, funkcja, *argumenty) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty)
        return kontekst.exception.kod

    def sesja_kodem(self, zrodlo: str = "10.0.0.1") -> str:
        token = self.logowanie.zaloguj({"haslo": HASLO_PROBNE}, zrodlo, PUBLICZNY)["logowanie"]
        self.logowanie.wyslij_kod({"logowanie": token}, zrodlo)
        kod = self.wiadomosci[-1]["Subject"].rsplit(" ", 1)[-1]
        return self.logowanie.zaloguj_kodem({"logowanie": token, "kod": kod}, zrodlo)["sesja"]

    def dodaj_urzadzenie(self, urzadzenie: Uwierzytelniacz, nazwa: str = "Komputer") -> None:
        sesja = self.sesja_kodem()
        opcje = self.logowanie.opcje_urzadzenia(sesja, "10.0.0.1", PUBLICZNY)["opcje"]
        self.logowanie.dodaj_urzadzenie({"odpowiedz": urzadzenie.utworz(opcje), "nazwa": nazwa}, sesja, "10.0.0.1", PUBLICZNY)


class TestLogowaniaKodem(PodstawaLogowania):
    def test_kod_z_e_maila_i_powiadomienie(self) -> None:
        sesja = self.sesja_kodem()
        self.uw.sprawdz_sesje(sesja, "10.0.0.1", aktywnosc=False)
        kod, powiadomienie = self.wiadomosci
        self.assertEqual((kod["To"], kod["From"]), ("wlasciciel@example.pl", "Stan serwerów Danaco <noreply@example.pl>"))
        self.assertRegex(kod["Subject"], r"^Kod logowania: \d{6}$")
        self.assertEqual(powiadomienie["Subject"], "Logowanie kodem z e-maila")
        self.assertIn("10.0.0.1", powiadomienie.get_body(("plain",)).get_content())
        html = kod.get_body(("html",)).get_content()
        self.assertIn(kod["Subject"].rsplit(" ", 1)[-1], html)
        self.assertIn('src="cid:logo-danaco"', html)

    def test_pelne_logowanie_zapamietuje_adres_jako_ruch_wlasny_a_samo_haslo_nie(self) -> None:
        from danaco_diagnostic import adresy_wlasciciela
        self.logowanie.zaloguj({"haslo": HASLO_PROBNE}, "178.43.1.9", PUBLICZNY)
        self.assertEqual(adresy_wlasciciela.wczytaj(self.u.katalog_odwiedzin), {})
        self.sesja_kodem("178.43.1.1")
        self.assertEqual(set(adresy_wlasciciela.wczytaj(self.u.katalog_odwiedzin)), {"178.43.1.1"})

    def test_bez_urzadzen_nie_ma_opcji_klucza(self) -> None:
        wynik = self.logowanie.zaloguj({"haslo": HASLO_PROBNE}, "10.0.0.1", PUBLICZNY)
        self.assertEqual((wynik["krok"], wynik["klucz_dostepu"], wynik["kod_email"], wynik["email"]), ("drugi", None, True, "w***l@example.pl"))
        self.assertNotIn("sesja", wynik)

    def test_bez_poczty_kod_niedostepny(self) -> None:
        logowanie = Logowanie(self.u, self.uw, self.profil, Poczta(None))
        token = logowanie.zaloguj({"haslo": HASLO_PROBNE}, "10.0.0.1", "null")
        self.assertFalse(token["kod_email"])
        self.assertEqual(self.kod_bledu(logowanie.wyslij_kod, {"logowanie": token["logowanie"]}, "10.0.0.1"), "poczta-niedostepna")

    def test_maska_adresu(self) -> None:
        self.assertEqual(maska_email("dnaharnowicz@danaco-group.pl"), "d***z@danaco-group.pl")
        self.assertEqual(maska_email("ab@x.pl"), "a***@x.pl")
        self.assertIsNone(maska_email(None))


class TestKluczyDostepu(PodstawaLogowania):
    def test_dodanie_urzadzenia_i_logowanie_kluczem(self) -> None:
        urzadzenie = Uwierzytelniacz()
        self.dodaj_urzadzenie(urzadzenie, "Komputer  w biurze")
        wpis = self.profil.odczyt()["urzadzenia"][0]
        self.assertEqual((wpis["nazwa"], wpis["id"]), ("Komputer w biurze", b64url(urzadzenie.identyfikator)))
        self.assertEqual(self.wiadomosci[-1]["Subject"], "Dodano urządzenie do logowania")
        self.assertEqual(oct((self.katalog / "wlasciciel.json").stat().st_mode & 0o777), "0o600")
        wynik = self.logowanie.zaloguj({"haslo": HASLO_PROBNE}, "10.0.0.2", PUBLICZNY)
        self.assertEqual(wynik["klucz_dostepu"]["allowCredentials"][0]["id"], wpis["id"])
        self.assertEqual(wynik["klucz_dostepu"]["userVerification"], "required")
        sesja = self.logowanie.zaloguj_kluczem({"logowanie": wynik["logowanie"], "odpowiedz": urzadzenie.podpisz(wynik["klucz_dostepu"])}, "10.0.0.2", PUBLICZNY)["sesja"]
        self.uw.sprawdz_sesje(sesja, "10.0.0.2", aktywnosc=False)
        self.assertEqual(self.profil.odczyt()["urzadzenia"][0]["licznik"], 1)

    def odpowiedz_logowania(self, urzadzenie: Uwierzytelniacz, **podpis) -> tuple[str, dict[str, Any]]:
        wynik = self.logowanie.zaloguj({"haslo": HASLO_PROBNE}, "10.0.0.1", PUBLICZNY)
        return wynik["logowanie"], urzadzenie.podpisz(wynik["klucz_dostepu"], **podpis)

    def test_odrzuca_bledne_odpowiedzi(self) -> None:
        urzadzenie = Uwierzytelniacz()
        self.dodaj_urzadzenie(urzadzenie)
        przypadki = {
            "bez weryfikacji użytkownika": lambda: self.odpowiedz_logowania(urzadzenie, flagi=0x01),
            "obce urządzenie": lambda: self.odpowiedz_logowania(Uwierzytelniacz()),
        }
        for nazwa, przygotuj in przypadki.items():
            with self.subTest(nazwa):
                token, odpowiedz = przygotuj()
                self.assertEqual(self.kod_bledu(self.logowanie.zaloguj_kluczem, {"logowanie": token, "odpowiedz": odpowiedz}, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")
        token, odpowiedz = self.odpowiedz_logowania(urzadzenie)
        odpowiedz["signature"] = b64url(b"\x30\x06\x02\x01\x01\x02\x01\x01")
        self.assertEqual(self.kod_bledu(self.logowanie.zaloguj_kluczem, {"logowanie": token, "odpowiedz": odpowiedz}, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")

    def test_klucz_rsa_slabszy_niz_2048_bitow_jest_odrzucany(self) -> None:
        def cose(bity: int) -> dict[int, Any]:
            liczby = rsa.generate_private_key(65537, bity).public_key().public_numbers()
            return {1: 3, 3: -257, -1: liczby.n.to_bytes((liczby.n.bit_length() + 7) // 8, "big"), -2: liczby.e.to_bytes(3, "big")}

        with self.assertRaises(BladAkcji) as kontekst:
            klucze_dostepu._klucz_z_cose(cose(1024))
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("klucz-niepoprawny", "Klucz tego urządzenia jest za słaby."))
        self.assertEqual(klucze_dostepu._klucz_z_cose(cose(2048)).key_size, 2048)

    def test_rejestracja_prosi_o_klucz_tego_urzadzenia_i_zapisuje_pochodzenie(self) -> None:
        sesja = self.sesja_kodem()
        opcje = self.logowanie.opcje_urzadzenia(sesja, "10.0.0.1", PUBLICZNY)["opcje"]
        self.assertEqual(opcje["authenticatorSelection"]["authenticatorAttachment"], "platform")
        self.assertEqual(opcje["hints"], ["client-device"])
        odpowiedz = Uwierzytelniacz().utworz(opcje, flagi=0x45 | 0x08 | 0x10)
        odpowiedz["rodzaj"] = "platform"
        self.logowanie.dodaj_urzadzenie({"odpowiedz": odpowiedz, "nazwa": "Menedżer"}, sesja, "10.0.0.1", PUBLICZNY)
        drugie = Uwierzytelniacz()
        opcje = self.logowanie.opcje_urzadzenia(sesja, "10.0.0.1", PUBLICZNY)["opcje"]
        odpowiedz = drugie.utworz(opcje)
        odpowiedz["rodzaj"] = "wymyślony"
        self.logowanie.dodaj_urzadzenie({"odpowiedz": odpowiedz, "nazwa": "Komputer"}, sesja, "10.0.0.1", PUBLICZNY)
        widok = self.logowanie.widok_profilu(sesja, "10.0.0.1", PUBLICZNY)["urzadzenia"]
        self.assertEqual([(u["nazwa"], u["synchronizowany"], u["rodzaj"]) for u in widok], [("Menedżer", True, "platform"), ("Komputer", False, None)])

    def test_klucz_z_menedzera_hasel_bez_weryfikacji_dostaje_wskazowke(self) -> None:
        urzadzenie = Uwierzytelniacz()
        self.dodaj_urzadzenie(urzadzenie)
        token, odpowiedz = self.odpowiedz_logowania(urzadzenie, flagi=0x19)
        with self.assertRaises(BladAkcji) as kontekst:
            self.logowanie.zaloguj_kluczem({"logowanie": token, "odpowiedz": odpowiedz}, "10.0.0.1", PUBLICZNY)
        self.assertIn("menedżera haseł", kontekst.exception.komunikat)
        self.assertIn("Flagi uwierzytelniacza: 0x19", self.wpisy[-1][1])

    def test_odrzucenie_bez_weryfikacji_zapisuje_w_dzienniku_flagi_i_rodzaj(self) -> None:
        urzadzenie = Uwierzytelniacz()
        self.dodaj_urzadzenie(urzadzenie)
        for rodzaj, oczekiwany in (("platform", "platform"), ("cross-platform", "cross-platform"), ("x\nfałszywy wpis", "nieznany"), (None, "nieznany")):
            with self.subTest(rodzaj=rodzaj):
                token, odpowiedz = self.odpowiedz_logowania(urzadzenie, flagi=0x01)
                odpowiedz["rodzaj"] = rodzaj
                with self.assertRaises(BladAkcji) as kontekst:
                    self.logowanie.zaloguj_kluczem({"logowanie": token, "odpowiedz": odpowiedz}, "10.0.0.1", PUBLICZNY)
                self.assertEqual(kontekst.exception.dodatkowe, {"flagi": 0x01})
                self.assertIn(f"Flagi uwierzytelniacza: 0x01, rodzaj: {oczekiwany}.", self.wpisy[-1][1])
                self.assertNotIn("fałszywy wpis", self.wpisy[-1][1])

    def test_inne_pochodzenie_i_inna_strona(self) -> None:
        urzadzenie = Uwierzytelniacz()
        self.dodaj_urzadzenie(urzadzenie)
        token, odpowiedz = self.odpowiedz_logowania(urzadzenie)
        self.assertEqual(self.kod_bledu(self.logowanie.zaloguj_kluczem, {"logowanie": token, "odpowiedz": odpowiedz}, "10.0.0.1", "null"), "klucz-niepoprawny")
        urzadzenie.pochodzenie = "https://obca.example.pl"
        token, odpowiedz = self.odpowiedz_logowania(urzadzenie)
        self.assertEqual(self.kod_bledu(self.logowanie.zaloguj_kluczem, {"logowanie": token, "odpowiedz": odpowiedz}, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")
        urzadzenie.pochodzenie, urzadzenie.rp_id = PUBLICZNY, "obca.example.pl"
        token, odpowiedz = self.odpowiedz_logowania(urzadzenie)
        self.assertEqual(self.kod_bledu(self.logowanie.zaloguj_kluczem, {"logowanie": token, "odpowiedz": odpowiedz}, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")

    def test_cofniety_licznik_i_powtorzone_wyzwanie(self) -> None:
        urzadzenie = Uwierzytelniacz()
        self.dodaj_urzadzenie(urzadzenie)
        token, odpowiedz = self.odpowiedz_logowania(urzadzenie, licznik=5)
        self.logowanie.zaloguj_kluczem({"logowanie": token, "odpowiedz": odpowiedz}, "10.0.0.1", PUBLICZNY)
        token, odpowiedz = self.odpowiedz_logowania(urzadzenie, licznik=3)
        self.assertEqual(self.kod_bledu(self.logowanie.zaloguj_kluczem, {"logowanie": token, "odpowiedz": odpowiedz}, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")
        self.assertEqual(self.kod_bledu(self.logowanie.zaloguj_kluczem, {"logowanie": token, "odpowiedz": odpowiedz}, "10.0.0.1", PUBLICZNY), "logowanie-wygaslo")

    def test_klucz_spoza_krzywej_to_odmowa_a_nie_awaria(self) -> None:
        sesja = self.sesja_kodem()
        opcje = self.logowanie.opcje_urzadzenia(sesja, "10.0.0.1", PUBLICZNY)["opcje"]
        urzadzenie = Uwierzytelniacz()
        odpowiedz = urzadzenie.utworz(opcje)
        atestacja = cbor.dekoduj(base64_url_dekoduj(odpowiedz["attestationObject"]))
        dane = bytearray(atestacja["authData"])
        dane[-1] ^= 0xFF  # ostatni bajt współrzędnej y: punkt przestaje leżeć na krzywej
        odpowiedz["attestationObject"] = b64url(koduj_cbor({"fmt": "none", "attStmt": {}, "authData": bytes(dane)}))
        self.assertEqual(self.kod_bledu(self.logowanie.dodaj_urzadzenie, {"odpowiedz": odpowiedz}, sesja, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")
        self.assertEqual(self.profil.klucze(), [])

    def test_rejestracja_wymaga_wyzwania_i_adresu_publicznego(self) -> None:
        sesja = self.sesja_kodem()
        self.assertEqual(self.kod_bledu(self.logowanie.opcje_urzadzenia, sesja, "10.0.0.1", "null"), "klucz-niepoprawny")
        odpowiedz = Uwierzytelniacz().utworz({"challenge": b64url(b"x" * 32)})
        self.assertEqual(self.kod_bledu(self.logowanie.dodaj_urzadzenie, {"odpowiedz": odpowiedz}, sesja, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")
        opcje = self.logowanie.opcje_urzadzenia(sesja, "10.0.0.1", PUBLICZNY)["opcje"]
        self.assertEqual(self.kod_bledu(self.logowanie.dodaj_urzadzenie, {"odpowiedz": Uwierzytelniacz().utworz({"challenge": b64url(b"y" * 32)})}, sesja, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")
        self.assertEqual(self.profil.klucze(), [])
        self.assertEqual(opcje["authenticatorSelection"]["userVerification"], "required")


class TestProfilu(PodstawaLogowania):
    def kod_z(self, wiadomosc: Any) -> str:
        return wiadomosc["Subject"].rsplit(" ", 1)[-1]

    def test_zmiana_hasla_wylogowuje_inne_sesje(self) -> None:
        biezaca, inna = self.sesja_kodem(), self.sesja_kodem("10.0.0.2")
        self.assertEqual(self.kod_bledu(self.logowanie.zmien_haslo, {"obecne": "zle-haslo-xx", "nowe": "nowe-haslo-123"}, biezaca, "10.0.0.1"), "zle-haslo")
        self.assertEqual(self.kod_bledu(self.logowanie.zmien_haslo, {"obecne": HASLO_PROBNE, "nowe": "krotkie"}, biezaca, "10.0.0.1"), "haslo-za-krotkie")
        self.assertEqual(self.logowanie.zmien_haslo({"obecne": HASLO_PROBNE, "nowe": "nowe-haslo-123"}, biezaca, "10.0.0.1")["wylogowane"], 1)
        self.uw.sprawdz_haslo("nowe-haslo-123", "10.0.0.1")
        self.uw.sprawdz_sesje(biezaca, "10.0.0.1", aktywnosc=False)
        self.assertEqual(self.kod_bledu(self.uw.sprawdz_sesje, inna, "10.0.0.2", False), "sesja-wygasla")
        self.assertEqual(self.wiadomosci[-1]["Subject"], "Hasło zostało zmienione")

    def test_zmiana_adresu_wymaga_kodu_z_nowego_adresu(self) -> None:
        sesja = self.sesja_kodem()
        self.assertEqual(self.kod_bledu(self.logowanie.kod_nowego_emaila, {"email": "zly-adres"}, sesja, "10.0.0.1"), "zle-zadanie")
        self.logowanie.kod_nowego_emaila({"email": "nowy@example.pl"}, sesja, "10.0.0.1")
        wiadomosc = self.wiadomosci[-1]
        self.assertEqual(wiadomosc["To"], "nowy@example.pl")
        self.assertEqual(self.kod_bledu(self.logowanie.potwierdz_email, {"kod": "000000" if self.kod_z(wiadomosc) != "000000" else "111111"}, sesja, "10.0.0.1"), "kod-zly")
        self.assertEqual(self.kod_bledu(self.logowanie.potwierdz_email, {"kod": "\u0661\u0662\u0663\u0664\u0665\u0666"}, sesja, "10.0.0.1"), "kod-zly")
        self.assertEqual(self.logowanie.potwierdz_email({"kod": self.kod_z(wiadomosc)}, sesja, "10.0.0.1")["email"], "nowy@example.pl")
        self.assertEqual(self.profil.email, "nowy@example.pl")
        self.assertEqual((self.wiadomosci[-1]["To"], self.wiadomosci[-1]["Subject"]), ("wlasciciel@example.pl", "Zmieniono adres e-mail"))

    def test_urzadzenia_i_sesje_w_profilu(self) -> None:
        urzadzenie = Uwierzytelniacz()
        self.dodaj_urzadzenie(urzadzenie)
        sesja = self.sesja_kodem()
        inna = self.sesja_kodem("10.0.0.2")
        widok = self.logowanie.widok_profilu(sesja, "10.0.0.1", PUBLICZNY)
        self.assertEqual((widok["email"], len(widok["urzadzenia"]), widok["dodawanie_urzadzen"]), ("wlasciciel@example.pl", 1, True))
        self.assertNotIn("klucz", widok["urzadzenia"][0])
        biezace = [s for s in widok["sesje"] if s["biezaca"]]
        self.assertEqual(len(biezace), 1)
        obca = next(s for s in widok["sesje"] if s["zrodlo"] == "10.0.0.2")
        self.assertNotIn(inna, json.dumps(widok))
        self.logowanie.wyloguj_sesje({"id": obca["id"]}, "10.0.0.1")
        self.assertEqual(self.kod_bledu(self.uw.sprawdz_sesje, inna, "10.0.0.2", False), "sesja-wygasla")
        self.logowanie.usun_urzadzenie({"id": widok["urzadzenia"][0]["id"]}, "10.0.0.1")
        self.assertEqual(self.profil.klucze(), [])
        self.assertEqual(self.kod_bledu(self.logowanie.usun_urzadzenie, {"id": "brak"}, "10.0.0.1"), "nie-ma")


class TestZapomnianegoHasla(PodstawaLogowania):
    def test_bez_urzadzen_kod_wystarczy(self) -> None:
        inna = self.sesja_kodem("10.0.0.2")
        start = self.logowanie.rozpocznij_reset("10.0.0.1", "null")
        self.assertIsNone(start["klucz_dostepu"])
        wiadomosc = self.wiadomosci[-1]
        self.assertEqual(wiadomosc["Subject"].split(":")[0], "Kod zmiany hasła")
        kod = wiadomosc["Subject"].rsplit(" ", 1)[-1]
        wynik = self.logowanie.ustaw_zapomniane({"logowanie": start["logowanie"], "kod": kod, "nowe": "odzyskane-haslo-1"}, "10.0.0.1", "null")
        self.uw.sprawdz_sesje(wynik["sesja"], "10.0.0.1", aktywnosc=False)
        self.uw.sprawdz_haslo("odzyskane-haslo-1", "10.0.0.1")
        self.assertEqual(self.kod_bledu(self.uw.sprawdz_sesje, inna, "10.0.0.2", False), "sesja-wygasla")
        self.assertEqual(self.wiadomosci[-1]["Subject"], "Ustawiono nowe hasło")

    def test_z_urzadzeniami_potrzebny_klucz_dostepu(self) -> None:
        urzadzenie = Uwierzytelniacz()
        self.dodaj_urzadzenie(urzadzenie)
        self.assertEqual(self.kod_bledu(self.logowanie.rozpocznij_reset, "10.0.0.1", "null"), "klucz-niepoprawny")
        start = self.logowanie.rozpocznij_reset("10.0.0.1", PUBLICZNY)
        kod = self.wiadomosci[-1]["Subject"].rsplit(" ", 1)[-1]
        self.assertEqual(self.kod_bledu(self.logowanie.ustaw_zapomniane, {"logowanie": start["logowanie"], "kod": kod, "nowe": "odzyskane-haslo-1"}, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")
        self.uw.sprawdz_haslo(HASLO_PROBNE, "10.0.0.1")
        self.zegar.przesun(601)  # drugi e-mail o resecie na ten sam adres dopiero po 10 minutach
        start = self.logowanie.rozpocznij_reset("10.0.0.1", PUBLICZNY)
        kod = self.wiadomosci[-1]["Subject"].rsplit(" ", 1)[-1]
        odpowiedz = urzadzenie.podpisz(start["klucz_dostepu"])
        self.logowanie.ustaw_zapomniane({"logowanie": start["logowanie"], "kod": kod, "nowe": "odzyskane-haslo-1", "odpowiedz": odpowiedz}, "10.0.0.1", PUBLICZNY)
        self.uw.sprawdz_haslo("odzyskane-haslo-1", "10.0.0.1")

    def test_zwykle_logowanie_nie_zmienia_hasla_a_resety_maja_limit(self) -> None:
        token = self.logowanie.zaloguj({"haslo": HASLO_PROBNE}, "10.0.0.1", "null")["logowanie"]
        self.assertEqual(self.kod_bledu(self.logowanie.ustaw_zapomniane, {"logowanie": token, "kod": "123456", "nowe": "x" * 10}, "10.0.0.1", "null"), "logowanie-wygaslo")
        for _ in range(3):
            self.logowanie.rozpocznij_reset("10.0.0.1", "null")
            self.zegar.przesun(601)  # odstęp e-maili o resecie; limit 3 na godzinę z adresu liczy się osobno
        self.assertEqual(self.kod_bledu(self.logowanie.rozpocznij_reset, "10.0.0.1", "null"), "kod-limit")

    def test_drugi_email_o_resecie_na_ten_sam_adres_dopiero_po_10_minutach(self) -> None:
        start = self.logowanie.rozpocznij_reset("10.0.0.1", "null")
        wyslane = len(self.wiadomosci)
        kod = self.wiadomosci[-1]["Subject"].rsplit(" ", 1)[-1]
        self.assertEqual(self.kod_bledu(self.logowanie.rozpocznij_reset, "10.0.0.2", "null"), "kod-limit")
        self.assertEqual(self.kod_bledu(self.logowanie.wyslij_kod, {"logowanie": start["logowanie"]}, "10.0.0.1"), "kod-limit")
        self.assertEqual(len(self.wiadomosci), wyslane)
        # Odmowa nie unieważniła kodu z pierwszej wiadomości (sprawdzenie odstępu idzie przed `nowy_kod`).
        wynik = self.logowanie.ustaw_zapomniane({"logowanie": start["logowanie"], "kod": kod, "nowe": "odzyskane-haslo-1"}, "10.0.0.1", "null")
        self.uw.sprawdz_sesje(wynik["sesja"], "10.0.0.1", aktywnosc=False)
        self.zegar.przesun(601)
        przed = len(self.wiadomosci)
        self.logowanie.rozpocznij_reset("10.0.0.2", "null")
        self.assertEqual(len(self.wiadomosci), przed + 1)
        self.assertEqual(self.wiadomosci[-1]["Subject"].split(":")[0], "Kod zmiany hasła")

    def test_odmowa_pochodzenia_nie_zuzywa_limitu_resetow(self) -> None:
        """Sprawdzenie pochodzenia idzie przed zapisem do kolejki limitów: trzy odmowy z sieci prywatnej nie odbierają prawa do resetu."""
        self.dodaj_urzadzenie(Uwierzytelniacz())
        wyslane = len(self.wiadomosci)
        for _ in range(3):
            self.assertEqual(self.kod_bledu(self.logowanie.rozpocznij_reset, "10.0.0.1", "null"), "klucz-niepoprawny")
        self.assertEqual(len(self.wiadomosci), wyslane)
        start = self.logowanie.rozpocznij_reset("10.0.0.1", PUBLICZNY)
        self.assertIsNotNone(start["klucz_dostepu"])
        self.assertEqual(len(self.wiadomosci), wyslane + 1)

    def test_kod_resetu_nie_loguje_bez_nowego_hasla(self) -> None:
        start = self.logowanie.rozpocznij_reset("10.0.0.1", "null")
        kod = self.wiadomosci[-1]["Subject"].rsplit(" ", 1)[-1]
        self.assertEqual(self.kod_bledu(self.logowanie.zaloguj_kodem, {"logowanie": start["logowanie"], "kod": kod}, "10.0.0.1"), "logowanie-wygaslo")


class TestBlokadyHasla(PodstawaLogowania):
    def zablokuj(self) -> str:
        for _ in range(4):
            self.assertEqual(self.kod_bledu(self.logowanie.zaloguj, {"haslo": "zle-haslo-xx"}, "10.0.0.7", PUBLICZNY), "zle-haslo")
        self.assertEqual(self.kod_bledu(self.logowanie.zaloguj, {"haslo": "zle-haslo-xx"}, "10.0.0.8", PUBLICZNY), "haslo-zablokowane")
        wiadomosc = self.wiadomosci[-1]
        self.assertEqual(wiadomosc["Subject"], "Logowanie zablokowane — ustaw nowe hasło")
        tekst = wiadomosc.get_body(("plain",)).get_content()
        self.assertIn("10.0.0.7, 10.0.0.8", tekst)
        self.assertIn(PUBLICZNY + "/?reset=", wiadomosc.get_body(("html",)).get_content())
        return tekst.split(PUBLICZNY + "/?reset=", 1)[1].split()[0]

    def test_link_z_emaila_ustawia_nowe_haslo_bez_kodu(self) -> None:
        bilet = self.zablokuj()
        self.assertEqual(self.kod_bledu(self.logowanie.zaloguj, {"haslo": HASLO_PROBNE}, "10.0.0.1", PUBLICZNY), "haslo-zablokowane")
        start = self.logowanie.uzyj_biletu({"bilet": bilet}, "10.0.0.1", PUBLICZNY)
        self.assertTrue(start["bez_kodu"])
        self.assertEqual(self.kod_bledu(self.logowanie.uzyj_biletu, {"bilet": bilet}, "10.0.0.1", PUBLICZNY), "bilet-niewazny")
        wynik = self.logowanie.ustaw_zapomniane({"logowanie": start["logowanie"], "kod": None, "nowe": "odzyskane-haslo-1"}, "10.0.0.1", PUBLICZNY)
        self.uw.sprawdz_sesje(wynik["sesja"], "10.0.0.1", aktywnosc=False)
        self.assertEqual(self.logowanie.zaloguj({"haslo": "odzyskane-haslo-1"}, "10.0.0.1", PUBLICZNY)["krok"], "drugi")

    def test_link_z_urzadzeniami_wymaga_klucza_dostepu(self) -> None:
        urzadzenie = Uwierzytelniacz()
        self.dodaj_urzadzenie(urzadzenie)
        bilet = self.zablokuj()
        start = self.logowanie.uzyj_biletu({"bilet": bilet}, "10.0.0.1", PUBLICZNY)
        self.assertEqual(self.kod_bledu(self.logowanie.ustaw_zapomniane, {"logowanie": start["logowanie"], "nowe": "odzyskane-haslo-1"}, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")
