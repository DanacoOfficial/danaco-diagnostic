"""Domena właściciela: hasło i jego blokada, sesje strony, tokeny akcji, podpisy między serwerami, logowanie dwuetapowe (klucze dostępu
WebAuthn, kody z e-maila), profil, subskrypcje push, adresy logowań."""

from http import HTTPStatus

# Kody błędów tej domeny ze statusami HTTP (wartości jak w tabeli statusów serwera HTTP; scalenie tabel domen i kontrola sumy w fali 2).
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "zle-haslo": HTTPStatus.FORBIDDEN,
    "haslo-nieustawione": HTTPStatus.CONFLICT,
    "haslo-zablokowane": HTTPStatus.LOCKED,
    "haslo-wymagane": HTTPStatus.FORBIDDEN,
    "bilet-niewazny": HTTPStatus.GONE,
    "token-niewazny": HTTPStatus.FORBIDDEN,
    "sesja-wygasla": HTTPStatus.UNAUTHORIZED,
    "logowanie-wygaslo": HTTPStatus.UNAUTHORIZED,
    "kod-zly": HTTPStatus.FORBIDDEN,
    "kod-niewazny": HTTPStatus.FORBIDDEN,
    "kod-limit": HTTPStatus.TOO_MANY_REQUESTS,
    "klucz-niepoprawny": HTTPStatus.FORBIDDEN,
    "poczta-niedostepna": HTTPStatus.SERVICE_UNAVAILABLE,
    "haslo-za-krotkie": HTTPStatus.BAD_REQUEST,
    "push-niedostepny": HTTPStatus.SERVICE_UNAVAILABLE,
    "subskrypcja-niepoprawna": HTTPStatus.BAD_REQUEST,
    "limit-subskrypcji": HTTPStatus.CONFLICT,
}

# Moduły domeny (bez importów tutaj — klienci importują moduł wprost; `BladAkcji` pochodzi z `rdzen.bledy`, `uwierzytelnianie` reeksportuje go do fali 3).
__all__ = ["KODY_BLEDOW", "adresy_wlasciciela", "cbor", "klucze_dostepu", "logowanie", "powiadomienia_push", "profil", "uwierzytelnianie"]
