"""Atrapy i podstawy przypadków wspólne dla wielu testów: dawniej leżały w pierwszym z testów, który ich potrzebował, a inne testy importowały je
z cudzego modułu testowego (`from .test_uwierzytelnianie import PodstawaUwierzytelniania`). Moduł źródłowy nadal reeksportuje swoje nazwy, więc stare importy działają.

Podstawy przypadków (dziedziczą po `PrzypadekZKatalogiem`): `PodstawaUwierzytelniania`, `PodstawaLogowania`, `PodstawaPush`, `PodstawaKopiowania`,
`PodstawaKosza`, `PodstawaKont`, `PodstawaZapisu`, `PodstawaApiConfig`. Atrapy: `Uwierzytelniacz` (klucz dostępu), `UrzadzenieProbne` (odbiorca push),
`Serwer` (serwer Danaco Config), `FalszywyResolwer`, `FalszywyDocker`, `FalszywePolaczenie` (połączenie z brokerem stref).

Biblioteka `cryptography` jest ładowana dopiero w atrapach, które jej potrzebują, więc import tego modułu nie wymaga jej od testów bez kryptografii.
`PodstawaKont` i `PodstawaApiConfig` dziedziczą po podstawach z modułów testowych innych pakietów prac (`pomoce/zarzadzanie.py` → `test_akcje`, `test_serwer`),
które same importują ten moduł; dlatego powstają przy pierwszym użyciu (`__getattr__` na końcu pliku), a nie przy imporcie (cykl importów).
Nazwy nowych atrap są polskie, zgodnie z decyzją D-45 (`Atrapa…`); dotychczasowe `Falszywy…` zostają do przemianowania w W21.
"""

import base64
import copy
import grp
import hashlib
import json
import os
import pwd
import secrets
import shlex
import socketserver
import struct
import subprocess
import threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock
from urllib.parse import parse_qs, unquote, urlsplit

from danaco_diagnostic import config_zapis, konta_serwera, kopiowanie, kosz_wpisy, uprawnienia
from danaco_diagnostic import powiadomienia_push as push
from danaco_diagnostic.dns_publiczny import BladDns
from danaco_diagnostic.dziennik import Dziennik
from danaco_diagnostic.eksplorator import BladPliku, ZasadyKosza
from danaco_diagnostic.klucze_dostepu import b64url
from danaco_diagnostic.kontekst import Kontekst
from danaco_diagnostic.kosz_wpisy import NAZWA_KATALOGU_ROBOCZEGO, SYSTEMY_PLIKOW_BEZ_KATALOGU_ROBOCZEGO, Korzen
from danaco_diagnostic.logowanie import Logowanie
from danaco_diagnostic.poczta import Poczta
from danaco_diagnostic.powiadomienia_push import KluczeVapid, PowiadomieniaPush
from danaco_diagnostic.profil import Profil
from danaco_diagnostic.ustawienia import Poczta as UstawieniaPoczty
from danaco_diagnostic.ustawienia import Ustawienia, z_slownika
from danaco_diagnostic.uwierzytelnianie import BladAkcji, Uwierzytelnianie

from .konfiguracja_code_cli import KONTO_WLASCICIELA, MIEJSCE_ASYSTENT, git, wykonawca_lokalny, zapisz_json, zapisz_mock, zaufany_katalog_testu, zbuduj_magazyn, zbuduj_repozytorium
from .podstawa import HASLO_PROBNE, FalszywyZegar, PrzypadekZKatalogiem, ustawienia_probne, zapisz_klucz, zapisz_modul_hasla

ID_MIEJSCA = "diagnostic/asystent"


# --- Uwierzytelnianie i logowanie ---


class PodstawaUwierzytelniania(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.zegar = FalszywyZegar(10_000.0)
        self.zegar_unix = FalszywyZegar(1_790_000_000.0)
        self.modul = zapisz_modul_hasla(self.katalog)
        zapisz_klucz(self.katalog)

    def uwierzytelnianie(self, **ustawienia) -> Uwierzytelnianie:
        u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), **ustawienia)
        wynik = Uwierzytelnianie(u, self.zegar, self.zegar_unix)
        wynik.zwloka_po_bledzie_s = 0.0
        return wynik

    def kod(self, funkcja, *argumenty) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty)
        return kontekst.exception.kod


