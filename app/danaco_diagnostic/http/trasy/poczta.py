"""Trasy poczty (`/api/poczta/*`): odczyty z serwera pocztowego (domeny, konta, DNS, skrzynki), zmiany kont, aliasów i domen, załączniki pobierane
linkiem jednorazowym oraz reguły przekazywania Cloudflare. Zmiany i odczyty cudzych skrzynek trafiają do dziennika akcji (adresy i identyfikatory,
nigdy hasła, tematy ani treści)."""

from functools import partial
from typing import Any

from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json
from .pomocnicze import przeslij_pobranie

OPERACJE_POCZTY_ODCZYTU = ("przeglad", "domena-dns", "foldery", "wiadomosci", "wiadomosc")
OPERACJE_ODCZYTU_CUDZEJ_POCZTY = frozenset({"foldery", "wiadomosci", "wiadomosc"})
OPERACJE_POCZTY_ZMIANY = ("konto-utworz", "konto-haslo", "konto-limit", "alias-dodaj", "alias-usun", "konto-wlacz", "konto-usun", "domena-dodaj", "domena-usun")
OPERACJE_CLOUDFLARE = ("regula-dodaj", "regula-usun", "adres-dodaj", "adres-usun")
POLA_CELU_POCZTY = ("id", "nazwa", "domena_id", "limit_b", "wlaczone", "konto")
POLA_CELU_CLOUDFLARE = ("strefa_id", "regula_id", "konto_id", "adres_id", "adres", "email", "cele")
# Odczyt jest tylko dla zalogowanego i nie przedłuża sesji; zmiana przedłuża. Obie z kontrolą źródła strony i treścią JSON do 16 KiB.
ODCZYT = {"sesja": Sesja.WYMAGANA_BEZ_PRZEDLUZENIA, "zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_B, "zdarzenie": "poczta"}
ZMIANA = {**ODCZYT, "sesja": Sesja.WYMAGANA}


def _dziennik_poczty(z: Zadanie, operacja: str, cel: dict[str, Any], blad: BladAkcji | None) -> None:
    """Wpis o zmianie poczty; w celu są tylko adresy i identyfikatory, nigdy hasła."""
    if blad is None:
        dziennik.akcja("info", akcja="poczta-" + operacja, cel=cel, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="wykonanie")
    else:
        dziennik.akcja("ostrzezenie", akcja="poczta-" + operacja, cel=cel, zrodlo=z.zrodlo(), wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)


def _poczta_odczyt(z: Zadanie, operacja: str) -> Odpowiedz:
    """Odczyt z serwera pocztowego (domeny, konta, DNS, skrzynki); sam odczyt, więc nie przedłuża sesji."""
    zadanie = z.json()
    if operacja not in OPERACJE_ODCZYTU_CUDZEJ_POCZTY:
        return odpowiedz_json({"ok": True, **z.usluga.zarzadzanie_poczta.wykonaj(operacja, zadanie)})
    # Odczyt cudzej skrzynki zostawia ślad: konto i identyfikator wiadomości, nigdy temat ani treść.
    cel = {k: zadanie[k] for k in ("konto", "folder") if isinstance(zadanie.get(k), str)}
    if isinstance(zadanie.get("id"), str):
        cel["wiadomosc"] = zadanie["id"]
    try:
        wynik = z.usluga.zarzadzanie_poczta.wykonaj(operacja, zadanie)
    except BladAkcji as blad:
        _dziennik_poczty(z, operacja, cel, blad)
        raise
    _dziennik_poczty(z, operacja, cel, None)
    return odpowiedz_json({"ok": True, **wynik})


def _poczta_zmiana(z: Zadanie, operacja: str) -> Odpowiedz:
    zadanie = z.json()
    cel = {k: zadanie[k] for k in POLA_CELU_POCZTY if k in zadanie}
    try:
        wynik = z.usluga.zarzadzanie_poczta.wykonaj(operacja, zadanie)
    except BladAkcji as blad:
        _dziennik_poczty(z, operacja, cel, blad)
        raise
    _dziennik_poczty(z, operacja, {**cel, **{k: wynik[k] for k in ("adres", "alias", "nazwa") if k in wynik}}, None)
    return odpowiedz_json({"ok": True, **wynik})


for _operacja in OPERACJE_POCZTY_ODCZYTU:
    trasa("POST", "/api/poczta/" + _operacja, **ODCZYT)(partial(_poczta_odczyt, operacja=_operacja))
for _operacja in OPERACJE_POCZTY_ZMIANY:
    trasa("POST", "/api/poczta/" + _operacja, **ZMIANA)(partial(_poczta_zmiana, operacja=_operacja))


@trasa("POST", "/api/poczta/zalacznik", **ODCZYT)
def _poczta_zalacznik(z: Zadanie) -> Odpowiedz:
    zadanie = z.json()
    konto, blob = zadanie.get("konto"), zadanie.get("blob")
    if not isinstance(konto, str) or not isinstance(blob, str):
        raise BladAkcji("dane-niepoprawne", "Nie wskazano załącznika.")
    nazwa, typ = zadanie.get("nazwa"), zadanie.get("typ")
    token = z.usluga.zarzadzanie_poczta.token_zalacznika(z.zrodlo(), konto, blob, nazwa if isinstance(nazwa, str) else "", typ if isinstance(typ, str) else "")
    return odpowiedz_json({"ok": True, "token": token})


@trasa("GET", "/api/poczta/zalacznik/plik")
def _poczta_zalacznik_plik(z: Zadanie) -> Odpowiedz:
    return przeslij_pobranie(z, z.usluga.zarzadzanie_poczta, "poczta-zalacznik")


@trasa("POST", "/api/poczta/cloudflare", **ODCZYT)
def _cloudflare_odczyt(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, **z.usluga.zarzadzanie_poczta.przeglad_cloudflare()})


def _cloudflare_zmiana(z: Zadanie, operacja: str) -> Odpowiedz:
    zadanie = z.json()
    cel = {k: zadanie[k] for k in POLA_CELU_CLOUDFLARE if k in zadanie}
    try:
        cf = z.usluga.zarzadzanie_poczta.cloudflare()
        wykonanie = {
            "regula-dodaj": lambda: cf.regula_dodaj(zadanie.get("strefa_id"), zadanie.get("adres"), zadanie.get("cele"), zadanie.get("nazwa")),
            "regula-usun": lambda: cf.regula_usun(zadanie.get("strefa_id"), zadanie.get("regula_id")),
            "adres-dodaj": lambda: cf.adres_dodaj(zadanie.get("konto_id"), zadanie.get("email")),
            "adres-usun": lambda: cf.adres_usun(zadanie.get("konto_id"), zadanie.get("adres_id")),
        }
        wynik = wykonanie[operacja]()
    except BladAkcji as blad:
        _dziennik_poczty(z, "cloudflare-" + operacja, cel, blad)
        raise
    _dziennik_poczty(z, "cloudflare-" + operacja, cel, None)
    return odpowiedz_json({"ok": True, **wynik})


for _operacja in OPERACJE_CLOUDFLARE:
    trasa("POST", "/api/poczta/cloudflare/" + _operacja, **ZMIANA)(partial(_cloudflare_zmiana, operacja=_operacja))
