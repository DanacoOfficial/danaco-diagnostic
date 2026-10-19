"""Trasy uprawnień plików (`/api/pliki/uprawnienia/*`): odczyt, podgląd zmiany z jednorazowym tokenem i zmiana uprawnień jednego wpisu po podglądzie.
Zmiana trafia do dziennika akcji: wpis „start”, potem wynik ze stanem przed i po, listą błędów pojedynczych wpisów i plikiem cofania."""

import secrets
from typing import Any

from ...domeny.pliki.podglady_uprawnien import POLA_ZMIANY, WAZNOSC_S
from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import LIMIT_PODGLADU_UPRAWNIEN_S, LIMIT_ZMIANY_UPRAWNIEN_S, MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json
from .pomocnicze import serwer_z_tresci

ZWYKLA = {"sesja": Sesja.WYMAGANA, "zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_B, "zdarzenie": "pliki"}


def tablica_bledow(wynik: dict[str, Any]) -> list[dict[str, Any]]:
    """Lista błędów pojedynczych wpisów z wyniku operacji na plikach (pole `bledy`), bez wpisów o innym kształcie."""
    bledy = wynik.get("bledy")
    return [b for b in bledy if isinstance(b, dict)] if isinstance(bledy, list) else []


@trasa("POST", "/api/pliki/uprawnienia/odczyt", **ZWYKLA)
def _uprawnienia_odczyt(z: Zadanie) -> Odpowiedz:
    serwer = serwer_z_tresci(z)
    return odpowiedz_json({"ok": True, **z.usluga.pliki.json(serwer, "uprawnienia-odczyt", {"sciezki": z.json().get("sciezki")})})


@trasa("POST", "/api/pliki/uprawnienia/podglad", **ZWYKLA)
def _uprawnienia_podglad(z: Zadanie) -> Odpowiedz:
    """Podgląd zmiany i jednorazowy token, bez którego `ustaw` odmawia (parametry zmiany muszą być te same)."""
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {k: zadanie[k] for k in POLA_ZMIANY if k in zadanie}
    wynik = z.usluga.pliki.json(serwer, "uprawnienia-podglad", parametry, czas_s=LIMIT_PODGLADU_UPRAWNIEN_S)
    token = z.usluga.podglady_uprawnien.wydaj(serwer, parametry, wynik)
    return odpowiedz_json({"ok": True, **wynik, "token_podgladu": token, "wazny_s": WAZNOSC_S})


def _odmowa(z: Zadanie, serwer: str, cel: dict[str, Any], blad: BladAkcji, komunikat: str) -> None:
    dziennik.akcja("ostrzezenie", akcja="pliki-uprawnienia-ustaw", serwer=serwer, cel=cel, zrodlo=z.zrodlo(), wynik="blad:" + blad.kod,
                   zdarzenie="wykonanie", komunikat=komunikat)


def _zapisz_wynik(z: Zadanie, serwer: str, cel: dict[str, Any], wynik: dict[str, Any]) -> None:
    cel.update(bylo=wynik.get("bylo"), jest=wynik.get("jest"), zmieniono=wynik.get("zmieniono"), pominiete=wynik.get("pominiete"), uwagi=wynik.get("uwagi"),
               bledow=wynik.get("liczba_bledow"), bledy=[{"sciezka": b.get("sciezka"), "kod": b.get("kod")} for b in tablica_bledow(wynik)],
               dziennik_cofania=wynik.get("dziennik_cofania"))
    dziennik.akcja("ostrzezenie" if wynik.get("liczba_bledow") else "info", akcja="pliki-uprawnienia-ustaw", serwer=serwer, cel=cel, zrodlo=z.zrodlo(),
                   wynik="ok" if not wynik.get("liczba_bledow") else "czesciowo", zdarzenie="wykonanie")


@trasa("POST", "/api/pliki/uprawnienia/ustaw", **ZWYKLA)
def _uprawnienia_ustaw(z: Zadanie) -> Odpowiedz:
    """Zmiana uprawnień jednego wpisu po podglądzie. Dziennik akcji: wpis „start”, potem wynik ze stanem przed i po, listą
    błędów pojedynczych wpisów i plikiem cofania (stan zmienianych wpisów sprzed zmiany, zapisywany na serwerze docelowym)."""
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {k: zadanie[k] for k in POLA_ZMIANY if k in zadanie}
    cel = {"sciezka": parametry.get("sciezka"), "rekurencja": parametry.get("rekurencja") is True}
    try:
        zapis = z.usluga.podglady_uprawnien.zuzyj(zadanie.get("token_podgladu"), serwer, parametry)
    except BladAkcji as blad:
        _odmowa(z, serwer, cel, blad, blad.komunikat)
        raise
    identyfikator = secrets.token_hex(8)
    zdalne = {**parametry, "oczekiwany_ino": zapis.ino, "oczekiwany_dev": zapis.urzadzenie, "podglad_wpisow": zapis.wpisy, "id_operacji": identyfikator}
    cel["id"] = identyfikator
    dziennik.akcja("info", akcja="pliki-uprawnienia-ustaw", serwer=serwer, cel={**cel, "zadanie": {k: v for k, v in parametry.items() if k != "sciezka"}},
                   zrodlo=z.zrodlo(), wynik="start", zdarzenie="start")
    try:
        wynik = z.usluga.pliki.json(serwer, "uprawnienia-ustaw", zdalne, czas_s=LIMIT_ZMIANY_UPRAWNIEN_S)
    except BladAkcji as blad:
        _odmowa(z, serwer, cel, blad, blad.komunikat + f" Zmienione wpisy z ich stanem sprzed zmiany są w pliku uprawnienia-cofanie-*-{identyfikator}.jsonl w katalogu dziennika serwera.")
        raise
    _zapisz_wynik(z, serwer, cel, wynik)
    return odpowiedz_json({"ok": True, **wynik})
