"""Klucze dostępu WebAuthn (Windows Hello, odcisk palca w telefonie): opcje dla przeglądarki i weryfikacja odpowiedzi.

Zakres: atestacja `none` (nie sprawdzamy producenta uwierzytelniacza), algorytmy ES256 i RS256, wymagana weryfikacja
użytkownika (twarz, odcisk palca, PIN urządzenia). Pochodzenie i identyfikator strony (rpId) muszą zgadzać się z
adresem publicznym strony — z pliku na dysku ani z adresu IP klucze dostępu nie działają (ograniczenie przeglądarek).
"""

import base64
import hashlib
import json
from types import SimpleNamespace
from typing import Any

from ...dziennik import dziennik
from . import cbor
from .uwierzytelnianie import BladAkcji

NAZWA_STRONY = "Stan serwerów Danaco"
ID_UZYTKOWNIKA = b"danaco-wlasciciel"
ALGORYTMY = (-7, -257)
FLAGA_OBECNOSC = 0x01
FLAGA_WERYFIKACJA = 0x04
# Klucz synchronizowany (np. z menedżera haseł albo konta Google/Apple) ma ustawione flagi kopii (BE, BS).
FLAGA_SYNCHRONIZACJA = 0x10
FLAGA_DANE_KLUCZA = 0x40
CZAS_NA_ODPOWIEDZ_MS = 120_000
# Klucz RSA słabszy niż 2048 bitów nie jest przyjmowany przy rejestracji urządzenia.
MIN_BITOW_RSA = 2048
KOMUNIKAT_BRAKU_BIBLIOTEKI = ("Klucze dostępu nie działają na tym serwerze, bo brakuje pakietu systemowego python3-cryptography. "
                              "Zaloguj się kodem z e-maila; szczegóły są w dzienniku usługi.")


def _krypto() -> SimpleNamespace:
    """Biblioteka `cryptography` ładowana w chwili użycia (jedyna zależność spoza biblioteki standardowej, decyzja D-12): moduł importuje się bez niej,
    a jej brak to czytelna odmowa `klucz-niepoprawny` zamiast błędu startu usługi."""
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
    except ImportError as blad:
        dziennik.blad_zrodla("klucze-dostepu-biblioteka", blad)
        raise BladAkcji("klucz-niepoprawny", KOMUNIKAT_BRAKU_BIBLIOTEKI) from blad
    return SimpleNamespace(InvalidSignature=InvalidSignature, hashes=hashes, serialization=serialization, ec=ec, padding=padding, rsa=rsa)


def b64url(dane: bytes) -> str:
    return base64.urlsafe_b64encode(dane).rstrip(b"=").decode("ascii")


def z_b64url(tekst: Any) -> bytes:
    if not isinstance(tekst, str) or len(tekst) > 8192:
        raise _blad("Urządzenie przekazało niepoprawną odpowiedź. Spróbuj jeszcze raz.")
    try:
        return base64.urlsafe_b64decode(tekst + "=" * (-len(tekst) % 4))
    except (ValueError, TypeError) as blad:
        raise _blad("Urządzenie przekazało niepoprawną odpowiedź. Spróbuj jeszcze raz.") from blad


def _blad(komunikat: str) -> BladAkcji:
    return BladAkcji("klucz-niepoprawny", komunikat)


def opcje_rejestracji(rp_id: str, wyzwanie: bytes, email: str, istniejace: list[str]) -> dict[str, Any]:
    return {
        "challenge": b64url(wyzwanie),
        "rp": {"id": rp_id, "name": NAZWA_STRONY},
        "user": {"id": b64url(ID_UZYTKOWNIKA), "name": email, "displayName": "Właściciel"},
        "pubKeyCredParams": [{"type": "public-key", "alg": alg} for alg in ALGORYTMY],
        # Uwierzytelniacz tego urządzenia (Windows Hello, odcisk palca w telefonie), nie menedżer haseł ani klucz USB:
        # menedżery haseł potrafią przyjąć rejestrację, a potem logować bez potwierdzenia tożsamości.
        "authenticatorSelection": {"authenticatorAttachment": "platform", "residentKey": "preferred", "userVerification": "required"},
        "hints": ["client-device"],
        "attestation": "none",
        "excludeCredentials": [{"type": "public-key", "id": i} for i in istniejace],
        "timeout": CZAS_NA_ODPOWIEDZ_MS,
    }


