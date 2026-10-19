"""Trasy sesji logowania: hasło, kod z e-maila, klucz dostępu, reset hasła, wylogowanie i podtrzymanie sesji (`/api/sesja/*`)."""

from ..limity import MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json

# Logowanie i reset hasła: bez sesji (jeszcze jej nie ma), ze sprawdzeniem źródła strony i treścią JSON do 16 KiB.
BEZ_SESJI = {"zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_B}


@trasa("POST", "/api/sesja/zaloguj", zdarzenie="logowanie", **BEZ_SESJI)
def _zaloguj(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.zaloguj(z.json(), z.zrodlo(), z.pochodzenie))


@trasa("POST", "/api/sesja/klucz", zdarzenie="logowanie", **BEZ_SESJI)
def _zaloguj_kluczem(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.zaloguj_kluczem(z.json(), z.zrodlo(), z.pochodzenie))


@trasa("POST", "/api/sesja/kod/wyslij", zdarzenie="kod-email", **BEZ_SESJI)
def _wyslij_kod(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.wyslij_kod(z.json(), z.zrodlo()))


@trasa("POST", "/api/sesja/kod", zdarzenie="logowanie", **BEZ_SESJI)
def _zaloguj_kodem(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.zaloguj_kodem(z.json(), z.zrodlo()))


@trasa("POST", "/api/sesja/reset/kod", zdarzenie="reset-hasla", **BEZ_SESJI)
def _reset_kod(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.rozpocznij_reset(z.zrodlo(), z.pochodzenie))


@trasa("POST", "/api/sesja/reset/bilet", zdarzenie="reset-hasla", **BEZ_SESJI)
def _reset_bilet(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.uzyj_biletu(z.json(), z.zrodlo(), z.pochodzenie))


@trasa("POST", "/api/sesja/reset", zdarzenie="reset-hasla", **BEZ_SESJI)
def _reset(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.ustaw_zapomniane(z.json(), z.zrodlo(), z.pochodzenie))


@trasa("POST", "/api/sesja/wyloguj", zdarzenie="wylogowanie", dowody=True, **BEZ_SESJI)
def _wyloguj(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.akcje.wyloguj(z.klucz_sesji, z.zrodlo()))


@trasa("POST", "/api/sesja/aktywnosc", sesja=Sesja.WYMAGANA, zrodlo_strony=True, maks_tresci_b=MAKS_TRESC_B, zdarzenie="aktywnosc", dowody=True)
def _aktywnosc(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True})