def zaloguj(u: Uwierzytelnianie, zrodlo: str = "10.0.0.1") -> str:
    """Pełne logowanie: hasło, kod (odczytany wprost, jak z e-maila) i sesja."""
    token = u.rozpocznij_logowanie(HASLO_PROBNE, zrodlo)
    u.sprawdz_kod(token, zrodlo, u.nowy_kod(token, zrodlo))
    return u.zakoncz_logowanie(token, zrodlo)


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
        from cryptography.hazmat.primitives.asymmetric import ec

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
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec

        self.licznik = self.licznik + 1 if licznik is None else licznik
        dane = hashlib.sha256(self.rp_id.encode()).digest() + bytes([flagi]) + self.licznik.to_bytes(4, "big")
        klient = self._dane_klienta("webauthn.get", opcje["challenge"])
        podpis = self.klucz.sign(dane + hashlib.sha256(klient).digest(), ec.ECDSA(hashes.SHA256()))
        return {
            "id": b64url(self.identyfikator), "clientDataJSON": b64url(klient),
            "authenticatorData": b64url(dane), "signature": b64url(podpis),
        }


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


# --- Powiadomienia push ---


ADRES_FCM = "https://fcm.googleapis.com/fcm/send/urzadzenie-jeden"
ADRES_MOZILLA = "https://updates.push.services.mozilla.com/wpush/v2/urzadzenie-dwa"
TERAZ = 1_791_300_000.0


def punkt(klucz: Any) -> bytes:
    from cryptography.hazmat.primitives import serialization

    return klucz.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


class UrzadzenieProbne:
    """Strona odbiorcy: klucze, które przeglądarka wysyła w subskrypcji, i odszyfrowanie tego, co przyszło z usługi push."""

    def __init__(self, adres: str = ADRES_FCM) -> None:
        from cryptography.hazmat.primitives.asymmetric import ec

        self.klucz = ec.generate_private_key(ec.SECP256R1())
        self.sekret = os.urandom(16)
        self.adres = adres

    def subskrypcja(self) -> dict[str, Any]:
        return {"endpoint": self.adres, "expirationTime": None, "keys": {"p256dh": push._b64url(punkt(self.klucz)), "auth": push._b64url(self.sekret)}}

    def odszyfruj(self, cialo: bytes) -> bytes:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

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


# --- Pliki: kopiowanie, kosz, uprawnienia ---


def typ_systemu_plikow(katalog: str) -> str:
    """Typ systemu plików katalogu (`tmpfs`, `ext4`…) według `stat -f`; pusty tekst, gdy nie da się ustalić."""
    return subprocess.run(["stat", "-f", "-c", "%T", katalog], capture_output=True, text=True, check=False).stdout.strip()


