# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import functools
import http.server
import json
import os
import threading
import urllib.parse
from typing import Any
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from danaco_diagnostic import push_notifications as push
from danaco_diagnostic.push_notifications import (KluczeVapid, OdpowiedzPush, PowiadomieniaPush, adres_dozwolony, czas_wstrzymania,
                                                  identyfikator_subskrypcji, wyslij_http, zaszyfruj)
from danaco_diagnostic.profile import MAKS_SUBSKRYPCJI, Profil
from danaco_diagnostic.authentication import BladAkcji

from .base import FalszywyZegar, PrzypadekZKatalogiem

ADRES_FCM = "https://fcm.googleapis.com/fcm/send/urzadzenie-jeden"
ADRES_MOZILLA = "https://updates.push.services.mozilla.com/wpush/v2/urzadzenie-dwa"
TERAZ = 1_791_300_000.0


def z_b64url(tekst: str) -> bytes:
    return push._z_b64url(tekst)


def punkt(klucz: ec.EllipticCurvePrivateKey) -> bytes:
    return klucz.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


class UrzadzenieProbne:
    """Strona odbiorcy: klucze, które przeglądarka wysyła w subskrypcji, i odszyfrowanie tego, co przyszło z usługi push."""

    def __init__(self, adres: str = ADRES_FCM) -> None:
        self.klucz = ec.generate_private_key(ec.SECP256R1())
        self.sekret = os.urandom(16)
        self.adres = adres

    def subskrypcja(self) -> dict[str, Any]:
        return {"endpoint": self.adres, "expirationTime": None, "keys": {"p256dh": push._b64url(punkt(self.klucz)), "auth": push._b64url(self.sekret)}}

    def odszyfruj(self, cialo: bytes) -> bytes:
        sol, rozmiar, dlugosc = cialo[:16], int.from_bytes(cialo[16:20], "big"), cialo[20]
        klucz_nadawcy = cialo[21:21 + dlugosc]
        zaszyfrowane = cialo[21 + dlugosc:]
        assert rozmiar == 4096 and dlugosc == 65 and len(zaszyfrowane) <= rozmiar
        wspolny = self.klucz.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), klucz_nadawcy))
        material = HKDF(hashes.SHA256(), 32, self.sekret, b"WebPush: info\x00" + punkt(self.klucz) + klucz_nadawcy).derive(wspolny)
        klucz = HKDF(hashes.SHA256(), 16, sol, b"Content-Encoding: aes128gcm\x00").derive(material)
        jednorazowa = HKDF(hashes.SHA256(), 12, sol, b"Content-Encoding: nonce\x00").derive(material)
        dane = AESGCM(klucz).decrypt(jednorazowa, zaszyfrowane, None)
        assert dane.endswith(b"\x02"), "ostatni rekord musi kończyć się znacznikiem 0x02"
        return dane[:-1]


def sprawdz_naglowek_vapid(test: Any, naglowek: str, adres: str, klucze: KluczeVapid, oczekiwany_temat: str, teraz: float) -> dict[str, Any]:
    """Nagłówek Authorization z RFC 8292: schemat vapid, token JWT ES256 podpisany kluczem serwera i klucz publiczny."""
    test.assertTrue(naglowek.startswith("vapid t="), naglowek)
    token, _, klucz = naglowek[len("vapid t="):].partition(", k=")
    test.assertEqual(klucz, klucze.publiczny)
    naglowek_jwt, roszczenia, podpis = token.split(".")
    test.assertEqual(json.loads(z_b64url(naglowek_jwt)), {"typ": "JWT", "alg": "ES256"})
    dane = json.loads(z_b64url(roszczenia))
    czesci = urllib.parse.urlsplit(adres)
    test.assertEqual(dane["aud"], f"{czesci.scheme}://{czesci.netloc}")
    test.assertEqual(dane["sub"], oczekiwany_temat)
    test.assertEqual(dane["exp"], int(teraz) + 12 * 3600)
    test.assertLessEqual(dane["exp"] - int(teraz), 24 * 3600)
    surowy = z_b64url(podpis)
    test.assertEqual(len(surowy), 64)
    publiczny = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), z_b64url(klucz))
    publiczny.verify(encode_dss_signature(int.from_bytes(surowy[:32], "big"), int.from_bytes(surowy[32:], "big")), f"{naglowek_jwt}.{roszczenia}".encode("ascii"), ec.ECDSA(hashes.SHA256()))
    return dane


