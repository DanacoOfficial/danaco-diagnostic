"""Trasy odwiedzin (`/api/odwiedziny/*`): zestawienia odwiedzin wszystkich serwerów, parametry w adresie."""

from functools import partial

from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, liczba_ascii, odpowiedz_json

ZESTAWIENIA = ("witryny", "przeglad", "wizyty", "wizyta", "teraz", "google")
# Parametry adresu, które są liczbami (numer strony i liczba wpisów na stronie).
PARAMETRY_LICZBOWE = ("strona", "na_stronie")


def _odwiedziny(z: Zadanie, nazwa: str) -> Odpowiedz:
    """Zestawienia odwiedzin wszystkich serwerów (parametry w adresie); wymaga sesji, także od narzędzi lokalnych."""
    parametry = {k: (v[0] if k not in PARAMETRY_LICZBOWE or not liczba_ascii(v[0]) else int(v[0])) for k, v in z.zapytanie().items()}
    return odpowiedz_json({"ok": True, **{k: w for k, w in z.usluga.odwiedziny.wykonaj(nazwa, parametry).items() if k != "ok"}})


for _nazwa in ZESTAWIENIA:
    trasa("GET", "/api/odwiedziny/" + _nazwa, sesja=Sesja.WYMAGANA_BEZ_PRZEDLUZENIA, dowody=True)(partial(_odwiedziny, nazwa=_nazwa))