class PodstawaKopiowania(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        # Program nie tworzy prywatnego katalogu roboczego kopii na tmpfs ani w nakładce (`SYSTEMY_PLIKOW_BEZ_KATALOGU_ROBOCZEGO`), więc
        # te testy wymagają katalogu tymczasowego na zwykłym dysku; inaczej padają z przyczyn, których test nie bada.
        typ = typ_systemu_plikow(str(self.katalog))
        if typ in SYSTEMY_PLIKOW_BEZ_KATALOGU_ROBOCZEGO:
            self.skipTest(f"Katalog tymczasowy leży na systemie plików {typ}, na którym program nie tworzy katalogu roboczego kopii (ustaw TMPDIR na zwykły dysk).")
        self.k = str(self.katalog)
        self.zrodlo = self.katalog / "zrodlo"
        self.cel = self.katalog / "cel"
        self.zrodlo.mkdir()
        self.cel.mkdir()
        (self.zrodlo / "plik.txt").write_text("treść\n", encoding="utf-8")
        os.chmod(self.zrodlo / "plik.txt", 0o640)
        (self.zrodlo / "katalog" / "glebiej").mkdir(parents=True)
        (self.zrodlo / "katalog" / "glebiej" / "a.txt").write_text("a")
        os.symlink("plik.txt", self.zrodlo / "link")
        os.symlink(self.k + "/zrodlo/katalog", self.zrodlo / "link-do-katalogu")
        self.kosz = self.katalog / "kosz"
        self.kosz.mkdir()
        nakladka = self.katalog / "rm-kosz"
        nakladka.write_text(f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] && exec mv -- "$3" {shlex.quote(str(self.kosz))}/\nexit 9\n', encoding="utf-8")
        nakladka.chmod(0o755)
        self.z_koszem = ZasadyKosza(nakladka)
        self.bez_kosza = ZasadyKosza(None)
        self.korzenie = [Korzen(str(self.kosz), self.k)]

    def kod(self, funkcja, *argumenty, **nazwane) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            funkcja(*argumenty, **nazwane)
        return kontekst.exception.kod

    def przenies(self, sciezka: str, katalog: str, zasady=None, **reszta):
        return kopiowanie.przenies({"sciezka": sciezka, "katalog": katalog, **reszta}, zasady or self.z_koszem, self.korzenie)

    def kopiuj(self, sciezka: str, katalog: str, zasady=None, **reszta):
        return kopiowanie.kopiuj({"sciezka": sciezka, "katalog": katalog, **reszta}, zasady or self.z_koszem, self.korzenie)

    def tymczasowe(self) -> list[str]:
        return [str(p) for p in self.katalog.rglob(".danaco-*") if p.name != NAZWA_KATALOGU_ROBOCZEGO]


ZNACZNIK = "2026-10-07T05-39-29-1064238-22578"


def nazwa_wpisu(nazwa: str, znacznik: str = ZNACZNIK) -> str:
    return f"{znacznik}_{nazwa}"


class PodstawaKosza(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.kosz = self.katalog / "kosz"
        self.zrodlo = self.katalog / "zrodlo"
        self.kosz.mkdir()
        self.zrodlo.mkdir()
        self.nakladka = self.katalog / "rm-kosz"
        self.nakladka.write_text(
            f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] || exit 9\nmv -- "$3" "{self.kosz}/2026-10-07T11-00-00-$$-1_$(basename "$3")"\n', encoding="utf-8")
        self.nakladka.chmod(0o755)
        self.zasady = ZasadyKosza(self.nakladka)
        for zalozenie in (mock.patch.object(kosz_wpisy, "_montowania_dyskow", return_value=[]),
                          mock.patch.object(kosz_wpisy, "nastepne_czyszczenie", return_value=1791409500),
                          mock.patch.object(kosz_wpisy, "_wiek_wpisu_s", return_value=86400)):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def wpis(self, katalog_zrodlowy: Path, nazwa: str, tresc: str | None = "x", znacznik: str = ZNACZNIK) -> Path:
        """Wpis w koszu odwzorowujący `katalog_zrodlowy` (plik z treścią albo katalog, gdy `tresc` to None)."""
        miejsce = self.kosz / str(katalog_zrodlowy).lstrip("/")
        miejsce.mkdir(parents=True, exist_ok=True)
        sciezka = miejsce / nazwa_wpisu(nazwa, znacznik)
        if tresc is None:
            sciezka.mkdir()
        else:
            sciezka.write_text(tresc, encoding="utf-8")
        return sciezka

    def przywroc(self, *wpisy: Path, konflikt: str = "zapytaj") -> list[dict]:
        return kosz_wpisy.przywroc({"wpisy": [str(w) for w in wpisy], "konflikt": konflikt}, self.kosz, self.zasady)["wyniki"]


JA = pwd.getpwuid(os.getuid()).pw_name
MOJA_GRUPA = grp.getgrgid(os.getgid()).gr_name


def dozwolone_drzewo(prefiks: str):
    """Katalog próbny uchodzi za drzewo /srv (reguły ukrytych wpisów, kluczy SSH itd. dalej działają); reszta ścieżek jest oceniana prawdziwymi zasadami."""
    oryginal = uprawnienia.ostrzezenie_skladnikow
    przedrostek = [c for c in prefiks.split("/") if c]

    def ocena(czesci: list[str]) -> str | None:
        if czesci[:len(przedrostek)] == przedrostek and len(czesci) > len(przedrostek):
            return oryginal(["srv", *czesci[len(przedrostek):]])
        return oryginal(czesci)

    return mock.patch.object(uprawnienia, "ostrzezenie_skladnikow", ocena)


# --- Danaco Config ---


SCIEZKA_MIEJSCA = "danaco-code-cli-config/danaco-diagnostic/asystent"


class Serwer:
    """Jeden serwer próbny: repozytorium `danaco-config`, magazyn Code CLI, atrapa programu i ustawienia."""

    def __init__(self, katalog: Path, nazwa: str, repozytorium: Path | None = None, sasiedzi: list[dict[str, Any]] | None = None, publikacja: bool = True) -> None:
        self.katalog = katalog
        self.magazyn = katalog / "code-cli"
        zbuduj_magazyn(self.magazyn)
        self.korzen = repozytorium or zbuduj_repozytorium(
            katalog, {ID_MIEJSCA: self.pola_poczatkowe()}, {ID_MIEJSCA: {"instrukcja": "Pracuj po polsku.", "zasady": "Nie ujawniaj sekretów."}},
        )
        self.program = zapisz_mock(katalog / "danaco-code-cli", self.magazyn, self.korzen / "danaco-code-cli-config")
        self.u: Ustawienia = z_slownika({
            "serwer": nazwa, "serwer_akcji": "danaco-nexus", "wyjscie": str(katalog / "wyjscie"), "sasiedzi": sasiedzi or [], "email_wlasciciela": "wlasciciel@example.org",
            "danaco_config": {
                "korzen": str(self.korzen), "magazyn": str(self.magazyn), "program": str(self.program), "przechwytywanie": False,
                "publikacja": {"wlaczona": publikacja, "zdalne": "origin", "galaz": "main"},
            },
        })
        self.k = Kontekst(self.u, wykonawca=wykonawca_lokalny)

    @staticmethod
    def pola_poczatkowe() -> dict[str, Any]:
        pola = copy.deepcopy(MIEJSCE_ASYSTENT)
        pola["tresc"] = {"zrodlo": "repozytorium"}
        return pola

    def sterowanie(self, nazwa: str, wlaczone: bool = True) -> None:
        plik = self.magazyn / "sterowanie" / nazwa
        if wlaczone:
            plik.write_text("", encoding="utf-8")
        else:
            plik.unlink(missing_ok=True)

    def zloz(self) -> None:
        kod, wyjscie = wykonawca_lokalny([str(self.program), "render", ID_MIEJSCA], 30)
        assert kod == 0, wyjscie

    def plik_miejsca(self) -> dict[str, Any]:
        return json.loads((self.korzen / SCIEZKA_MIEJSCA / "profile.json").read_text(encoding="utf-8"))

    def head(self) -> str:
        return git(self.korzen, "rev-parse", "HEAD").strip()

    def zloz_zlozone(self, nazwa: str) -> str:
        return (self.magazyn / "profiles" / "diagnostic" / "asystent" / nazwa).read_text(encoding="utf-8")


class PodstawaZapisu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        zaufany_katalog_testu(self)
        self.s = Serwer(self.katalog, "danaco-nexus", sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": KONTO_WLASCICIELA}])
        self.zdalne = self.katalog / "zdalne.git"
        subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(self.zdalne)], check=True)
        git(self.s.korzen, "remote", "add", "origin", str(self.zdalne))
        git(self.s.korzen, "push", "--quiet", "origin", "main")
        self.s.zloz()

    def podglad(self, pola: dict | None = None, tresc: dict | None = None, **dodatkowe: Any) -> dict[str, Any]:
        return config_zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID_MIEJSCA, "pola": pola or {}, "tresc": tresc or {}, **dodatkowe})

    def zapisz(self, propozycja: dict[str, Any]) -> dict[str, Any]:
        return config_zapis.zapisz(self.s.k, self.s.u, {"miejsce": ID_MIEJSCA, "propozycja": propozycja["propozycja"]})

    def odmowa(self, funkcja: Any, *argumenty: Any, **nazwane: Any) -> BladAkcji:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty, **nazwane)
        return kontekst.exception

    def stan_git(self) -> str:
        return git(self.s.korzen, "status", "--porcelain")


