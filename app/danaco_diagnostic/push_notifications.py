# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Powiadomienia push na telefon i komputer właściciela (Web Push).

Treść jest szyfrowana kluczami subskrypcji urządzenia (RFC 8291, kodowanie aes128gcm z RFC 8188), a żądanie do usługi
push przeglądarki (Google, Apple, Mozilla, Microsoft) podpisuje klucz serwera aplikacji (VAPID, RFC 8292). Klucz serwera
leży w pliku 0600 obok profilu i powstaje przy pierwszym uruchomieniu usługi na serwerze naprawczym. Subskrypcje urządzeń
są częścią profilu właściciela. Subskrypcja, o której usługa push odpowie 404 albo 410, wygasła i jest usuwana; profil
zapamiętuje ją na liście wygasłych (strona pokazuje ją właścicielowi i po identyfikatorze wie, że własną subskrypcję trzeba
utworzyć od nowa), a usługa dostaje wywołanie `po_wygasnieciu` (e-mail do właściciela: bez niego push cicho przestaje działać).
Edge na Windows (WNS) i Chrome zmieniają adres subskrypcji bez zdarzenia `pushsubscriptionchange`, więc strona przy każdym
otwarciu porównuje subskrypcję przeglądarki z listą i sama ją odnawia (komponent telefon). Odpowiedź 429 albo 503 wstrzymuje
wysyłkę na to urządzenie na czas z nagłówka Retry-After (bez niego 60 s, potem dwa razy dłużej, najwyżej godzinę), żeby
ponawianie co odświeżenie nie przedłużało ograniczenia; w dzienniku zostaje kod i nagłówki diagnostyczne usługi push.
"""

import base64
import email.utils
import hashlib
import http.client
import ipaddress
import json
import os
import socket
import ssl
import threading
import time
import urllib.parse
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .log import dziennik
from .context import iso
from .files import zapisz_atomowo
from .profile import MAKS_DLUGOSC_NAZWY, MAKS_SUBSKRYPCJI, Profil
from .authentication import BladAkcji

ROZMIAR_REKORDU = 4096
DLUGOSC_NAGLOWKA_B = 16 + 4 + 1 + 65
NARZUT_REKORDU_B = 1 + 16
# Usługi push przyjmują co najmniej 4096 bajtów całego ciała żądania (RFC 8291, rozdz. 4).
MAKS_TRESC_B = ROZMIAR_REKORDU - DLUGOSC_NAGLOWKA_B - NARZUT_REKORDU_B
DLUGOSC_KLUCZA_URZADZENIA_B = 65
DLUGOSC_SEKRETU_B = 16
CZAS_WYSYLKI_S = 10
WAZNOSC_PODPISU_S = 12 * 3600
MAKS_DLUGOSC_ADRESU = 1000
DLUGOSC_IDENTYFIKATORA = 24
STATUSY_WYGASLEJ_SUBSKRYPCJI = (404, 410)
# Usługa push ogranicza wysyłkę (RFC 8030, rozdz. 8.4; WNS: 429/503 z Retry-After). Wstrzymanie domyślne i największe.
STATUSY_WSTRZYMANIA = (429, 503)
WSTRZYMANIE_DOMYSLNE_S = 60
MAKS_WSTRZYMANIE_S = 3600
# Nagłówki odpowiedzi, które tłumaczą odmowę (WNS opisuje błąd w X-WNS-*, FCM i Mozilla w treści); bez danych urządzenia.
NAGLOWKI_DIAGNOSTYCZNE = ("retry-after", "x-wns-status", "x-wns-error-description", "x-wns-deviceconnectionstatus",
                          "x-wns-notificationstatus", "x-wns-msg-id", "ms-cv")
MAKS_TRESC_ODPOWIEDZI = 300
# Adres subskrypcji podaje przeglądarka, a usługa wysyła pod niego żądanie z serwera właściciela, więc dozwolone są tylko
# usługi push znanych przeglądarek: Chrome i Edge na Androidzie (FCM), Firefox, Safari i iOS, Edge na Windows (WNS).
USLUGI_PUSH = ("fcm.googleapis.com", "push.services.mozilla.com", "push.apple.com", "notify.windows.com")


def _z_b64url(tekst: Any) -> bytes:
    if not isinstance(tekst, str) or len(tekst) > 2048:
        raise ValueError("Pole nie jest tekstem base64url.")
    try:
        return base64.urlsafe_b64decode(tekst + "=" * (-len(tekst) % 4))
    except ValueError as blad:
        raise ValueError("Pole nie jest tekstem base64url.") from blad


def _b64url(dane: bytes) -> str:
    return base64.urlsafe_b64encode(dane).rstrip(b"=").decode("ascii")


def _punkt(klucz: ec.EllipticCurvePublicKey) -> bytes:
    return klucz.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def adres_dozwolony(adres: Any) -> bool:
    """True dla adresu https jednej ze znanych usług push, bez danych logowania i z domyślnym portem."""
    if not isinstance(adres, str) or not 0 < len(adres) <= MAKS_DLUGOSC_ADRESU or not (adres.isascii() and adres.isprintable()) or " " in adres:
        return False
    try:
        czesci = urllib.parse.urlsplit(adres)
        port = czesci.port
    except ValueError:
        return False
    if czesci.scheme != "https" or czesci.username or czesci.password or port not in (None, 443) or not czesci.hostname:
        return False
    host = czesci.hostname.lower()
    return any(host == usluga or host.endswith("." + usluga) for usluga in USLUGI_PUSH)


def identyfikator_subskrypcji(adres: str) -> str:
    """Skrót adresu subskrypcji; strona liczy ten sam skrót, żeby rozpoznać na liście własne urządzenie."""
    return hashlib.sha256(adres.encode("utf-8")).hexdigest()[:DLUGOSC_IDENTYFIKATORA]


def zaszyfruj(tresc: bytes, klucz_urzadzenia: bytes, sekret: bytes, *, klucz_serwera: ec.EllipticCurvePrivateKey | None = None,
              sol: bytes | None = None) -> bytes:
    """Ciało żądania push: nagłówek (sól, rozmiar rekordu, klucz publiczny nadawcy) i jeden rekord AES-128-GCM.

    Klucz nadawcy i sól losuje się przy każdej wiadomości; parametry nazwane służą tylko do powtórzenia wektora z RFC 8291."""
    if len(tresc) > MAKS_TRESC_B:
        raise ValueError(f"Treść powiadomienia ma {len(tresc)} B, a dopuszczalne jest {MAKS_TRESC_B} B.")
    if len(klucz_urzadzenia) != DLUGOSC_KLUCZA_URZADZENIA_B or len(sekret) != DLUGOSC_SEKRETU_B:
        raise ValueError("Klucz urządzenia albo sekret uwierzytelniania mają zły rozmiar.")
    publiczny_urzadzenia = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), klucz_urzadzenia)
    klucz_serwera = klucz_serwera or ec.generate_private_key(ec.SECP256R1())
    sol = sol if sol is not None else os.urandom(16)
    publiczny_serwera = _punkt(klucz_serwera.public_key())
    wspolny = klucz_serwera.exchange(ec.ECDH(), publiczny_urzadzenia)
    material = HKDF(hashes.SHA256(), 32, sekret, b"WebPush: info\x00" + klucz_urzadzenia + publiczny_serwera).derive(wspolny)
    klucz_szyfru = HKDF(hashes.SHA256(), 16, sol, b"Content-Encoding: aes128gcm\x00").derive(material)
    jednorazowa = HKDF(hashes.SHA256(), 12, sol, b"Content-Encoding: nonce\x00").derive(material)
    zaszyfrowane = AESGCM(klucz_szyfru).encrypt(jednorazowa, tresc + b"\x02", None)
    naglowek = sol + ROZMIAR_REKORDU.to_bytes(4, "big") + bytes([len(publiczny_serwera)]) + publiczny_serwera
    return naglowek + zaszyfrowane


class KluczeVapid:
    """Klucz serwera aplikacji (VAPID) w pliku 0600: 32 bajty klucza prywatnego w base64url. Nie trafia do dziennika ani API."""

    def __init__(self, plik: Path) -> None:
        self.plik = plik
        self._klucz: ec.EllipticCurvePrivateKey | None = None
        self._blokada = threading.Lock()

    def klucz(self) -> ec.EllipticCurvePrivateKey:
        """Klucz z pliku; gdy pliku nie ma, powstaje nowy. Uszkodzonego pliku nie nadpisuje, bo unieważniłby subskrypcje."""
        with self._blokada:
            if self._klucz is None:
                self._klucz = self._wczytaj() or self._utworz()
            return self._klucz

    def _wczytaj(self) -> ec.EllipticCurvePrivateKey | None:
        try:
            surowy = self.plik.read_text(encoding="ascii").strip()
        except FileNotFoundError:
            return None
        wartosc = _z_b64url(surowy)
        if len(wartosc) != 32:
            raise ValueError(f"Plik {self.plik} nie zawiera klucza VAPID.")
        return ec.derive_private_key(int.from_bytes(wartosc, "big"), ec.SECP256R1())

    def _utworz(self) -> ec.EllipticCurvePrivateKey:
        klucz = ec.generate_private_key(ec.SECP256R1())
        zapisz_atomowo(self.plik, _b64url(klucz.private_numbers().private_value.to_bytes(32, "big")) + "\n", 0o600)
        dziennik.info("powiadomienia push: utworzono klucz VAPID")
        return klucz

    @property
    def publiczny(self) -> str:
        return _b64url(_punkt(self.klucz().public_key()))

    def naglowek_autoryzacji(self, adres_subskrypcji: str, temat: str, teraz: float) -> str:
        """Wartość nagłówka Authorization (RFC 8292): token JWT ES256 dla źródła usługi push i klucz publiczny."""
        czesci = urllib.parse.urlsplit(adres_subskrypcji)
        roszczenia = {"aud": f"{czesci.scheme}://{czesci.netloc}", "exp": int(teraz) + WAZNOSC_PODPISU_S, "sub": temat}
        naglowek_jwt = {"typ": "JWT", "alg": "ES256"}
        podpisywane = ".".join(_b64url(json.dumps(czesc, separators=(",", ":")).encode("ascii")) for czesc in (naglowek_jwt, roszczenia)).encode("ascii")
        r, s = decode_dss_signature(self.klucz().sign(podpisywane, ec.ECDSA(hashes.SHA256())))
        podpis = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        return f"vapid t={podpisywane.decode('ascii')}.{_b64url(podpis)}, k={self.publiczny}"


def adres_ip_publiczny(adres_ip: str) -> bool:
    return ipaddress.ip_address(adres_ip).is_global


def _polacz(host: str, port: int, czas_s: float, adres_ip_dozwolony: Callable[[str], bool]) -> socket.socket:
    """Gniazdo do pierwszego dozwolonego adresu IP hosta. Sama nazwa hosta nie wystarcza: rekord DNS (także podmieniony
    po sprawdzeniu) mógłby wskazać usługę w sieci wewnętrznej, dlatego sprawdzany jest adres, z którym gniazdo się łączy."""
    ostatni_blad: OSError | None = None
    for rodzina, typ, protokol, _, adres in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        if not adres_ip_dozwolony(adres[0]):
            ostatni_blad = OSError(f"Usługa push {host} wskazuje adres spoza internetu: {adres[0]}.")
            continue
        gniazdo = socket.socket(rodzina, typ, protokol)
        try:
            gniazdo.settimeout(czas_s)
            gniazdo.connect(adres)
        except OSError as blad:
            gniazdo.close()
            ostatni_blad = blad
            continue
        return gniazdo
    raise ostatni_blad or OSError(f"Nie znaleziono adresu usługi push {host}.")


class _PolaczenieHttp(http.client.HTTPConnection):
    def __init__(self, host: str, port: int, czas_s: float, adres_ip_dozwolony: Callable[[str], bool]) -> None:
        super().__init__(host, port, timeout=czas_s)
        self._adres_ip_dozwolony = adres_ip_dozwolony

    def connect(self) -> None:
        self.sock = _polacz(self.host, self.port, self.timeout, self._adres_ip_dozwolony)


class _PolaczenieHttps(http.client.HTTPSConnection):
    def __init__(self, host: str, port: int, czas_s: float, adres_ip_dozwolony: Callable[[str], bool]) -> None:
        self._kontekst = ssl.create_default_context()
        super().__init__(host, port, timeout=czas_s, context=self._kontekst)
        self._adres_ip_dozwolony = adres_ip_dozwolony

    def connect(self) -> None:
        gniazdo = _polacz(self.host, self.port, self.timeout, self._adres_ip_dozwolony)
        try:
            self.sock = self._kontekst.wrap_socket(gniazdo, server_hostname=self.host)
        except OSError:
            gniazdo.close()
            raise


class OdpowiedzPush(int):
    """Kod odpowiedzi usługi push (porównuje się jak int) z nagłówkami diagnostycznymi i początkiem treści odpowiedzi."""

    naglowki: dict[str, str]
    tresc: str

    def __new__(cls, status: int, naglowki: dict[str, str] | None = None, tresc: str = "") -> "OdpowiedzPush":
        odpowiedz = super().__new__(cls, status)
        odpowiedz.naglowki = naglowki or {}
        odpowiedz.tresc = tresc
        return odpowiedz


def czas_wstrzymania(retry_after: str | None, poprzednie_s: float | None, teraz: float) -> float:
    """Sekundy wstrzymania po 429/503: Retry-After w sekundach albo jako data HTTP, inaczej 60 s i dwa razy dłużej przy
    kolejnej odmowie; zawsze między 1 s a godziną."""
    if retry_after:
        wartosc = retry_after.strip()
        if wartosc.isdigit():
            return float(min(max(int(wartosc), 1), MAKS_WSTRZYMANIE_S))
        try:
            kiedy = email.utils.parsedate_to_datetime(wartosc).timestamp()
        except (TypeError, ValueError, IndexError, OverflowError):
            kiedy = None
        if kiedy is not None:
            return float(min(max(kiedy - teraz, 1), MAKS_WSTRZYMANIE_S))
    return float(min(poprzednie_s * 2, MAKS_WSTRZYMANIE_S) if poprzednie_s else WSTRZYMANIE_DOMYSLNE_S)


def wyslij_http(adres: str, naglowki: dict[str, str], tresc: bytes, *, adres_ip_dozwolony: Callable[[str], bool] = adres_ip_publiczny) -> OdpowiedzPush:
    """POST do usługi push; zwraca kod odpowiedzi (także błędów HTTP) z nagłówkami diagnostycznymi. Błąd sieci przechodzi
    jako wyjątek.

    Przekierowania nie są wykonywane (mogłyby wskazać adres spoza dozwolonych usług), a połączenie powstaje tylko z publicznym
    adresem IP. Zmienne proxy (https_proxy) są pomijane, bo proxy ominęłoby sprawdzenie adresu."""
    czesci = urllib.parse.urlsplit(adres)
    if czesci.scheme not in ("http", "https") or not czesci.hostname:
        raise ValueError("Adres subskrypcji nie jest adresem http(s).")
    rodzaj = _PolaczenieHttps if czesci.scheme == "https" else _PolaczenieHttp
    polaczenie = rodzaj(czesci.hostname, czesci.port or (443 if czesci.scheme == "https" else 80), CZAS_WYSYLKI_S, adres_ip_dozwolony)
    sciezka = (czesci.path or "/") + (f"?{czesci.query}" if czesci.query else "")
    try:
        polaczenie.request("POST", sciezka, body=tresc, headers=naglowki)
        with polaczenie.getresponse() as odpowiedz:
            naglowki_odpowiedzi = {k.lower(): v for k, v in odpowiedz.getheaders() if k.lower() in NAGLOWKI_DIAGNOSTYCZNE}
            poczatek = b"" if 200 <= odpowiedz.status < 300 else odpowiedz.read(MAKS_TRESC_ODPOWIEDZI)
            return OdpowiedzPush(odpowiedz.status, naglowki_odpowiedzi, poczatek.decode("utf-8", "replace"))
    finally:
        polaczenie.close()


class PowiadomieniaPush:
    def __init__(self, profil: Profil, klucze: KluczeVapid, temat: Callable[[], str | None], *,
                 transport: Callable[[str, dict[str, str], bytes], int] = wyslij_http,
                 sprawdz_adres: Callable[[Any], bool] = adres_dozwolony, zegar: Callable[[], float] = time.time,
                 po_wygasnieciu: Callable[[list[dict[str, Any]], int], None] | None = None) -> None:
        self.profil = profil
        self.klucze = klucze
        self._temat = temat
        self._transport = transport
        self._sprawdz_adres = sprawdz_adres
        self._zegar = zegar
        self._po_wygasnieciu = po_wygasnieciu
        self.dostepne = False
        # Identyfikator subskrypcji → (koniec wstrzymania, długość ostatniego wstrzymania w sekundach) po 429/503.
        self._wstrzymane: dict[str, tuple[float, float]] = {}
        self._blokada_wstrzyman = threading.Lock()

    def gotowe_urzadzenia(self) -> list[dict[str, Any]]:
        """Subskrypcje, do których wolno teraz wysłać (bez trwającego wstrzymania po 429/503)."""
        teraz = self._zegar()
        with self._blokada_wstrzyman:
            return [s for s in self.profil.subskrypcje() if self._wstrzymane.get(s["id"], (0.0, 0.0))[0] <= teraz]

    def przygotuj(self) -> None:
        """Wczytuje klucz VAPID albo tworzy go przy pierwszym uruchomieniu; przy błędzie push zostaje wyłączony."""
        try:
            self.klucze.klucz()
        except (OSError, ValueError) as blad:
            dziennik.blad_zrodla("powiadomienia-push", blad)
            self.dostepne = False
            return
        self.dostepne = True

    def _wymagaj_dostepnosci(self) -> None:
        if not self.dostepne:
            raise BladAkcji("push-niedostepny", "Powiadomienia na telefon nie są jeszcze gotowe na tym serwerze.")

    def _temat_podpisu(self) -> str:
        temat = self._temat()
        if temat:
            return temat
        email = self.profil.email
        return f"mailto:{email}" if email else "https://diagnostyka.danaco-group.pl"

    def widok(self) -> dict[str, Any]:
        urzadzenia = [{"id": s["id"], "nazwa": s["nazwa"], "dodano": s.get("dodano"), "ostatnio": s.get("ostatnio")} for s in self.profil.subskrypcje()]
        wygasle = [{"id": w["id"], "nazwa": w["nazwa"], "kiedy": w.get("kiedy"), "status": w.get("status")} for w in self.profil.wygasle()]
        return {"ok": True, "dostepne": self.dostepne, "klucz_publiczny": self.klucze.publiczny if self.dostepne else None, "urzadzenia": urzadzenia,
                "wygasle": wygasle}

    def zapisz_subskrypcje(self, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        self._wymagaj_dostepnosci()
        subskrypcja = zadanie.get("subskrypcja")
        klucze = subskrypcja.get("keys") if isinstance(subskrypcja, dict) else None
        if not isinstance(klucze, dict) or not self._sprawdz_adres(subskrypcja.get("endpoint")):
            raise BladAkcji("subskrypcja-niepoprawna", "Przeglądarka podała niepoprawne dane powiadomień.")
        try:
            klucz_urzadzenia, sekret = _z_b64url(klucze.get("p256dh")), _z_b64url(klucze.get("auth"))
            if len(sekret) != DLUGOSC_SEKRETU_B:
                raise ValueError("Sekret uwierzytelniania ma zły rozmiar.")
            ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), klucz_urzadzenia)
        except ValueError as blad:
            raise BladAkcji("subskrypcja-niepoprawna", "Przeglądarka podała niepoprawne dane powiadomień.") from blad
        adres = subskrypcja["endpoint"]
        nazwa = " ".join(str(zadanie.get("nazwa") or "").split())[:MAKS_DLUGOSC_NAZWY] or "Urządzenie"
        try:
            wpis = self.profil.dodaj_subskrypcje({"id": identyfikator_subskrypcji(adres), "endpoint": adres, "p256dh": klucze["p256dh"],
                                                  "auth": klucze["auth"], "nazwa": nazwa})
        except ValueError as blad:
            raise BladAkcji("limit-subskrypcji", f"Powiadomienia działają już na {MAKS_SUBSKRYPCJI} urządzeniach. Usuń nieużywane.") from blad
        self.profil.usun_wygasle(wpis["id"], nazwa)
        with self._blokada_wstrzyman:
            self._wstrzymane.pop(wpis["id"], None)
        if zadanie.get("odnowienie") is True:
            dziennik.akcja("info", zdarzenie="powiadomienia-push", zrodlo=zrodlo, wynik="odnowiono",
                           komunikat=f"Strona sama odnowiła powiadomienia na urządzeniu „{nazwa}” (przeglądarka zmieniła albo straciła subskrypcję).")
        else:
            dziennik.akcja("info", zdarzenie="powiadomienia-push", zrodlo=zrodlo, wynik="dodano", komunikat=f"Włączono powiadomienia na urządzeniu „{nazwa}”.")
        return {"ok": True, "id": wpis["id"]}

    def usun(self, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        wpis = self.profil.usun_subskrypcje(zadanie.get("id"))
        if wpis is None:
            raise BladAkcji("nie-ma", "Takiego urządzenia nie ma na liście.")
        dziennik.akcja("info", zdarzenie="powiadomienia-push", zrodlo=zrodlo, wynik="usunieto", komunikat=f"Wyłączono powiadomienia na urządzeniu „{wpis['nazwa']}”.")
        return {"ok": True}

    def proba(self, zrodlo: str) -> dict[str, Any]:
        self._wymagaj_dostepnosci()
        if not self.profil.subskrypcje():
            raise BladAkcji("nie-ma", "Powiadomienia nie są włączone na żadnym urządzeniu.")
        wynik = self.wyslij({"tytul": "Próbne powiadomienie", "tresc": "Powiadomienia z diagnostyki działają na tym urządzeniu.",
                             "adres": "/#/profil", "tag": "proba"}, ttl_s=300)
        dziennik.akcja("info", zdarzenie="powiadomienia-push", zrodlo=zrodlo, wynik="proba", komunikat=f"Próbne powiadomienie: dostarczono {wynik['wyslano']}.")
        return {"ok": True, **wynik}

    def wyslij(self, tresc: dict[str, str], *, ttl_s: int) -> dict[str, Any]:
        """Wysyła powiadomienie na wszystkie urządzenia równolegle. Zwraca `wyslano` (przyjęte przez usługę push),
        `usunieto` (wygasłe subskrypcje) i `bledy` (nazwy urządzeń, do których się nie udało). Wyjątki nie wychodzą."""
        subskrypcje = self.profil.subskrypcje()
        if not self.dostepne or not subskrypcje:
            return {"wyslano": 0, "usunieto": 0, "bledy": []}
        dane = json.dumps(tresc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        with ThreadPoolExecutor(max_workers=len(subskrypcje)) as pula:
            wyniki = list(pula.map(lambda s: self._wyslij_jednemu(s, dane, ttl_s), subskrypcje))
        wygasle = [{"id": s["id"], "nazwa": s["nazwa"], "kiedy": iso(self._zegar()), "status": w[1]}
                   for s, w in zip(subskrypcje, wyniki, strict=True) if isinstance(w, tuple)]
        if wygasle:
            self._zglos_wygasle(wygasle)
        return {"wyslano": wyniki.count("ok"), "usunieto": len(wygasle),
                "bledy": [s["nazwa"] for s, w in zip(subskrypcje, wyniki, strict=True) if w in ("blad", "wstrzymane")]}

    def _zglos_wygasle(self, wygasle: list[dict[str, Any]]) -> None:
        """Wygasłe subskrypcje na listę w profilu i do usługi (e-mail do właściciela); błąd zgłoszenia nie przerywa wysyłki."""
        try:
            self.profil.zapisz_wygasle(wygasle)
        except (OSError, ValueError) as blad:
            dziennik.blad_zrodla("powiadomienia-push", blad)
        if self._po_wygasnieciu is not None:
            try:
                self._po_wygasnieciu(wygasle, len(self.profil.subskrypcje()))
            except Exception as blad:  # noqa: BLE001 — zgłoszenie (poczta) nie może przerwać rozsyłania alarmu
                dziennik.blad_zrodla("powiadomienia-push", blad)

    @staticmethod
    def _opis_odpowiedzi(odpowiedz: Any) -> str:
        naglowki = getattr(odpowiedz, "naglowki", None) or {}
        tresc = " ".join(str(getattr(odpowiedz, "tresc", "") or "").split())[:MAKS_TRESC_ODPOWIEDZI]
        czesci = [f"{k}={naglowki[k]}" for k in NAGLOWKI_DIAGNOSTYCZNE if naglowki.get(k)]
        if tresc:
            czesci.append(f"tresc={tresc}")
        return (" " + " ".join(czesci)) if czesci else ""

    def _wyslij_jednemu(self, subskrypcja: dict[str, Any], dane: bytes, ttl_s: int) -> str | tuple[str, int]:
        nazwa = subskrypcja["nazwa"]
        adres = subskrypcja["endpoint"]
        if not self._sprawdz_adres(adres):
            dziennik.blad(f"zrodlo=powiadomienia-push urzadzenie={nazwa} opis=adres subskrypcji spoza dozwolonych usług push")
            return "blad"
        teraz = self._zegar()
        with self._blokada_wstrzyman:
            do, poprzednie = self._wstrzymane.get(subskrypcja["id"], (0.0, 0.0))
        if do > teraz:
            return "wstrzymane"
        try:
            naglowki = {
                "Authorization": self.klucze.naglowek_autoryzacji(adres, self._temat_podpisu(), teraz),
                "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": str(ttl_s), "Urgency": "high",
            }
            odpowiedz = self._transport(adres, naglowki, zaszyfruj(dane, _z_b64url(subskrypcja["p256dh"]), _z_b64url(subskrypcja["auth"])))
        except (OSError, http.client.HTTPException, ValueError) as blad:
            dziennik.blad_zrodla("powiadomienia-push", blad)
            return "blad"
        status = int(odpowiedz)
        if 200 <= status < 300:
            with self._blokada_wstrzyman:
                self._wstrzymane.pop(subskrypcja["id"], None)
            self.profil.subskrypcja_dostarczona(subskrypcja["id"])
            return "ok"
        if status in STATUSY_WYGASLEJ_SUBSKRYPCJI:
            self.profil.usun_subskrypcje(subskrypcja["id"])
            dziennik.blad(f"zrodlo=powiadomienia-push urzadzenie={nazwa} opis=subskrypcja wygasla i zostala usunieta; urzadzenie musi ja odnowic "
                          f"(otwarcie panelu na tym urzadzeniu albo Profil › Wlacz powiadomienia) status={status}{self._opis_odpowiedzi(odpowiedz)}")
            return ("usunieto", status)
        if status in STATUSY_WSTRZYMANIA:
            przerwa = czas_wstrzymania((getattr(odpowiedz, "naglowki", None) or {}).get("retry-after"), poprzednie or None, teraz)
            with self._blokada_wstrzyman:
                self._wstrzymane[subskrypcja["id"]] = (teraz + przerwa, przerwa)
            dziennik.blad(f"zrodlo=powiadomienia-push urzadzenie={nazwa} opis=usluga push ogranicza wysylke, wstrzymano na {przerwa:.0f} s "
                          f"status={status}{self._opis_odpowiedzi(odpowiedz)}")
            return "blad"
        dziennik.blad(f"zrodlo=powiadomienia-push urzadzenie={nazwa} opis=usluga push odrzucila powiadomienie status={status}{self._opis_odpowiedzi(odpowiedz)}")
        return "blad"