def opcje_logowania(rp_id: str, wyzwanie: bytes, klucze: list[str]) -> dict[str, Any]:
    return {
        "challenge": b64url(wyzwanie),
        "rpId": rp_id,
        "allowCredentials": [{"type": "public-key", "id": i} for i in klucze],
        "userVerification": "required",
        "timeout": CZAS_NA_ODPOWIEDZ_MS,
    }


def _dane_klienta(surowe: bytes, typ: str, wyzwanie: bytes, pochodzenie: str) -> None:
    try:
        dane = json.loads(surowe)
    except ValueError as blad:
        raise _blad("Odpowiedź przeglądarki jest nieczytelna.") from blad
    if not isinstance(dane, dict) or dane.get("type") != typ:
        raise _blad("Odpowiedź przeglądarki dotyczy innej czynności.")
    if dane.get("challenge") != b64url(wyzwanie):
        raise _blad("Odpowiedź nie pasuje do tego logowania. Spróbuj jeszcze raz.")
    if dane.get("origin") != pochodzenie:
        raise _blad("Klucz dostępu działa tylko pod adresem " + pochodzenie + ".")


def _dane_uwierzytelniacza(surowe: bytes, rp_id: str) -> tuple[int, int, bytes]:
    if len(surowe) < 37:
        raise _blad("Dane uwierzytelniacza są za krótkie.")
    if surowe[:32] != hashlib.sha256(rp_id.encode("ascii")).digest():
        raise _blad("Klucz dostępu należy do innej strony.")
    flagi = surowe[32]
    if not flagi & FLAGA_OBECNOSC or not flagi & FLAGA_WERYFIKACJA:
        if flagi & FLAGA_SYNCHRONIZACJA:
            raise BladAkcji("klucz-niepoprawny", "Ten klucz pochodzi z menedżera haseł, który nie pyta o twarz ani odcisk palca. "
                            "Zaloguj się kodem z e-maila, usuń ten klucz w profilu i dodaj urządzenie ponownie przez Windows Hello.", flagi=flagi)
        raise BladAkcji("klucz-niepoprawny", "Urządzenie nie potwierdziło tożsamości (twarz, odcisk palca albo PIN).", flagi=flagi)
    return flagi, int.from_bytes(surowe[33:37], "big"), surowe[37:]


def _klucz_z_cose(klucz: Any) -> Any:
    if not isinstance(klucz, dict):
        raise _blad("Klucz publiczny ma niepoprawny format.")
    krypto = _krypto()
    if klucz.get(1) == 2 and klucz.get(3) == -7 and klucz.get(-1) == 1:
        x, y = klucz.get(-2), klucz.get(-3)
        if not isinstance(x, bytes) or not isinstance(y, bytes) or len(x) != 32 or len(y) != 32:
            raise _blad("Klucz publiczny ma niepoprawny format.")
        return krypto.ec.EllipticCurvePublicNumbers(int.from_bytes(x, "big"), int.from_bytes(y, "big"), krypto.ec.SECP256R1()).public_key()
    if klucz.get(1) == 3 and klucz.get(3) == -257:
        n, e = klucz.get(-1), klucz.get(-2)
        if not isinstance(n, bytes) or not isinstance(e, bytes):
            raise _blad("Klucz publiczny ma niepoprawny format.")
        publiczny = krypto.rsa.RSAPublicNumbers(int.from_bytes(e, "big"), int.from_bytes(n, "big")).public_key()
        if publiczny.key_size < MIN_BITOW_RSA:
            raise _blad("Klucz tego urządzenia jest za słaby.")
        return publiczny
    raise _blad("Ten rodzaj klucza nie jest obsługiwany.")