# --- Zarządzanie kontami serwera ---


PASSWD = """root:x:0:0:root:/root:/bin/bash
nobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin
danaco-official:x:1001:1001::/home/danaco-official:/bin/bash
jan:x:1005:1005::/home/jan:/bin/bash
ola:x:1006:1006::/home/ola:/usr/sbin/nologin
danaco-usluga:x:1010:1010::/nonexistent:/usr/sbin/nologin
lacznik:x:1011:1011::/home/lacznik:/bin/bash
daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin
"""
GROUP = """root:x:0:
users:x:100:
sudo:x:27:danaco-official
docker:x:116:danaco-official,jan
kvm:x:36:
danaco-official:x:1001:
jan:x:1005:
ola:x:1006:
danaco-usluga:x:1010:
lacznik:x:1011:
druzyna:x:1100:
ekran:x:1300:
operatorzy:x:1400:
nieuzywana:x:1450:
szefowie:x:1600:
wielowierszowa:x:1700:
komentarz:x:1800:
"""
SUDOERS = """Defaults env_reset
User_Alias OPERATORZY = %operatorzy, ola
User_Alias NIEUZYWANY = %nieuzywana
# %komentarz ALL=(ALL) ALL
root ALL=(ALL:ALL) ALL
%danaco-official ALL=(ALL) ALL
%sudo ALL=(ALL:ALL) ALL
OPERATORZY ALL=(ALL) NOPASSWD: ALL
jan ALL=(%druzyna) /bin/ls
@includedir /etc/sudoers.d
"""
SUDOERS_DODATKOWE = """%#1600 ALL=(ALL) ALL
%wielowierszowa \\
    ALL=(ALL) ALL
"""
SHADOW = """root:*:20000:0:99999:7:::
danaco-official:$6$abc:20000:0:99999:7:::
jan:$6$abc:20000:0:99999:7:::
ola:!:20000:0:99999:7::0:
danaco-usluga:!:20000:0:99999:7:::
lacznik:!:20000:0:99999:7:::
"""
SHELLS = "# powłoki\n/bin/sh\n/bin/bash\n/usr/sbin/nologin\n"


