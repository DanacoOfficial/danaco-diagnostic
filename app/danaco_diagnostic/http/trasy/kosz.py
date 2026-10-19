"""Trasy kosza w eksploratorze plików (`/api/kosz/*`): lista, rozmiary, przywracanie, usuwanie i opróżnianie. Przywrócenie, usunięcie i opróżnienie
to jeden wpis dziennika akcji na paczkę (lista elementów i wynik każdego)."""

from typing import Any

from ...domeny.pliki import kosz_wpisy
from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import LIMIT_KOSZA_S, LIMIT_PRZYWRACANIA_S, MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json
from .pomocnicze import serwer_z_tresci

ZWYKLA = {"sesja": Sesja.WYMAGANA, "zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_B, "zdarzenie": "kosz"}


@trasa("POST", "/api/kosz/lista", **ZWYKLA)
def _kosz_lista(z: Zadanie) -> Odpowiedz:
    serwer = serwer_z_tresci(z)
    parametry = {"szukaj": z.json()["szukaj"]} if "szukaj" in z.json() else {}
    return odpowiedz_json({"ok": True, **z.usluga.pliki.json(serwer, "kosz-lista", parametry, czas_s=LIMIT_KOSZA_S)})


@trasa("POST", "/api/kosz/rozmiar", **ZWYKLA)
def _kosz_rozmiar(z: Zadanie) -> Odpowiedz:
    serwer = serwer_z_tresci(z)
    return odpowiedz_json({"ok": True, **z.usluga.pliki.json(serwer, "kosz-rozmiar", {"sciezki": z.json().get("sciezki")}, czas_s=LIMIT_KOSZA_S)})


def _kosz_zmiana(z: Zadanie, operacja: str, parametry: dict[str, Any], serwer: str, czas_s: float) -> dict[str, Any]:
    """Przywrócenie albo usunięcie wpisów kosza: cała paczka to jeden wpis dziennika akcji z listą elementów i wynikiem każdego."""
    try:
        wynik = z.usluga.pliki.json(serwer, operacja, parametry, czas_s=czas_s)
    except BladAkcji as blad:
        dziennik.akcja("ostrzezenie", akcja=operacja, serwer=serwer, cel={"wpisy": len(parametry["wpisy"]) if isinstance(parametry.get("wpisy"), list) else 0} if "wpisy" in parametry else {}, zrodlo=z.zrodlo(),
                       wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
        raise
    paczka = kosz_wpisy.wpis_dziennika_paczki(wynik.get("wyniki"), obcieto=bool(wynik["obcieto"]) if operacja == "kosz-oproznij" and "obcieto" in wynik else None)
    if paczka is not None:
        dziennik.akcja(paczka["poziom"], akcja=operacja, serwer=serwer, cel=paczka["cel"], zrodlo=z.zrodlo(), wynik=paczka["wynik"],
                       zdarzenie="wykonanie", komunikat=paczka["komunikat"])
        z.usluga.po_zmianie_kosza(serwer)
    return wynik


@trasa("POST", "/api/kosz/przywroc", **ZWYKLA)
def _kosz_przywroc(z: Zadanie) -> Odpowiedz:
    serwer = serwer_z_tresci(z)
    parametry = {"wpisy": z.json().get("wpisy"), "konflikt": z.json().get("konflikt", "zapytaj")}
    return odpowiedz_json({"ok": True, **_kosz_zmiana(z, "kosz-przywroc", parametry, serwer, LIMIT_PRZYWRACANIA_S)})


@trasa("POST", "/api/kosz/usun", **ZWYKLA)
def _kosz_usun(z: Zadanie) -> Odpowiedz:
    serwer = serwer_z_tresci(z)
    return odpowiedz_json({"ok": True, **_kosz_zmiana(z, "kosz-usun", {"wpisy": z.json().get("wpisy")}, serwer, LIMIT_PRZYWRACANIA_S)})


@trasa("POST", "/api/kosz/oproznij", **ZWYKLA)
def _kosz_oproznij(z: Zadanie) -> Odpowiedz:
    serwer = serwer_z_tresci(z)
    return odpowiedz_json({"ok": True, **_kosz_zmiana(z, "kosz-oproznij", {}, serwer, LIMIT_PRZYWRACANIA_S)})
