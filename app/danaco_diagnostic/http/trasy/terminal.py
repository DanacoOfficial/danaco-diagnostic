"""Trasy terminala w przeglądarce (`/api/terminal/*`): otwarcie, wyjście jako strumień zdarzeń, wejście, zmiana rozmiaru i zamknięcie. Odmowa otwarcia
trafia do dziennika akcji."""

import base64
import binascii
from http import HTTPStatus

from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import MAKS_KATALOG_W_DZIENNIKU, MAKS_TRESC_TERMINALA_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Strumien, Zadanie, odpowiedz_json

ZMIANA = {"sesja": Sesja.WYMAGANA, "zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_TERMINALA_B, "zdarzenie": "terminal"}


@trasa("POST", "/api/terminal/otworz", **ZMIANA)
def _terminal_otworz(z: Zadanie) -> Odpowiedz:
    zadanie = z.json()
    serwer = zadanie.get("serwer")
    try:
        wynik = z.usluga.terminale.otworz(serwer, zadanie.get("kolumny"), zadanie.get("wiersze"), z.klucz_sesji, z.zrodlo(),
                                          zadanie.get("katalog"), zadanie.get("konsola"))
    except BladAkcji as blad:
        katalog = zadanie.get("katalog")
        dziennik.akcja("ostrzezenie", akcja="terminal-otwarcie", serwer=serwer if isinstance(serwer, str) else None, zrodlo=z.zrodlo(),
                       cel={"katalog": katalog[:MAKS_KATALOG_W_DZIENNIKU]} if isinstance(katalog, str) else None,
                       wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
        raise
    return odpowiedz_json({"ok": True, **wynik})


@trasa("POST", "/api/terminal/wyjscie", **{**ZMIANA, "sesja": Sesja.WYMAGANA_BEZ_PRZEDLUZENIA})
def _terminal_wyjscie(z: Zadanie) -> Odpowiedz:
    """Wyjście terminala jako strumień zdarzeń (text/event-stream) od podanego bajtu; kończy się zdarzeniem `koniec` albo `zastapiony`."""
    zadanie = z.json()
    strumien = z.usluga.terminale.strumien(zadanie.get("id"), z.klucz_sesji, zadanie.get("od", 0))
    return Odpowiedz(HTTPStatus.OK, Strumien(strumien, strumien.close), "text/event-stream; charset=utf-8")


@trasa("POST", "/api/terminal/wejscie", **ZMIANA)
def _terminal_wejscie(z: Zadanie) -> Odpowiedz:
    zadanie = z.json()
    dane = zadanie.get("d")
    try:
        surowe = base64.b64decode(dane, validate=True) if isinstance(dane, str) else None
    except (binascii.Error, ValueError):
        surowe = None
    if surowe is None:
        raise BladAkcji("zle-zadanie", "Nie udało się przekazać wpisanych znaków do terminala. Odśwież stronę.")
    przyjete = z.usluga.terminale.wejscie(zadanie.get("id"), z.klucz_sesji, zadanie.get("o"), surowe)
    return odpowiedz_json({"ok": True, "przyjete": przyjete})


@trasa("POST", "/api/terminal/rozmiar", **ZMIANA)
def _terminal_rozmiar(z: Zadanie) -> Odpowiedz:
    zadanie = z.json()
    z.usluga.terminale.rozmiar(zadanie.get("id"), z.klucz_sesji, zadanie.get("kolumny"), zadanie.get("wiersze"))
    return odpowiedz_json({"ok": True})


@trasa("POST", "/api/terminal/zamknij", **ZMIANA)
def _terminal_zamknij(z: Zadanie) -> Odpowiedz:
    z.usluga.terminale.zamknij(z.json().get("id"), z.klucz_sesji)
    return odpowiedz_json({"ok": True})