def zapisz(korzen: Path, sciezka: str, tresc: str | bytes) -> None:
    plik = korzen / sciezka
    plik.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(tresc, bytes):
        plik.write_bytes(tresc)
    else:
        plik.write_text(tresc, encoding="utf-8")


def wpis_lastlog(czas: int, linia: str, host: str) -> bytes:
    return struct.pack("<i32s256s", czas, linia.encode(), host.encode())


def _zbuduj_podstawe_kont() -> type:
    from .zarzadzanie import PodstawaZarzadzania  # import leniwy: `pomoce/zarzadzanie.py` importuje `test_akcje`, a ten importuje ten moduł

    from danaco_diagnostic.akcje import Akcje

    class PodstawaKont(PodstawaZarzadzania):
        def setUp(self) -> None:
            super().setUp()
            self.u = ustawienia_probne(
                self.katalog, haslo_modul=str(self.modul), sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "lacznik"}],
            )
            self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
            for plik, tresc in (("etc/passwd", PASSWD), ("etc/group", GROUP), ("etc/shadow", SHADOW), ("etc/shells", SHELLS), ("etc/sudoers", SUDOERS), ("etc/sudoers.d/dodatkowe", SUDOERS_DODATKOWE)):
                zapisz(self.korzen, plik, tresc)
            lastlog = bytearray(konta_serwera.ROZMIAR_WPISU_LASTLOG * 1010)
            lastlog[1005 * konta_serwera.ROZMIAR_WPISU_LASTLOG:1006 * konta_serwera.ROZMIAR_WPISU_LASTLOG] = wpis_lastlog(1_789_000_000, "pts/0", "10.0.0.5")
            zapisz(self.korzen, "var/log/lastlog", bytes(lastlog))
            zapisz(self.korzen, "home/jan/.ssh/authorized_keys", "# komentarz\nssh-ed25519 AAAA jan@laptop\n\nssh-ed25519 BBBB jan@telefon\n")
            self.kod_polecenia = 0
            self.zmienia_stan = True

        def odczyt(self) -> dict[str, Any]:
            return konta_serwera.odczytaj(Kontekst(self.u, korzen=self.korzen))

        def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
            if argv[0] not in ("useradd", "chage", "gpasswd"):
                return None
            if self.kod_polecenia:
                return self.kod_polecenia, "useradd: nie można zapisać\n"
            if not self.zmienia_stan:
                return 0, ""
            if argv[0] == "useradd":
                nazwa = argv[-1]
                dom = argv[argv.index("--home-dir") + 1]
                zapisz(self.korzen, "etc/passwd", (self.korzen / "etc/passwd").read_text(encoding="utf-8") + f"{nazwa}:x:1200:1200::{dom}:{argv[argv.index('--shell') + 1]}\n")
                zapisz(self.korzen, "etc/shadow", (self.korzen / "etc/shadow").read_text(encoding="utf-8") + f"{nazwa}:!:20000:0:99999:7:::\n")
            elif argv[0] == "chage":
                nazwa, data = argv[-1], argv[argv.index("--expiredate") + 1]
                wiersze = [w.split(":") for w in (self.korzen / "etc/shadow").read_text(encoding="utf-8").splitlines()]
                for w in wiersze:
                    if w[0] == nazwa:
                        w[7] = "" if data == "-1" else data
                zapisz(self.korzen, "etc/shadow", "\n".join(":".join(w) for w in wiersze) + "\n")
            else:
                opcja, konto, grupa = argv[1], argv[2], argv[3]
                wiersze = [w.split(":") for w in (self.korzen / "etc/group").read_text(encoding="utf-8").splitlines()]
                for w in wiersze:
                    if w[0] == grupa:
                        czlonkowie = [c for c in w[3].split(",") if c]
                        w[3] = ",".join([*czlonkowie, konto] if opcja == "--add" else [c for c in czlonkowie if c != konto])
                zapisz(self.korzen, "etc/group", "\n".join(":".join(w) for w in wiersze) + "\n")
            return 0, ""

    return PodstawaKont


