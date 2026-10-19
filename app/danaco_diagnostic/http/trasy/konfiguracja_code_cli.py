"""Trasy zakładki Danaco Config (`/api/danaco-config/*`): odczyty (raport, katalog opcji, miejsca, historia, zmiany, wersje Code CLI, instrukcje, bloki,
narzędzia Danaco, programy, polityka serwera, szablony, publikacja, hooki), podgląd zmian bez zapisu oraz walidacja i próby reguł hooków. Odczyty to
słownik `ODCZYTY` (nazwa → wywołanie serwisu), a nie ciąg porównań; zapisy konfiguracji idą przez akcje (okno skutków), nie przez te trasy."""

from collections.abc import Callable
from functools import partial
from typing import Any

from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import MAKS_TRESC_ASYSTENTA_B, MAKS_TRESC_KONFIGURACJI_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, liczba_ascii, odpowiedz_json

# Walidacja i próby reguł hooków (`validate`, `trial`, `trial-24h`): wywołują program reguł hooków (`hook_rules.py`), niczego nie zapisują w repozytorium.
OPERACJE_HOOKOW = ("validate", "trial", "trial-24h")


def _limit(parametry: dict[str, str]) -> dict[str, int]:
    limit = parametry.get("limit")
    if limit is not None and not liczba_ascii(limit):
        raise BladAkcji("zle-zadanie", "Limit musi być liczbą.")
    return {"limit": int(limit)} if limit is not None else {}


# Odczyty zakładki: nazwa w adresie → wywołanie serwisu z parametrami adresu (serwis `usluga.config`).
ODCZYTY: dict[str, Callable[[Any, dict[str, str]], dict[str, Any]]] = {
    "raport": lambda c, p: c.raport(),
    "katalog": lambda c, p: c.katalog(),
    "miejsce": lambda c, p: c.miejsce(p.get("id")),
    "historia": lambda c, p: c.historia({**{k: p[k] for k in ("miejsce", "po") if k in p}, **_limit(p)}),
    "zmiana": lambda c, p: c.zmiana(p.get("commit")),
    "wersje": lambda c, p: c.wersje(),
    "instrukcja": lambda c, p: c.instrukcja(p.get("id")),
    "bloki": lambda c, p: c.bloki(),
    "blok": lambda c, p: c.blok(p.get("nazwa")),
    "mcp": lambda c, p: c.mcp(p.get("id")),
    "programy": lambda c, p: c.programy(),
    "polityka-serwera": lambda c, p: c.polityka(p.get("serwer")),
    "podagenci": lambda c, p: c.podagenci(),
    "zmienne-danaco": lambda c, p: c.zmienne_danaco(),
    "hooki": lambda c, p: c.hooki(),
    "hooki/scope": lambda c, p: c.hooki_zasieg(),
    "hooki/journal": lambda c, p: c.hooki_dziennik(p.get("rule"), p.get("since")),
    "hooki/notifications": lambda c, p: c.hooki_powiadomienia(p.get("since")),
    "hooki/zainstalowane": lambda c, p: c.hooki_zainstalowane(),
    "hooki/trial-24h": lambda c, p: c.hooki_proba_24h_wynik(p.get("id")),
    "szablony": lambda c, p: c.szablony(),
    "publikacja": lambda c, p: c.publikacja(),
    "zmiana-zasobu": lambda c, p: c.zmiana_zasobu(p.get("commit")),
    "historia-zasobow": lambda c, p: c.historia_zasobow(_limit(p)),
}


def _config_odczyt(z: Zadanie, odczyt: str) -> Odpowiedz:
    """Odczyty zakładki Danaco Config: wymagają sesji, ale jej nie przedłużają."""
    return odpowiedz_json({"ok": True, **ODCZYTY[odczyt](z.usluga.config, z.parametry())})


for _odczyt in ODCZYTY:
    trasa("GET", "/api/danaco-config/" + _odczyt, sesja=Sesja.WYMAGANA_BEZ_PRZEDLUZENIA, dowody=True)(partial(_config_odczyt, odczyt=_odczyt))


