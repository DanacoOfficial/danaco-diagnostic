"""Trasy profilu właściciela: dane profilu, hasło, e-mail, urządzenia z kluczami dostępu, wylogowanie sesji i powiadomienia push (`/api/profil/*`)."""

from ..limity import MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json

# Zmiany profilu: ważna sesja bez wyjątku dla narzędzi lokalnych (inaczej każdy proces na tym serwerze mógłby zmienić profil właściciela).
ZMIANA = {"sesja": Sesja.WYMAGANA, "zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_B}
ODCZYT = {"sesja": Sesja.WYMAGANA_BEZ_PRZEDLUZENIA, "dowody": True}


@trasa("GET", "/api/profil", **ODCZYT)
def _profil(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.widok_profilu(z.klucz_sesji, z.zrodlo(), z.pochodzenie))


@trasa("POST", "/api/profil/urzadzenie/opcje", zdarzenie="urzadzenie", **ZMIANA)
def _opcje_urzadzenia(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.opcje_urzadzenia(z.klucz_sesji, z.zrodlo(), z.pochodzenie))


@trasa("POST", "/api/profil/urzadzenie", zdarzenie="urzadzenie", **ZMIANA)
def _dodaj_urzadzenie(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.dodaj_urzadzenie(z.json(), z.klucz_sesji, z.zrodlo(), z.pochodzenie))


@trasa("POST", "/api/profil/urzadzenie/usun", zdarzenie="urzadzenie", **ZMIANA)
def _usun_urzadzenie(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.usun_urzadzenie(z.json(), z.zrodlo()))


@trasa("POST", "/api/profil/haslo", zdarzenie="zmiana-hasla", **ZMIANA)
def _zmien_haslo(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.zmien_haslo(z.json(), z.klucz_sesji, z.zrodlo()))


@trasa("POST", "/api/profil/email/kod", zdarzenie="zmiana-email", **ZMIANA)
def _kod_nowego_emaila(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.kod_nowego_emaila(z.json(), z.klucz_sesji, z.zrodlo()))


@trasa("POST", "/api/profil/email", zdarzenie="zmiana-email", **ZMIANA)
def _potwierdz_email(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.potwierdz_email(z.json(), z.klucz_sesji, z.zrodlo()))


@trasa("POST", "/api/profil/sesja/wyloguj", zdarzenie="wylogowanie", **ZMIANA)
def _wyloguj_sesje(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.logowanie.wyloguj_sesje(z.json(), z.zrodlo()))


@trasa("GET", "/api/profil/powiadomienia", **ODCZYT)
def _powiadomienia(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.push.widok())


@trasa("POST", "/api/profil/powiadomienia/subskrypcja", zdarzenie="powiadomienia", **ZMIANA)
def _dodaj_subskrypcje(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.push.zapisz_subskrypcje(z.json(), z.zrodlo()))


@trasa("POST", "/api/profil/powiadomienia/usun", zdarzenie="powiadomienia", **ZMIANA)
def _usun_subskrypcje(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.push.usun(z.json(), z.zrodlo()))


@trasa("POST", "/api/profil/powiadomienia/proba", zdarzenie="powiadomienia", **ZMIANA)
def _proba_powiadomienia(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.push.proba(z.zrodlo()))
