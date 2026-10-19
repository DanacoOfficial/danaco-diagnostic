"""Trasy Danaco Too (`/api/danaco-too/*`): stan rdzenia i usług, działania (parowanie, odłączenie, wymiana klucza, pomiar kont) i rozmowa z asystentem Too.
Wszystkie wymagają zalogowanej sesji (nagłówek `Authorization`, którego obca strona nie ustawi); żądania POST nie sprawdzają nagłówka Origin.

  GET  /api/danaco-too/stan        stan zbiorczy
  POST /api/danaco-too/akcja       {"akcja": "polacz"|"odlacz"|"rotacja-klucza"|"pomiar-kont", "kod"?, "nazwa"?}
  POST /api/danaco-too/rozmowa     {"tekst": "...", "rozmowa"?: "<id>"} → odpowiedź asystenta (do 120 s)

Błędy rdzenia (`BladToo`) są odmowami `BladAkcji`, więc warstwa HTTP zamienia je na odpowiedź bez ręcznego tłumaczenia."""

from functools import partial
from pathlib import Path

from ...domeny.danaco_too import danaco_too as too
from ..limity import MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json


def _obsluz(z: Zadanie, rodzaj: str) -> Odpowiedz:
    katalog = Path(z.usluga.ustawienia.katalog_danych)
    if rodzaj == "stan":
        return odpowiedz_json({"ok": True, **too.stan(katalog)})
    zadanie = z.json()
    if rodzaj == "rozmowa":
        wynik = too.rozmowa(katalog, zadanie.get("tekst", ""), zadanie.get("rozmowa"))
    else:
        akcja = zadanie.get("akcja")
        if akcja == "polacz":
            wynik = too.polacz(katalog, zadanie.get("kod", ""), zadanie.get("nazwa", ""))
        elif akcja == "odlacz":
            wynik = too.odlacz(katalog)
        elif akcja == "rotacja-klucza":
            wynik = too.rotacja_klucza(katalog)
        elif akcja == "pomiar-kont":
            wynik = too.pomiar_kont()
        else:
            raise too.BladToo("akcja-nieznana", "Nieznane działanie Danaco Too.")
    return odpowiedz_json({"ok": True, **wynik})


trasa("GET", "/api/danaco-too/stan", sesja=Sesja.WYMAGANA_BEZ_PRZEDLUZENIA)(partial(_obsluz, rodzaj="stan"))
trasa("POST", "/api/danaco-too/akcja", sesja=Sesja.WYMAGANA, maks_tresci_b=MAKS_TRESC_B)(partial(_obsluz, rodzaj="akcja"))
trasa("POST", "/api/danaco-too/rozmowa", sesja=Sesja.WYMAGANA, maks_tresci_b=MAKS_TRESC_B)(partial(_obsluz, rodzaj="rozmowa"))