def _zbuduj_podstawe_api_config() -> type:
    from danaco_diagnostic.config_usluga import DanacoConfigUslugi
    from danaco_diagnostic.odczyty_zarzadzania import OdczytySerwerow

    from ..test_config_wersje import stan as stan_automatu_probny
    from ..test_serwer import PodstawaSerwera

    class PodstawaApiConfig(PodstawaSerwera):
        def setUp(self) -> None:
            super().setUp()
            zaufany_katalog_testu(self)
            pola = copy.deepcopy(MIEJSCE_ASYSTENT)
            pola["tresc"] = {"zrodlo": "repozytorium"}
            self.magazyn = self.katalog / "code-cli"
            zbuduj_magazyn(self.magazyn)
            self.korzen = zbuduj_repozytorium(self.katalog, {ID_MIEJSCA: pola}, {ID_MIEJSCA: {"instrukcja": "Poufna instrukcja miejsca."}})
            zapisz_mock(self.katalog / "danaco-code-cli", self.magazyn, self.korzen / "danaco-code-cli-config")
            zapisz_json(self.magazyn / "stan-automatu.json", stan_automatu_probny())
            self.akcje.wykonawca = wykonawca_lokalny
            self.usluga.config = DanacoConfigUslugi(lambda: self.u, OdczytySerwerow(lambda: self.u), lambda: [])
            kod, wyjscie = wykonawca_lokalny([str(self.katalog / "danaco-code-cli"), "render", ID_MIEJSCA], 30)
            self.assertEqual(kod, 0, wyjscie)
            self.sesja = self.zaloguj()
            self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.sesja}

        def get(self, sciezka: str) -> tuple[int, dict[str, Any]]:
            status, _, dane = self.json("GET", sciezka, None, self.naglowki)
            return status, dane

        def post(self, sciezka: str, tresc: dict[str, Any]) -> tuple[int, dict[str, Any]]:
            status, _, dane = self.json("POST", sciezka, tresc, self.naglowki)
            return status, dane

    return PodstawaApiConfig


# --- Atrapy, które dawniej istniały w dwóch wersjach (A10-07) ---


class FalszywyResolwer:
    """Rozwiązywanie nazw DNS (`rozwiaz(nazwa, typ)`): rekordy A to lista zwracana dla każdej nazwy albo słownik nazwa → adresy, rekordy MX to słownik
    nazwa → lista rekordów; nazwy z `bledne` i każda nazwa przy `blad=True` kończą się błędem DNS. Bez argumentów odpowiada adresem 127.0.0.1."""

    def __init__(self, a: list[str] | dict[str, list[str]] | None = None, mx: dict[str, list[Any]] | None = None, bledne: tuple[str, ...] = (), blad: bool = False) -> None:
        self.a = ["127.0.0.1"] if a is None else a
        self.mx = mx or {}
        self.bledne, self.blad = bledne, blad

    def rozwiaz(self, nazwa: str, typ: str) -> list:
        if self.blad or nazwa in self.bledne:
            raise BladDns("brak odpowiedzi")
        if typ == "A":
            return list(self.a.get(nazwa, []) if isinstance(self.a, dict) else self.a)
        if typ == "MX":
            return list(self.mx.get(nazwa, []))
        return []


