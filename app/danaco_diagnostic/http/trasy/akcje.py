"""Trasy akcji napraw: przygotowanie i wykonanie (`/api/akcje/*`), historia napraw z dziennika akcji i polecenia podpisane od innego serwera
Danaco (`/api/wewnetrzne/akcja`)."""

import re

from ... import historia_napraw
from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import LIMIT_SUROWEGO_DZIENNIKA, MAKS_TRESC_B
from ..rejestr_tras import Sesja, Tresc, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json

WZOR_AKCJI_DZIENNIKA = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
WZOR_SERWERA_DZIENNIKA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
WZOR_LIMITU_DZIENNIKA = re.compile(r"[0-9]{1,4}")


@trasa("GET", "/api/akcje/dziennik", sesja=Sesja.ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA, dowody=True)
def _dziennik_akcji(z: Zadanie) -> Odpowiedz:
    """Historia napraw z filtrami z adresu: `akcja`, `serwer`, `wynik` (`ok`, `nieudane`, `czesciowo`) i `limit`.

    `wszystkie=1` daje widok surowy: wpisy dziennika akcji od najnowszego (także logowania i przygotowania),
    bez łączenia serii, `limit` domyślnie 30; filtry historii napraw nie łączą się z tym widokiem."""
    zapytanie = z.parametry()
    akcja, serwer, wynik, limit = zapytanie.get("akcja") or None, zapytanie.get("serwer") or None, zapytanie.get("wynik") or None, zapytanie.get("limit")
    wszystkie = zapytanie.get("wszystkie")
    if (akcja is not None and not WZOR_AKCJI_DZIENNIKA.fullmatch(akcja)) or (serwer is not None and not WZOR_SERWERA_DZIENNIKA.fullmatch(serwer)) \
            or (wynik is not None and wynik not in historia_napraw.WYNIKI) or (wszystkie not in (None, "0", "1")) \
            or (wszystkie == "1" and (akcja or serwer or wynik)) \
            or (limit is not None and not (WZOR_LIMITU_DZIENNIKA.fullmatch(limit) and 1 <= int(limit) <= historia_napraw.MAKS_LIMIT)):
        raise BladAkcji("dane-niepoprawne", "Niepoprawny filtr historii napraw.")
    if wszystkie == "1":
        return odpowiedz_json({"ok": True, "wpisy": dziennik.ostatnie_akcje(int(limit or LIMIT_SUROWEGO_DZIENNIKA))})
    akcje = dziennik.ostatnie_akcje(historia_napraw.MAKS_PRZEGLADANYCH_WPISOW)
    return odpowiedz_json({"ok": True, **historia_napraw.historia(akcje, akcja=akcja, serwer=serwer, wynik=wynik, limit=int(limit or historia_napraw.DOMYSLNY_LIMIT),
                                                                  niepelna=len(akcje) >= historia_napraw.MAKS_PRZEGLADANYCH_WPISOW)})


@trasa("POST", "/api/akcje/przygotuj", sesja=Sesja.ZALOGOWANY_OPCJONALNIE, zrodlo_strony=True, maks_tresci_b=MAKS_TRESC_B, zdarzenie="przygotuj", dowody=True)
def _przygotuj(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.akcje.przygotuj(z.json(), z.zrodlo()))


@trasa("POST", "/api/akcje/wykonaj", sesja=Sesja.ZALOGOWANY_OPCJONALNIE, zrodlo_strony=True, maks_tresci_b=MAKS_TRESC_B, zdarzenie="wykonanie")
def _wykonaj(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.akcje.wykonaj(z.json(), z.zrodlo(), zalogowany=z.zalogowany))


@trasa("POST", "/api/wewnetrzne/akcja", tresc=Tresc.SUROWA, maks_tresci_b=MAKS_TRESC_B, tylko_z_sasiada=True,
       odmowa_sasiada="To polecenie może wysłać tylko inny serwer Danaco.", zdarzenie="polecenie-podpisane")
def _wewnetrzna(z: Zadanie) -> Odpowiedz:
    """Polecenie podpisane od innego serwera Danaco (adres z listy sąsiadów, bez nagłówka Origin): treść JSON do 16 KiB z podpisem w nagłówku."""
    try:
        tresc = z.tresc(MAKS_TRESC_B)
        if not tresc:
            raise BladAkcji("zle-zadanie", "Polecenie nie może być puste.")
    except BladAkcji as blad:
        z.odmowa_do_dziennika(blad)
        raise
    wynik = z.usluga.akcje.wykonaj_podpisane(tresc.decode("utf-8", errors="replace"), z.naglowek("X-Danaco-Diagnostic-Podpis", ""), z.zrodlo())
    return odpowiedz_json(wynik, cors=False)
