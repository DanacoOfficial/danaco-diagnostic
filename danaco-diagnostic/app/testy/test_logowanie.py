import hashlib
import json
import secrets
from typing import Any
from unittest import mock

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from danaco_diagnostic import cbor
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

    def test_rejestracja_wymaga_wyzwania_i_adresu_publicznego(self) -> None:
        sesja = self.sesja_kodem()
        self.assertEqual(self.kod_bledu(self.logowanie.opcje_urzadzenia, sesja, "10.0.0.1", "null"), "klucz-niepoprawny")
        odpowiedz = Uwierzytelniacz().utworz({"challenge": b64url(b"x" * 32)})
        self.assertEqual(self.kod_bledu(self.logowanie.dodaj_urzadzenie, {"odpowiedz": odpowiedz}, sesja, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")
        opcje = self.logowanie.opcje_urzadzenia(sesja, "10.0.0.1", PUBLICZNY)["opcje"]
        self.assertEqual(self.kod_bledu(self.logowanie.dodaj_urzadzenie, {"odpowiedz": Uwierzytelniacz().utworz({"challenge": b64url(b"y" * 32)})}, sesja, "10.0.0.1", PUBLICZNY), "klucz-niepoprawny")
        self.assertEqual(self.profil.klucze(), [])
        self.assertEqual(opcje["authenticatorSelection"]["userVerification"], "required")