class FalszywyDocker:
    """Serwer HTTP na gnieździe uniksowym, który odpowiada jak demon Dockera na kilka potrzebnych punktów API.

    `FalszywyDocker(katalog)` zakłada gniazdo `docker.sock` w katalogu, a `FalszywyDocker(sciezka_gniazda)` — pod podaną ścieżką. Kontenery dodaje się metodą
    `dodaj` (stan w `kontenery`, wykonane żądania w `zadania`; `kod_zmiany`, `zostaw_po_usunieciu` i `autousuwanie` sterują odpowiedziami na zmiany).
    Test zbieracza może zamiast tego podać gotową odpowiedź na `GET /containers/json` (`lista`) i odpowiedzi inspekcji (`szczegoly`: identyfikator → obiekt)
    w kształcie surowego API Dockera."""

    def __init__(self, gniazdo: Path | str, lista: list[dict[str, Any]] | None = None, szczegoly: dict[str, dict[str, Any]] | None = None) -> None:
        sciezka = Path(gniazdo)
        self.sciezka = str(sciezka / "docker.sock" if sciezka.is_dir() else sciezka)
        self.kontenery: dict[str, dict[str, Any]] = {}
        self.zadania: list[tuple[str, str]] = []
        self.kod_zmiany = 204
        self.zostaw_po_usunieciu = False
        self.autousuwanie = False
        self.dziennik: dict[str, bytes] = {}
        self.lista, self.szczegoly = lista, szczegoly
        falszywy = self

        class Obsluga(BaseHTTPRequestHandler):
            def log_message(self, *_: Any) -> None:
                return

            def odpowiedz(self, status: int, tresc: bytes = b"") -> None:
                self.send_response(status)
                self.send_header("Content-Length", str(len(tresc)))
                self.end_headers()
                self.wfile.write(tresc)

            def _rozbierz(self) -> tuple[str, list[str], dict[str, list[str]]]:
                adres = urlsplit(self.path)
                return adres.path, [unquote(c) for c in adres.path.strip("/").split("/")], parse_qs(adres.query)

            def do_GET(self) -> None:
                falszywy.zadania.append(("GET", self.path))
                sciezka, czesci, zapytanie = self._rozbierz()
                if sciezka == "/containers/json" and "filters" not in zapytanie:
                    lista = falszywy.lista if falszywy.lista is not None else [{"Id": k["Id"], "Names": ["/" + n]} for n, k in falszywy.kontenery.items()]
                    return self.odpowiedz(200, json.dumps(lista).encode())
                if sciezka == "/containers/json":
                    filtry = json.loads(zapytanie["filters"][0])
                    projekt = filtry["label"][0].split("=", 1)[1]
                    wynik = [{"Names": ["/" + n]} for n, k in falszywy.kontenery.items() if k["Config"]["Labels"].get("com.docker.compose.project") == projekt and k["State"]["Running"]]
                    return self.odpowiedz(200, json.dumps(wynik).encode())
                if falszywy.szczegoly is not None and len(czesci) > 2 and czesci[2] == "json":
                    if czesci[1] not in falszywy.szczegoly:
                        return self.odpowiedz(404, b'{"message":"brak"}')
                    return self.odpowiedz(200, json.dumps(falszywy.szczegoly[czesci[1]]).encode())
                nazwa = falszywy.rozwiaz(czesci[1])
                if nazwa is None:
                    return self.odpowiedz(404, b'{"message":"No such container"}')
                if czesci[2] == "json":
                    return self.odpowiedz(200, json.dumps(falszywy.kontenery[nazwa]).encode())
                return self.odpowiedz(200, falszywy.dziennik.get(nazwa, b""))

            def do_POST(self) -> None:
                falszywy.zadania.append(("POST", self.path))
                _, czesci, _ = self._rozbierz()
                nazwa, polecenie = falszywy.rozwiaz(czesci[1]), czesci[2]
                if nazwa is None:
                    return self.odpowiedz(404, b"{}")
                if falszywy.kod_zmiany != 204:
                    return self.odpowiedz(falszywy.kod_zmiany, json.dumps({"message": "driver failed: password=sekret123"}).encode())
                stan = falszywy.kontenery[nazwa]["State"]
                if polecenie == "stop":
                    stan.update({"Running": False, "Status": "exited", "Paused": False})
                    if falszywy.autousuwanie:
                        del falszywy.kontenery[nazwa]
                elif polecenie == "pause":
                    stan.update({"Paused": True, "Status": "paused"})
                elif polecenie == "unpause":
                    stan.update({"Paused": False, "Status": "running"})
                else:
                    stan.update({"Running": True, "Status": "running"})
                    stan["StartedAt"] = f"2026-10-07T12:00:{len(falszywy.zadania):02d}Z"
                self.odpowiedz(204)

            def do_DELETE(self) -> None:
                falszywy.zadania.append(("DELETE", self.path))
                _, czesci, zapytanie = self._rozbierz()
                nazwa = falszywy.rozwiaz(czesci[1])
                if nazwa is None:
                    return self.odpowiedz(404, b"{}")
                if falszywy.kod_zmiany != 204:
                    return self.odpowiedz(falszywy.kod_zmiany, json.dumps({"message": "driver failed: password=sekret123"}).encode())
                if falszywy.kontenery[nazwa]["State"]["Running"] and zapytanie.get("force") != ["1"]:
                    return self.odpowiedz(409, b'{"message":"You cannot remove a running container"}')
                if falszywy.zostaw_po_usunieciu:
                    return self.odpowiedz(204)
                del falszywy.kontenery[nazwa]
                self.odpowiedz(204)

        class Serwer(socketserver.ThreadingUnixStreamServer):
            daemon_threads = True

        self.serwer = Serwer(self.sciezka, Obsluga)
        self.watek = threading.Thread(target=self.serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.watek.start()

    def rozwiaz(self, odwolanie: str) -> str | None:
        """Jak Docker: nazwa, pełny identyfikator albo jednoznaczny prefiks identyfikatora."""
        if odwolanie in self.kontenery:
            return odwolanie
        trafione = [n for n, k in self.kontenery.items() if k["Id"].startswith(odwolanie)]
        return trafione[0] if len(trafione) == 1 else None

    def zatrzymaj(self) -> None:
        self.serwer.shutdown()
        self.serwer.server_close()

    def dodaj(self, nazwa: str, dziala: bool = True, projekt: str | None = None, **pola: Any) -> None:
        etykiety = {"com.docker.compose.project": projekt} if projekt else {}
        self.kontenery[nazwa] = {
            "Id": hashlib.sha256(nazwa.encode()).hexdigest(), "Name": "/" + nazwa,
            "State": {"Running": dziala, "Paused": pola.get("status") == "paused", "StartedAt": "2026-10-07T10:00:00Z", "Status": pola.get("status", "running" if dziala else "exited"), **({"ExitCode": pola["kod_wyjscia"]} if "kod_wyjscia" in pola else {})},
            "Config": {"Image": "obraz:1", "Labels": etykiety, "Tty": pola.get("tty", False)}, "Mounts": pola.get("montowania", []),
            "HostConfig": {"RestartPolicy": {"Name": "unless-stopped"}},
            "NetworkSettings": {"Ports": {"80/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8080"}], "443/tcp": None}},
        }

    def zamknij(self) -> None:
        self.zatrzymaj()