def zweryfikuj_rejestracje(odpowiedz: Any, wyzwanie: bytes, rp_id: str, pochodzenie: str) -> dict[str, Any]:
    """Nowy klucz dostępu: identyfikator, klucz publiczny PEM i licznik podpisów."""
    if not isinstance(odpowiedz, dict):
        raise _blad("Brak odpowiedzi uwierzytelniacza.")
    _dane_klienta(z_b64url(odpowiedz.get("clientDataJSON")), "webauthn.create", wyzwanie, pochodzenie)
    try:
        atestacja = cbor.dekoduj(z_b64url(odpowiedz.get("attestationObject")))
    except cbor.BladCbor as blad:
        raise _blad("Odpowiedź uwierzytelniacza jest nieczytelna.") from blad
    if not isinstance(atestacja, dict) or not isinstance(atestacja.get("authData"), bytes):
        raise _blad("Odpowiedź uwierzytelniacza jest nieczytelna.")
    flagi, licznik, reszta = _dane_uwierzytelniacza(atestacja["authData"], rp_id)
    if not flagi & FLAGA_DANE_KLUCZA or len(reszta) < 18:
        raise _blad("Uwierzytelniacz nie przekazał klucza.")
    dlugosc = int.from_bytes(reszta[16:18], "big")
    identyfikator = reszta[18:18 + dlugosc]
    if len(identyfikator) != dlugosc or not identyfikator:
        raise _blad("Uwierzytelniacz nie przekazał klucza.")
    try:
        klucz_cose, _ = cbor.dekoduj_poczatek(reszta[18 + dlugosc:])
    except cbor.BladCbor as blad:
        raise _blad("Klucz publiczny ma niepoprawny format.") from blad
    try:
        klucz = _klucz_z_cose(klucz_cose)
    except ValueError as blad:
        # Punkt spoza krzywej albo moduł RSA, którego biblioteka nie przyjmie: odpowiedź uwierzytelniacza jest zła, to nie błąd usługi.
        raise _blad("Klucz publiczny ma niepoprawny format.") from blad
    if b64url(identyfikator) != odpowiedz.get("id"):
        raise _blad("Identyfikator klucza nie zgadza się z odpowiedzią.")
    serializacja = _krypto().serialization
    pem = klucz.public_bytes(serializacja.Encoding.PEM, serializacja.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    return {"id": b64url(identyfikator), "klucz": pem, "licznik": licznik, "synchronizowany": bool(flagi & FLAGA_SYNCHRONIZACJA)}


def zweryfikuj_logowanie(odpowiedz: Any, wyzwanie: bytes, rp_id: str, pochodzenie: str, zapisany: dict[str, Any]) -> int:
    """Sprawdza podpis logowania zapisanym kluczem; zwraca nowy licznik podpisów."""
    if not isinstance(odpowiedz, dict):
        raise _blad("Brak odpowiedzi uwierzytelniacza.")
    dane_klienta = z_b64url(odpowiedz.get("clientDataJSON"))
    _dane_klienta(dane_klienta, "webauthn.get", wyzwanie, pochodzenie)
    dane_uwierzytelniacza = z_b64url(odpowiedz.get("authenticatorData"))
    _, licznik, _ = _dane_uwierzytelniacza(dane_uwierzytelniacza, rp_id)
    podpis = z_b64url(odpowiedz.get("signature"))
    podpisane = dane_uwierzytelniacza + hashlib.sha256(dane_klienta).digest()
    krypto = _krypto()
    klucz = krypto.serialization.load_pem_public_key(zapisany["klucz"].encode("ascii"))
    try:
        if isinstance(klucz, krypto.ec.EllipticCurvePublicKey):
            klucz.verify(podpis, podpisane, krypto.ec.ECDSA(krypto.hashes.SHA256()))
        elif isinstance(klucz, krypto.rsa.RSAPublicKey):
            klucz.verify(podpis, podpisane, krypto.padding.PKCS1v15(), krypto.hashes.SHA256())
        else:
            raise _blad("Ten rodzaj klucza nie jest obsługiwany.")
    except krypto.InvalidSignature as blad:
        raise _blad("Podpis klucza dostępu jest niepoprawny.") from blad
    poprzedni = int(zapisany.get("licznik") or 0)
    if licznik and poprzedni and licznik <= poprzedni:
        raise _blad("Licznik klucza dostępu się cofnął — klucz mógł zostać skopiowany. Usuń go w profilu.")
    return licznik
