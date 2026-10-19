"""Akcje na innym serwerze Danaco: polecenie podpisane wysyła `Sasiedzi`, a serwer docelowy waliduje cel u siebie i wykonuje akcję na żywych danych.

Tu są limity czasu tych poleceń, sprawdzenie kształtu odpowiedzi i odczyty tylko do wglądu (`sprawdz-dostep`, `testuj-polaczenia`,
`porzadek-procesow` na sąsiedzie). Przełączenie na wspólnego wykonawcę zdalnego (`domeny/serwery/zdalne.py`) jest zadaniem fali 3.
"""

from typing import Any

from ..domeny.serwery.sasiedzi import Sasiedzi
from ..ustawienia import Ustawienia
from ..uwierzytelnianie import BladAkcji
from .cele import SEKRET_ZADANIA, ZRODLO_ZADANIA

LIMIT_POLECENIA_ZDALNEGO_S = 150.0
LIMIT_PRZYGOTOWANIA_ZDALNEGO_S = 30.0
LIMIT_SPRAWDZENIA_DOSTEPU_S = 60.0
POLA_PRZYGOTOWANIA = ("opis", "skutek", "ostrzezenia", "ryzyko", "ryzyko_opis", "odwracalne", "cofniecie", "szczegoly")


def wynik_zdalny(odpowiedz: dict[str, Any], pola: tuple[str, ...], opcjonalne: tuple[str, ...] = ()) -> dict[str, Any]:
    if not odpowiedz.get("ok"):
        dodatkowe = {k: v for k, v in odpowiedz.items() if k not in ("ok", "kod", "komunikat")}
        raise BladAkcji(str(odpowiedz.get("kod") or "blad-wykonania"), str(odpowiedz.get("komunikat") or "Inny serwer Danaco odmówił wykonania akcji."), **dodatkowe)
    if any(p not in odpowiedz for p in pola):
        raise BladAkcji("blad-wykonania", "Inny serwer Danaco odpowiedział w niezrozumiały sposób.")
    return {**{p: odpowiedz[p] for p in pola}, **{p: odpowiedz[p] for p in opcjonalne if p in odpowiedz}}


def przygotuj_zdalnie(sasiedzi: Sasiedzi, serwer: str, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    tresc = {"akcja": akcja, "cel": cel, "tryb": "przygotuj", "zrodlo_wlasciciela": ZRODLO_ZADANIA.get()}
    odpowiedz = sasiedzi.wyslij_polecenie(serwer, tresc, LIMIT_PRZYGOTOWANIA_ZDALNEGO_S)
    return wynik_zdalny(odpowiedz, POLA_PRZYGOTOWANIA, ("krytyczne",))


def wykonaj_zdalnie(sasiedzi: Sasiedzi, serwer: str, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    tresc = {"akcja": akcja, "cel": cel, "tryb": "wykonaj", "zrodlo_wlasciciela": ZRODLO_ZADANIA.get()}
    if SEKRET_ZADANIA.get() is not None:
        tresc["sekret"] = SEKRET_ZADANIA.get()
    odpowiedz = sasiedzi.wyslij_polecenie(serwer, tresc, LIMIT_POLECENIA_ZDALNEGO_S)
    return wynik_zdalny(odpowiedz, ("komunikat", "szczegoly"), ("wiersze",))


def odczyt_zdalny(sasiedzi: Sasiedzi, ustawienia: Ustawienia, serwer: str, akcja: str) -> dict[str, Any]:
    """Szczegóły akcji tylko do odczytu wykonanej na wskazanym innym serwerze (bez tokenu i potwierdzenia, bez wpisu w dzienniku napraw)."""
    if not isinstance(serwer, str) or ustawienia.sasiad(serwer) is None:
        raise BladAkcji("serwer-nieznany", f"Nie znam serwera {serwer}.")
    odpowiedz = sasiedzi.wyslij_polecenie(serwer, {"akcja": akcja, "cel": {}, "tryb": "wykonaj"}, LIMIT_SPRAWDZENIA_DOSTEPU_S)
    return wynik_zdalny(odpowiedz, ("komunikat", "szczegoly"))["szczegoly"]


def przywroc_klucze_zdalnie(sasiedzi: Sasiedzi, serwer: str) -> str:
    """Prosi inny serwer o przywrócenie kluczy SSH ze swojego wzorca dostępu (część naprawy połączenia SSH) i zwraca jego komunikat."""
    odpowiedz = sasiedzi.wyslij_polecenie(serwer, {"akcja": "przywroc-klucze-ssh", "cel": {}, "tryb": "wykonaj"}, LIMIT_POLECENIA_ZDALNEGO_S)
    return wynik_zdalny(odpowiedz, ("komunikat", "szczegoly"), ("wiersze",))["komunikat"]