class FalszywePolaczenie:
    """Połączenie z brokerem stref, które zapisuje wysłany nagłówek i oddaje zadane ramki odpowiedzi."""

    wyslane: ClassVar[list[dict]] = []
    ramki_odpowiedzi: ClassVar[list[dict]] = []
    dane: ClassVar[bytes] = b""

    def __init__(self, sciezka: str, czas_s: float) -> None:
        self.sciezka = sciezka

    def wyslij(self, naglowek: dict) -> None:
        FalszywePolaczenie.wyslane.append(naglowek)

    def ramki(self, cel=None):
        if cel is not None:
            cel.write(FalszywePolaczenie.dane)
        yield from FalszywePolaczenie.ramki_odpowiedzi

    def zamknij(self) -> None:
        pass


_PODSTAWY_LENIWE = {"PodstawaKont": _zbuduj_podstawe_kont, "PodstawaApiConfig": _zbuduj_podstawe_api_config}


def __getattr__(nazwa: str) -> Any:
    """Podstawy zależne od modułów testowych innych pakietów prac powstają przy pierwszym użyciu (zob. opis modułu) i są zapamiętywane."""
    if nazwa not in _PODSTAWY_LENIWE:
        raise AttributeError(f"module {__name__!r} has no attribute {nazwa!r}")
    klasa = _PODSTAWY_LENIWE[nazwa]()
    klasa.__qualname__ = nazwa
    globals()[nazwa] = klasa
    return klasa