def _config_hooki_zapis(z: Zadanie, nazwa: str) -> Odpowiedz:
    """Walidacja reguł hooków i próby reguły (`validate`, `trial`, `trial-24h`): wywołują program reguł hooków (`hook_rules.py`), niczego nie zapisują w repozytorium konfiguracji."""
    zdarzenie = "config-hooki-" + nazwa
    zadanie = z.json()
    config = z.usluga.config
    wywolanie = {"validate": config.hooki_walidacja, "trial": config.hooki_proba, "trial-24h": config.hooki_proba_24h}[nazwa]
    regula = zadanie.get("rule") if isinstance(zadanie.get("rule"), dict) else {}
    cel = {"rodzaj": "hook-rules", "zakres": str(zadanie.get("rule_id") or regula.get("id") or "reguly")[:80] if nazwa != "validate" else "reguly"}
    try:
        wynik = wywolanie(zadanie)
    except BladAkcji as blad:
        dziennik.akcja("ostrzezenie", akcja=zdarzenie, cel=cel, zrodlo=z.zrodlo(), wynik="odmowa:" + blad.kod, zdarzenie="przygotuj", komunikat=blad.komunikat)
        raise
    dziennik.akcja("info", akcja=zdarzenie, cel=cel, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="przygotuj")
    return odpowiedz_json({"ok": True, **wynik})


for _nazwa in OPERACJE_HOOKOW:
    trasa("POST", "/api/danaco-config/hooki/" + _nazwa, sesja=Sesja.WYMAGANA, zrodlo_strony=True, maks_tresci_b=MAKS_TRESC_KONFIGURACJI_B,
          zdarzenie="config-hooki-" + _nazwa, dowody=_nazwa == "validate")(partial(_config_hooki_zapis, nazwa=_nazwa))


@trasa("POST", "/api/danaco-config/podglad", sesja=Sesja.WYMAGANA, zrodlo_strony=True, maks_tresci_b=MAKS_TRESC_ASYSTENTA_B, zdarzenie="config-podglad", dowody=True)
def _config_podglad(z: Zadanie) -> Odpowiedz:
    """Podgląd zmiany konfiguracji miejsca: kontrola i złożenie kandydata bez zapisu; wynik niesie identyfikator propozycji dla akcji zapisu."""
    zadanie = z.json()
    cel = {"miejsce": str(zadanie.get("miejsce"))[:80], "pola": sorted(str(k)[:100] for k in zadanie.get("pola") or {})[:30] if isinstance(zadanie.get("pola"), dict) else [],
           "sekcje": sorted(str(k)[:20] for k in zadanie.get("tresc") or {})[:10] if isinstance(zadanie.get("tresc"), dict) else []}
    try:
        wynik = z.usluga.config.podglad(zadanie)
    except BladAkcji as blad:
        dziennik.akcja("ostrzezenie", akcja="config-podglad", cel=cel, zrodlo=z.zrodlo(), wynik="odmowa:" + blad.kod, zdarzenie="przygotuj", komunikat=blad.komunikat)
        raise
    dziennik.akcja("info", akcja="config-podglad", cel=cel, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="przygotuj")
    return odpowiedz_json({"ok": True, **wynik})


@trasa("POST", "/api/danaco-config/podglad-zasobu", sesja=Sesja.WYMAGANA, zrodlo_strony=True, maks_tresci_b=MAKS_TRESC_KONFIGURACJI_B,
       zdarzenie="config-podglad-zasobu", dowody=True)
def _config_podglad_zasobu(z: Zadanie) -> Odpowiedz:
    """Podgląd zmiany spoza katalogu miejsca (instrukcja, blok, narzędzia MCP, polityka serwera, nowe miejsce): kontrola i złożenie kandydata bez zapisu."""
    zadanie = z.json()
    cel = {"rodzaj": str(zadanie.get("rodzaj"))[:30], "zakres": str(zadanie.get("miejsce") or zadanie.get("nazwa") or zadanie.get("serwer") or zadanie.get("projekt"))[:80]}
    try:
        wynik = z.usluga.config.podglad_zasobu(zadanie)
    except BladAkcji as blad:
        dziennik.akcja("ostrzezenie", akcja="config-podglad-zasobu", cel=cel, zrodlo=z.zrodlo(), wynik="odmowa:" + blad.kod, zdarzenie="przygotuj", komunikat=blad.komunikat)
        raise
    dziennik.akcja("info", akcja="config-podglad-zasobu", cel=cel, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="przygotuj")
    return odpowiedz_json({"ok": True, **wynik})
