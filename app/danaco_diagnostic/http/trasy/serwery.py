"""Trasy serwerów Danaco: dodawanie, usuwanie i wyłączanie serwerów ze strony (`/api/serwery/*`) oraz test połączeń z wybranym serwerem."""

from ..limity import MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json
from .pomocnicze import serwer_z_tresci

# Zmiany ze strony: ważna sesja bez wyjątku dla narzędzi lokalnych (inaczej każdy proces na tym serwerze mógłby np. wysłać klucz serwerów
# pod obcy adres przez „Dodaj serwer”).
ZMIANA = {"sesja": Sesja.WYMAGANA, "zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_B}


@trasa("GET", "/api/serwery/dodawanie", sesja=Sesja.WYMAGANA_BEZ_PRZEDLUZENIA)
def _dodawanie_serwera(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, "dodawanie": z.usluga.dodawanie.stan()})


@trasa("POST", "/api/serwery/dodaj", zdarzenie="dodanie-serwera", **ZMIANA)
def _dodaj_serwer(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, "dodawanie": z.usluga.dodawanie.rozpocznij(z.json(), z.zrodlo())})


@trasa("POST", "/api/serwery/usun", zdarzenie="usuniecie-serwera", **ZMIANA)
def _usun_serwer(z: Zadanie) -> Odpowiedz:
    z.usluga.dodawanie.usun(z.json(), z.zrodlo())
    return odpowiedz_json({"ok": True})


@trasa("POST", "/api/serwery/wylacz", zdarzenie="wylaczenie-serwera", **ZMIANA)
def _wylacz_serwer(z: Zadanie) -> Odpowiedz:
    z.usluga.dodawanie.ustaw_wylaczony(z.json(), z.zrodlo())
    return odpowiedz_json({"ok": True})


@trasa("POST", "/api/polaczenia/testuj", zdarzenie="polaczenia", dowody=True, **ZMIANA)
def _polaczenia_testuj(z: Zadanie) -> Odpowiedz:
    """Test połączeń wskazanego serwera (SSH, sieć prywatna, tunel, usługi sieciowe, Danaco Too); sam odczyt, bez wpisu w dzienniku napraw."""
    return odpowiedz_json({"ok": True, **z.usluga.akcje.testuj_polaczenia(serwer_z_tresci(z))})