class TestSzyfrowania(PrzypadekZKatalogiem):
    def test_wektor_z_dodatku_a_rfc_8291(self) -> None:
        klucz_nadawcy = ec.derive_private_key(int.from_bytes(z_b64url("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1())
        self.assertEqual(punkt(klucz_nadawcy), z_b64url("BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8"))
        tresc = z_b64url("V2hlbiBJIGdyb3cgdXAsIEkgd2FudCB0byBiZSBhIHdhdGVybWVsb24")
        self.assertEqual(tresc, b"When I grow up, I want to be a watermelon")
        cialo = zaszyfruj(tresc, z_b64url("BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"),
                          z_b64url("BTBZMqHH6r4Tts7J_aSIgg"), klucz_serwera=klucz_nadawcy, sol=z_b64url("DGv6ra1nlYgDCS1FRnbzlw"))
        oczekiwane = ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A"
                      "_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")
        self.assertEqual(push._b64url(cialo), oczekiwane)
        self.assertEqual(cialo[:16], z_b64url("DGv6ra1nlYgDCS1FRnbzlw"))
        self.assertEqual(cialo[16:21], b"\x00\x00\x10\x00\x41")

    def test_wartosci_posrednie_z_dodatku_a(self) -> None:
        """Klucze pośrednie (IKM, CEK, nonce) z RFC 8291, rozdz. A, liczone tymi samymi wywołaniami co w `zaszyfruj`."""
        nadawca = ec.derive_private_key(int.from_bytes(z_b64url("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1())
        klucz_ua = z_b64url("BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4")
        wspolny = nadawca.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), klucz_ua))
        self.assertEqual(push._b64url(wspolny), "kyrL1jIIOHEzg3sM2ZWRHDRB62YACZhhSlknJ672kSs")
        material = HKDF(hashes.SHA256(), 32, z_b64url("BTBZMqHH6r4Tts7J_aSIgg"), b"WebPush: info\x00" + klucz_ua + punkt(nadawca)).derive(wspolny)
        self.assertEqual(push._b64url(material), "S4lYMb_L0FxCeq0WhDx813KgSYqU26kOyzWUdsXYyrg")
        sol = z_b64url("DGv6ra1nlYgDCS1FRnbzlw")
        self.assertEqual(push._b64url(HKDF(hashes.SHA256(), 16, sol, b"Content-Encoding: aes128gcm\x00").derive(material)), "oIhVW04MRdy2XN9CiKLxTg")
        self.assertEqual(push._b64url(HKDF(hashes.SHA256(), 12, sol, b"Content-Encoding: nonce\x00").derive(material)), "4h_95klXJ5E_qnoN")

    def test_losowe_klucze_i_sol_daja_wiadomosc_do_odszyfrowania(self) -> None:
        urzadzenie = UrzadzenieProbne()
        tresc = json.dumps({"tytul": "Alarm krytyczny: danaco-server", "tresc": "Brak łączności zażółć gęślą jaźń"}, ensure_ascii=False).encode("utf-8")
        klucz = z_b64url(urzadzenie.subskrypcja()["keys"]["p256dh"])
        pierwsze = zaszyfruj(tresc, klucz, urzadzenie.sekret)
        drugie = zaszyfruj(tresc, klucz, urzadzenie.sekret)
        self.assertEqual(urzadzenie.odszyfruj(pierwsze), tresc)
        self.assertEqual(urzadzenie.odszyfruj(drugie), tresc)
        self.assertNotEqual(pierwsze[:16], drugie[:16], "sól losowana przy każdej wiadomości")
        self.assertNotEqual(pierwsze[21:86], drugie[21:86], "klucz nadawcy losowany przy każdej wiadomości")
        self.assertEqual(len(pierwsze), 86 + len(tresc) + 1 + 16)

    def test_granice_rozmiaru_i_zle_klucze(self) -> None:
        urzadzenie = UrzadzenieProbne()
        klucz = z_b64url(urzadzenie.subskrypcja()["keys"]["p256dh"])
        najwieksza = zaszyfruj(b"x" * push.MAKS_TRESC_B, klucz, urzadzenie.sekret)
        self.assertEqual(len(najwieksza), 4096)
        self.assertEqual(urzadzenie.odszyfruj(najwieksza), b"x" * push.MAKS_TRESC_B)
        with self.assertRaises(ValueError):
            zaszyfruj(b"x" * (push.MAKS_TRESC_B + 1), klucz, urzadzenie.sekret)
        with self.assertRaises(ValueError):
            zaszyfruj(b"x", klucz[:-1], urzadzenie.sekret)
        with self.assertRaises(ValueError):
            zaszyfruj(b"x", klucz, urzadzenie.sekret[:-1])
        with self.assertRaises(ValueError):
            zaszyfruj(b"x", b"\x04" + b"\x01" * 64, urzadzenie.sekret)  # punkt leżący poza krzywą eliptyczną


class TestKluczyVapid(PrzypadekZKatalogiem):
    def test_klucz_powstaje_raz_w_pliku_0600_i_przezywa_ponowne_wczytanie(self) -> None:
        plik = self.katalog / "vapid.key"
        klucze = KluczeVapid(plik)
        publiczny = klucze.publiczny
        self.assertEqual(len(z_b64url(publiczny)), 65)
        self.assertEqual(plik.stat().st_mode & 0o777, 0o600)
        self.assertEqual(KluczeVapid(plik).publiczny, publiczny)
        self.assertNotIn(publiczny, plik.read_text(encoding="ascii"), "w pliku jest klucz prywatny, nie publiczny")

    def test_uszkodzony_plik_nie_jest_nadpisywany(self) -> None:
        plik = self.katalog / "vapid.key"
        plik.write_text("to nie jest klucz\n", encoding="ascii")
        with self.assertRaises(ValueError):
            KluczeVapid(plik).klucz()
        self.assertEqual(plik.read_text(encoding="ascii"), "to nie jest klucz\n")

    def test_podpis_jwt_es256_z_audience_ze_zrodla_uslugi_push(self) -> None:
        klucze = KluczeVapid(self.katalog / "vapid.key")
        naglowek = klucze.naglowek_autoryzacji("https://updates.push.services.mozilla.com/wpush/v2/abc?x=1", "https://diagnostyka.example.pl", TERAZ)
        dane = sprawdz_naglowek_vapid(self, naglowek, "https://updates.push.services.mozilla.com/wpush/v2/abc?x=1", klucze, "https://diagnostyka.example.pl", TERAZ)
        self.assertEqual(dane["aud"], "https://updates.push.services.mozilla.com")


class TestAdresowSubskrypcji(PrzypadekZKatalogiem):
    def test_dozwolone_tylko_uslugi_push_przez_https(self) -> None:
        for adres in (ADRES_FCM, ADRES_MOZILLA, "https://web.push.apple.com/QWERTY", "https://wns2-par02p.notify.windows.com/?token=abc", "https://fcm.googleapis.com:443/wp/x"):
            with self.subTest(adres=adres):
                self.assertTrue(adres_dozwolony(adres))

    def test_odrzucone_adresy_ktore_wyslalyby_zadanie_gdzie_indziej(self) -> None:
        for adres in ("http://fcm.googleapis.com/fcm/send/x", "https://127.0.0.1/x", "https://169.254.169.254/latest", "https://localhost/x",
                      "https://obcy.example.org/fcm.googleapis.com", "https://fcm.googleapis.com.obcy.example.org/x", "https://notfcm.googleapis.com.pl/x",
                      "https://uzytkownik:haslo@fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x", "https://fcm.googleapis.com/ x", "ftp://fcm.googleapis.com/x",
                      "", None, 5, "https://" + "a" * 1100 + ".fcm.googleapis.com/x", "https://fcm.googleapis.com/\nHost: obcy"):
            with self.subTest(adres=adres):
                self.assertFalse(adres_dozwolony(adres))


class PodstawaPush(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.zegar = FalszywyZegar(TERAZ)
        self.profil = Profil(self.katalog / "wlasciciel.json", "wlasciciel@example.pl")
        self.klucze = KluczeVapid(self.katalog / "vapid.key")
        self.wyslane: list[tuple[str, dict[str, str], bytes]] = []
        self.statusy: dict[str, int | Exception] = {}
        self.push = PowiadomieniaPush(self.profil, self.klucze, lambda: "https://diagnostyka.example.pl", transport=self.transport, zegar=self.zegar)
        self.push.przygotuj()

    def transport(self, adres: str, naglowki: dict[str, str], tresc: bytes) -> int:
        self.wyslane.append((adres, naglowki, tresc))
        wynik = self.statusy.get(adres, 201)
        if isinstance(wynik, Exception):
            raise wynik
        return wynik

    def dodaj(self, adres: str = ADRES_FCM, nazwa: str = "Telefon") -> UrzadzenieProbne:
        urzadzenie = UrzadzenieProbne(adres)
        self.push.zapisz_subskrypcje({"subskrypcja": urzadzenie.subskrypcja(), "nazwa": nazwa}, "127.0.0.1")
        return urzadzenie


class TestZapisuSubskrypcji(PodstawaPush):
    def test_zapis_w_profilu_z_nazwa_data_i_prawami_0600(self) -> None:
        urzadzenie = self.dodaj(nazwa="  Mój   iPhone ")
        zapisane = self.profil.subskrypcje()
        self.assertEqual(len(zapisane), 1)
        self.assertEqual(zapisane[0]["id"], identyfikator_subskrypcji(ADRES_FCM))
        self.assertEqual((zapisane[0]["nazwa"], zapisane[0]["endpoint"]), ("Mój iPhone", ADRES_FCM))
        self.assertRegex(zapisane[0]["dodano"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertIsNone(zapisane[0]["ostatnio"])
        self.assertEqual(zapisane[0]["p256dh"], urzadzenie.subskrypcja()["keys"]["p256dh"])
        self.assertEqual((self.katalog / "wlasciciel.json").stat().st_mode & 0o777, 0o600)

    def test_widok_nie_zdradza_adresu_ani_kluczy_urzadzenia(self) -> None:
        self.dodaj()
        widok = self.push.widok()
        self.assertEqual(widok["klucz_publiczny"], self.klucze.publiczny)
        self.assertEqual(set(widok["urzadzenia"][0]), {"id", "nazwa", "dodano", "ostatnio"})
        self.assertNotIn("fcm.googleapis.com", json.dumps(widok))

    def test_ta_sama_subskrypcja_zastepuje_poprzednia(self) -> None:
        urzadzenie = self.dodaj(nazwa="Stara nazwa")
        self.push.zapisz_subskrypcje({"subskrypcja": urzadzenie.subskrypcja(), "nazwa": "Nowa nazwa"}, "127.0.0.1")
        self.assertEqual([s["nazwa"] for s in self.profil.subskrypcje()], ["Nowa nazwa"])

    def test_niepoprawne_dane_sa_odrzucane(self) -> None:
        dobra = UrzadzenieProbne().subskrypcja()
        zle = {
            "obcy adres": {**dobra, "endpoint": "https://obcy.example.org/x"},
            "adres w sieci wewnetrznej": {**dobra, "endpoint": "https://10.0.0.5/x"},
            "brak kluczy": {"endpoint": ADRES_FCM},
            "krótki sekret": {**dobra, "keys": {**dobra["keys"], "auth": "AAAA"}},
            "klucz nie z krzywej": {**dobra, "keys": {**dobra["keys"], "p256dh": push._b64url(b"\x04" + b"\x01" * 64)}},
            "klucz nie jest tekstem": {**dobra, "keys": {**dobra["keys"], "p256dh": 5}},
        }
        for opis, subskrypcja in zle.items():
            with self.subTest(opis), self.assertRaises(BladAkcji) as blad:
                self.push.zapisz_subskrypcje({"subskrypcja": subskrypcja}, "127.0.0.1")
            self.assertEqual(blad.exception.kod, "subskrypcja-niepoprawna")
        with self.assertRaises(BladAkcji):
            self.push.zapisz_subskrypcje({"subskrypcja": "tekst"}, "127.0.0.1")
        self.assertEqual(self.profil.subskrypcje(), [])

    def test_limit_urzadzen(self) -> None:
        for i in range(MAKS_SUBSKRYPCJI):
            self.dodaj(f"https://fcm.googleapis.com/fcm/send/{i}")
        with self.assertRaises(BladAkcji) as blad:
            self.dodaj("https://fcm.googleapis.com/fcm/send/za-duzo")
        self.assertEqual(blad.exception.kod, "limit-subskrypcji")

    def test_usuniecie_i_brak_urzadzenia(self) -> None:
        self.dodaj()
        self.push.usun({"id": identyfikator_subskrypcji(ADRES_FCM)}, "127.0.0.1")
        self.assertEqual(self.profil.subskrypcje(), [])
        with self.assertRaises(BladAkcji) as blad:
            self.push.usun({"id": "nie-ma"}, "127.0.0.1")
        self.assertEqual(blad.exception.kod, "nie-ma")

    def test_bez_klucza_serwera_powiadomienia_sa_niedostepne(self) -> None:
        plik = self.katalog / "uszkodzony.klucz"
        plik.write_text("zepsute\n", encoding="ascii")
        wylaczone = PowiadomieniaPush(self.profil, KluczeVapid(plik), lambda: None, transport=self.transport)
        wylaczone.przygotuj()
        self.assertFalse(wylaczone.dostepne)
        self.assertIsNone(wylaczone.widok()["klucz_publiczny"])
        with self.assertRaises(BladAkcji) as blad:
            wylaczone.zapisz_subskrypcje({"subskrypcja": UrzadzenieProbne().subskrypcja()}, "127.0.0.1")
        self.assertEqual(blad.exception.kod, "push-niedostepny")
        self.assertEqual(wylaczone.wyslij({"tytul": "t"}, ttl_s=60), {"wyslano": 0, "usunieto": 0, "bledy": []})


class TestWysylki(PodstawaPush):
    def test_zadanie_zgodne_z_rfc_8030_8291_i_8292(self) -> None:
        urzadzenie = self.dodaj()
        wynik = self.push.wyslij({"tytul": "Alarm", "tresc": "Zażółć gęślą jaźń", "adres": "/#/", "tag": "a"}, ttl_s=3600)
        self.assertEqual(wynik, {"wyslano": 1, "usunieto": 0, "bledy": []})
        adres, naglowki, cialo = self.wyslane[0]
        self.assertEqual(adres, ADRES_FCM)
        self.assertEqual((naglowki["Content-Encoding"], naglowki["Content-Type"], naglowki["TTL"], naglowki["Urgency"]),
                         ("aes128gcm", "application/octet-stream", "3600", "high"))
        sprawdz_naglowek_vapid(self, naglowki["Authorization"], adres, self.klucze, "https://diagnostyka.example.pl", TERAZ)
        self.assertLessEqual(len(cialo), 4096)
        self.assertEqual(json.loads(urzadzenie.odszyfruj(cialo)), {"tytul": "Alarm", "tresc": "Zażółć gęślą jaźń", "adres": "/#/", "tag": "a"})
        self.assertRegex(self.profil.subskrypcje()[0]["ostatnio"], r"^\d{4}-")

    def test_wygasla_subskrypcja_404_i_410_jest_usuwana_bez_wplywu_na_pozostale(self) -> None:
        self.dodaj(ADRES_FCM, "Telefon")
        self.dodaj(ADRES_MOZILLA, "Komputer")
        self.dodaj("https://web.push.apple.com/iphone", "iPhone")
        self.dodaj("https://wns2.notify.windows.com/x", "Edge")
        self.statusy = {ADRES_FCM: 410, ADRES_MOZILLA: 404, "https://wns2.notify.windows.com/x": 201}
        wynik = self.push.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertEqual((wynik["wyslano"], wynik["usunieto"], wynik["bledy"]), (2, 2, []))
        self.assertEqual(sorted(s["nazwa"] for s in self.profil.subskrypcje()), ["Edge", "iPhone"])

    def test_chwilowe_bledy_nie_usuwaja_subskrypcji(self) -> None:
        self.dodaj(ADRES_FCM, "Telefon")
        self.dodaj(ADRES_MOZILLA, "Komputer")
        for blad in (500, 503, 429, 403, 413, 400, TimeoutError("brak odpowiedzi"), ConnectionResetError("zerwane"), OSError("brak sieci"), ValueError("zły klucz")):
            with self.subTest(blad=repr(blad)):
                self.statusy = {ADRES_FCM: blad}
                wynik = self.push.wyslij({"tytul": "t"}, ttl_s=60)
                self.assertEqual((wynik["wyslano"], wynik["usunieto"], wynik["bledy"]), (1, 0, ["Telefon"]))
                self.assertEqual(len(self.profil.subskrypcje()), 2)

    def test_adres_zapisany_recznie_poza_dozwolonymi_uslugami_nie_dostaje_zadania(self) -> None:
        urzadzenie = UrzadzenieProbne("https://obcy.example.org/x")
        self.profil.dodaj_subskrypcje({"id": "obcy", "endpoint": urzadzenie.adres, "p256dh": urzadzenie.subskrypcja()["keys"]["p256dh"], "auth": urzadzenie.subskrypcja()["keys"]["auth"], "nazwa": "Obcy"})
        wynik = self.push.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertEqual((wynik["wyslano"], wynik["bledy"], self.wyslane), (0, ["Obcy"], []))

    def test_proba_wysyla_na_wszystkie_urzadzenia_i_wymaga_urzadzenia(self) -> None:
        with self.assertRaises(BladAkcji) as blad:
            self.push.proba("127.0.0.1")
        self.assertEqual(blad.exception.kod, "nie-ma")
        telefon, komputer = self.dodaj(ADRES_FCM, "Telefon"), self.dodaj(ADRES_MOZILLA, "Komputer")
        wynik = self.push.proba("127.0.0.1")
        self.assertEqual((wynik["ok"], wynik["wyslano"]), (True, 2))
        tresci = {adres: json.loads((telefon if adres == ADRES_FCM else komputer).odszyfruj(cialo)) for adres, _, cialo in self.wyslane}
        self.assertEqual(tresci[ADRES_FCM]["tytul"], "Próbne powiadomienie")
        self.assertEqual({n["TTL"] for _, n, _ in self.wyslane}, {"300"})


class UslugaPushProbna(http.server.ThreadingHTTPServer):
    """Usługa push na localhost: zapisuje żądania i odpowiada zadanym kodem (przekierowanie wskazuje drugi serwer)."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), self.Obsluga)
        self.zadania: list[dict[str, Any]] = []
        self.status = 201
        self.statusy_sciezek: dict[str, int] = {}
        self.cel_przekierowania: str | None = None
        self.naglowki_odpowiedzi: dict[str, str] = {}
        self.tresc_odpowiedzi = ""

    class Obsluga(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_: Any) -> None:
            return

        def do_POST(self) -> None:
            dlugosc = int(self.headers.get("Content-Length", "0"))
            self.server.zadania.append({"sciezka": self.path, "naglowki": dict(self.headers), "cialo": self.rfile.read(dlugosc), "metoda": self.command})
            self.send_response(self.server.statusy_sciezek.get(self.path, self.server.status))
            if self.server.cel_przekierowania:
                self.send_header("Location", self.server.cel_przekierowania)
            for nazwa, wartosc in self.server.naglowki_odpowiedzi.items():
                self.send_header(nazwa, wartosc)
            tresc = self.server.tresc_odpowiedzi.encode("utf-8")
            self.send_header("Content-Length", str(len(tresc)))
            self.end_headers()
            self.wfile.write(tresc)


class TestZUslugaPushNaLocalhost(PodstawaPush):
    def setUp(self) -> None:
        super().setUp()
        self.usluga = UslugaPushProbna()
        self.drugi = UslugaPushProbna()
        for serwer in (self.usluga, self.drugi):
            watek = threading.Thread(target=serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
            watek.start()
            self.addCleanup(lambda s=serwer, w=watek: (s.shutdown(), s.server_close(), w.join(5)))
        transport = functools.partial(wyslij_http, adres_ip_dozwolony=lambda adres_ip: adres_ip == "127.0.0.1")
        self.na_zywo = PowiadomieniaPush(self.profil, self.klucze, lambda: "https://diagnostyka.example.pl", transport=transport,
                                         sprawdz_adres=lambda adres: adres.startswith("http://127.0.0.1:"), zegar=self.zegar)
        self.na_zywo.przygotuj()
        self.adres = f"http://127.0.0.1:{self.usluga.server_address[1]}/push/jeden"
        self.urzadzenie = UrzadzenieProbne(self.adres)
        self.na_zywo.zapisz_subskrypcje({"subskrypcja": self.urzadzenie.subskrypcja(), "nazwa": "Telefon"}, "127.0.0.1")

    def test_prawdziwe_zadanie_http_ma_naglowki_dlugosci_i_tresc_zgodne_z_rfc(self) -> None:
        wynik = self.na_zywo.wyslij({"tytul": "Alarm krytyczny: danaco-server", "tresc": "Brak łączności", "adres": "/#/serwer/danaco-server", "tag": "alarm-1"}, ttl_s=43200)
        self.assertEqual(wynik, {"wyslano": 1, "usunieto": 0, "bledy": []})
        zadanie = self.usluga.zadania[0]
        naglowki = {k.lower(): v for k, v in zadanie["naglowki"].items()}
        self.assertEqual((zadanie["metoda"], zadanie["sciezka"]), ("POST", "/push/jeden"))
        self.assertEqual((naglowki["content-encoding"], naglowki["content-type"], naglowki["ttl"], naglowki["urgency"]), ("aes128gcm", "application/octet-stream", "43200", "high"))
        self.assertEqual(int(naglowki["content-length"]), len(zadanie["cialo"]))
        self.assertLessEqual(len(zadanie["cialo"]), 4096)
        sprawdz_naglowek_vapid(self, naglowki["authorization"], self.adres, self.klucze, "https://diagnostyka.example.pl", TERAZ)
        self.assertEqual(json.loads(self.urzadzenie.odszyfruj(zadanie["cialo"]))["tag"], "alarm-1")

    def test_wyslij_http_zwraca_kod_z_naglowkami_diagnostycznymi_i_poczatkiem_tresci(self) -> None:
        self.usluga.status = 429
        self.usluga.naglowki_odpowiedzi = {"Retry-After": "30", "X-WNS-Status": "dropped", "X-Inne": "pomijane"}
        self.usluga.tresc_odpowiedzi = "za duzo zadan"
        odpowiedz = wyslij_http(self.adres, {}, b"tresc", adres_ip_dozwolony=lambda adres_ip: adres_ip == "127.0.0.1")
        self.assertEqual(odpowiedz, 429)
        self.assertEqual(odpowiedz.naglowki, {"retry-after": "30", "x-wns-status": "dropped"})
        self.assertEqual(odpowiedz.tresc, "za duzo zadan")
        with mock.patch("danaco_diagnostic.push_notifications.dziennik"):
            wynik = self.na_zywo.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertEqual(wynik["bledy"], ["Telefon"])
        self.assertEqual(self.na_zywo.gotowe_urzadzenia(), [], "Retry-After z prawdziwej odpowiedzi wstrzymał urządzenie")

    def test_odpowiedzi_404_410_usuwaja_subskrypcje(self) -> None:
        for status in (404, 410):
            urzadzenie = UrzadzenieProbne(f"http://127.0.0.1:{self.usluga.server_address[1]}/push/wygasla-{status}")
            self.na_zywo.zapisz_subskrypcje({"subskrypcja": urzadzenie.subskrypcja(), "nazwa": f"Wygasle {status}"}, "127.0.0.1")
            self.usluga.statusy_sciezek[f"/push/wygasla-{status}"] = status
        wynik = self.na_zywo.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertEqual((wynik["wyslano"], wynik["usunieto"], wynik["bledy"]), (1, 2, []))
        self.assertEqual([s["nazwa"] for s in self.profil.subskrypcje()], ["Telefon"])

    def test_przekierowanie_nie_jest_wykonywane(self) -> None:
        self.usluga.status = 307
        self.usluga.cel_przekierowania = f"http://127.0.0.1:{self.drugi.server_address[1]}/obce"
        wynik = self.na_zywo.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertEqual((wynik["wyslano"], wynik["bledy"]), (0, ["Telefon"]))
        self.assertEqual(self.drugi.zadania, [])

    def test_zamkniety_port_to_blad_a_nie_wyjatek(self) -> None:
        self.usluga.shutdown()
        self.usluga.server_close()
        wynik = self.na_zywo.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertEqual((wynik["wyslano"], wynik["bledy"]), (0, ["Telefon"]))

    def test_polaczenie_tylko_z_publicznym_adresem_ip_nawet_gdy_nazwa_przeszla_sprawdzenie(self) -> None:
        port = self.usluga.server_address[1]
        for adres in (f"http://127.0.0.1:{port}/push/jeden", f"http://localhost:{port}/push/jeden", f"https://localhost:{port}/push/jeden"):
            with self.subTest(adres=adres), self.assertRaises(OSError):
                wyslij_http(adres, {}, b"tresc")
        self.assertEqual(self.usluga.zadania, [])
        for adres_ip in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1", "fd00::1", "100.64.0.1"):
            self.assertFalse(push.adres_ip_publiczny(adres_ip), adres_ip)
        self.assertTrue(push.adres_ip_publiczny("142.250.74.106"))


class TestWstrzymaniaPoOdmowie(PodstawaPush):
    """Odpowiedzi 429/503 wstrzymują wysyłkę na urządzenie (Retry-After albo 60 s, potem dłużej), zamiast ponawiać przy każdym odświeżeniu."""

    def test_czas_wstrzymania_z_naglowka_i_domyslny(self) -> None:
        self.assertEqual(czas_wstrzymania("120", None, TERAZ), 120)
        self.assertEqual(czas_wstrzymania("999999", None, TERAZ), push.MAKS_WSTRZYMANIE_S)
        self.assertEqual(czas_wstrzymania("Wed, 21 Oct 2026 07:28:00 GMT", None, 1_792_567_620.0), 60)
        self.assertEqual(czas_wstrzymania(None, None, TERAZ), push.WSTRZYMANIE_DOMYSLNE_S)
        self.assertEqual(czas_wstrzymania(None, 60, TERAZ), 120)
        self.assertEqual(czas_wstrzymania("zepsute", 3000, TERAZ), push.MAKS_WSTRZYMANIE_S)

    def test_429_z_retry_after_wstrzymuje_urzadzenie_bez_zadan_do_konca_wstrzymania(self) -> None:
        self.dodaj(ADRES_FCM, "Telefon")
        self.dodaj(ADRES_MOZILLA, "Komputer")
        self.statusy = {ADRES_FCM: OdpowiedzPush(429, {"retry-after": "120"})}
        with mock.patch("danaco_diagnostic.push_notifications.dziennik") as dziennik:
            wynik = self.push.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertEqual((wynik["wyslano"], wynik["bledy"]), (1, ["Telefon"]))
        self.assertIn("wstrzymano na 120 s status=429 retry-after=120", dziennik.blad.call_args.args[0])
        self.assertEqual([s["nazwa"] for s in self.push.gotowe_urzadzenia()], ["Komputer"])
        self.wyslane.clear()
        self.statusy = {}
        self.zegar.przesun(119)
        wynik = self.push.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertEqual(([a for a, _, _ in self.wyslane], wynik["bledy"]), ([ADRES_MOZILLA], ["Telefon"]), "telefon wstrzymany, bez żądania")
        self.zegar.przesun(2)
        self.wyslane.clear()
        self.assertEqual(self.push.wyslij({"tytul": "t"}, ttl_s=60)["wyslano"], 2)
        self.assertEqual(len(self.push.gotowe_urzadzenia()), 2)

    def test_kolejne_odmowy_bez_retry_after_wydluzaja_wstrzymanie(self) -> None:
        self.dodaj(ADRES_FCM, "Telefon")
        self.statusy = {ADRES_FCM: 503}
        self.push.wyslij({"tytul": "t"}, ttl_s=60)
        self.zegar.przesun(61)
        self.push.wyslij({"tytul": "t"}, ttl_s=60)
        self.zegar.przesun(119)
        self.assertEqual(self.push.gotowe_urzadzenia(), [], "drugie wstrzymanie trwa 120 s")
        self.zegar.przesun(2)
        self.assertEqual(len(self.push.gotowe_urzadzenia()), 1)

    def test_odmowa_wns_trafia_do_dziennika_z_naglowkami_diagnostycznymi(self) -> None:
        self.dodaj(ADRES_FCM, "Edge")
        self.statusy = {ADRES_FCM: OdpowiedzPush(406, {"x-wns-status": "dropped", "x-wns-error-description": "Throttle limit"}, "  limit  ")}
        with mock.patch("danaco_diagnostic.push_notifications.dziennik") as dziennik:
            self.push.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertIn("status=406 x-wns-status=dropped x-wns-error-description=Throttle limit tresc=limit", dziennik.blad.call_args.args[0])


class TestWygaslychSubskrypcji(PodstawaPush):
    """Wygasła subskrypcja (404/410) nie znika po cichu: lista wygasłych w profilu, wywołanie usługi (e-mail), odnowienie ze strony."""

    def setUp(self) -> None:
        super().setUp()
        self.zgloszenia: list[tuple[list[dict[str, Any]], int]] = []
        self.push = PowiadomieniaPush(self.profil, self.klucze, lambda: "https://diagnostyka.example.pl", transport=self.transport, zegar=self.zegar,
                                      po_wygasnieciu=lambda wygasle, zostalo: self.zgloszenia.append((wygasle, zostalo)))
        self.push.przygotuj()

    def test_410_zapisuje_wygasla_bez_adresu_i_zglasza_raz(self) -> None:
        adres = "https://wns2-db5p.notify.windows.com/w/?token=tajny"
        self.dodaj(adres, "Komputer z Windows")
        self.statusy = {adres: 410}
        with mock.patch("danaco_diagnostic.push_notifications.dziennik") as dziennik:
            wynik = self.push.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertEqual((wynik["wyslano"], wynik["usunieto"], wynik["bledy"]), (0, 1, []))
        self.assertIn("musi ja odnowic", dziennik.blad.call_args.args[0])
        self.assertEqual(self.profil.subskrypcje(), [])
        widok = self.push.widok()
        self.assertEqual([(w["nazwa"], w["status"]) for w in widok["wygasle"]], [("Komputer z Windows", 410)])
        self.assertNotIn("token=tajny", json.dumps(widok))
        self.assertEqual(len(self.zgloszenia), 1)
        wygasle, zostalo = self.zgloszenia[0]
        self.assertEqual(([w["nazwa"] for w in wygasle], zostalo), (["Komputer z Windows"], 0))

    def test_odnowienie_ze_strony_zdejmuje_urzadzenie_z_listy_wygaslych(self) -> None:
        self.dodaj(ADRES_FCM, "Komputer z Windows")
        self.statusy = {ADRES_FCM: 410}
        with mock.patch("danaco_diagnostic.push_notifications.dziennik"):
            self.push.wyslij({"tytul": "t"}, ttl_s=60)
        nowe = UrzadzenieProbne("https://wns2-db5p.notify.windows.com/w/?token=nowy")
        with mock.patch("danaco_diagnostic.push_notifications.dziennik") as dziennik:
            self.push.zapisz_subskrypcje({"subskrypcja": nowe.subskrypcja(), "nazwa": "Komputer z Windows", "odnowienie": True}, "127.0.0.1")
        self.assertEqual(dziennik.akcja.call_args.kwargs["wynik"], "odnowiono")
        self.assertEqual(self.push.widok()["wygasle"], [])
        self.assertEqual([s["nazwa"] for s in self.profil.subskrypcje()], ["Komputer z Windows"])

    def test_blad_zgloszenia_nie_przerywa_wysylki(self) -> None:
        def zly(_wygasle, _zostalo):
            raise RuntimeError("poczta padła")
        self.push = PowiadomieniaPush(self.profil, self.klucze, lambda: None, transport=self.transport, zegar=self.zegar, po_wygasnieciu=zly)
        self.push.przygotuj()
        self.dodaj(ADRES_FCM, "Telefon")
        self.dodaj(ADRES_MOZILLA, "Komputer")
        self.statusy = {ADRES_FCM: 404}
        with mock.patch("danaco_diagnostic.push_notifications.dziennik"):
            wynik = self.push.wyslij({"tytul": "t"}, ttl_s=60)
        self.assertEqual((wynik["wyslano"], wynik["usunieto"]), (1, 1))

    def test_lista_wygaslych_ma_najwyzej_dziesiec_wpisow(self) -> None:
        self.profil.zapisz_wygasle([{"id": f"id{i}", "nazwa": f"U{i}", "kiedy": None, "status": 410} for i in range(15)])
        self.assertEqual([w["nazwa"] for w in self.profil.wygasle()], [f"U{i}" for i in range(5, 15)])
