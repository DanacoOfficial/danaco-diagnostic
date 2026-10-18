"""Sekcja `odwiedziny`: statystyki odwiedzin z dzienników Caddy — witryny, aliasy, usługi, zmiany źródła danych, Search Console, adresy wewnętrzne."""

import fnmatch
import ipaddress
from datetime import date
from typing import Any

from .domyslne import ODWIEDZINY_POLA, SEARCH_CONSOLE_POLA
from .model import Odwiedziny, SearchConsole
from .wartosci import _blad, _calkowita, _lista_tekstow, _przelacznik, _sciezka, _sciezka_lub_nic, _sciezki


def _slownik_hostow(dane: dict[str, Any], pole: str, domyslny: dict[str, str]) -> dict[str, str]:
    wartosc = dane.get(pole, domyslny)
    if not isinstance(wartosc, dict) or not all(isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip() for k, v in wartosc.items()):
        raise _blad(f"odwiedziny.{pole}", "musi być obiektem, w którym nazwie hosta odpowiada niepusta nazwa domeny albo hosta")
    return {k.strip().lower(): v.strip().lower() for k, v in wartosc.items()}


def _zmiany_zrodla(dane: Any, domyslne: tuple[tuple[str, str, str, bool], ...], witryny: tuple[str, ...]) -> tuple[tuple[str, str, str, bool], ...]:
    """Lista zmian źródła danych: każda dotyczy witryny z listy `witryny`, ma istniejącą datę i opis; `bez_zasobow` (domyślnie fałsz) oznacza brak plików strony w dzienniku."""
    pole = "odwiedziny.zmiany_zrodla"
    if dane is None:
        return domyslne
    if not isinstance(dane, list):
        raise _blad(pole, "musi być listą obiektów z polami „witryna”, „od” (RRRR-MM-DD), „opis” i opcjonalnie „bez_zasobow”")
    wynik = []
    for i, wpis in enumerate(dane):
        miejsce = f"{pole}[{i}]"
        if not isinstance(wpis, dict) or not {"witryna", "od", "opis"} <= set(wpis) <= {"witryna", "od", "opis", "bez_zasobow"}:
            raise _blad(miejsce, "musi być obiektem z polami „witryna”, „od”, „opis” i opcjonalnie „bez_zasobow”")
        if not all(isinstance(wpis[k], str) and wpis[k].strip() for k in ("witryna", "od", "opis")) or not isinstance(wpis.get("bez_zasobow", False), bool):
            raise _blad(miejsce, "ma niepoprawny typ pola (teksty oraz wartość true albo false w „bez_zasobow”)")
        try:
            date.fromisoformat(wpis["od"].strip())
        except ValueError:
            raise _blad(f"{miejsce}.od", "musi być istniejącą datą w formacie RRRR-MM-DD") from None
        host = wpis["witryna"].strip().lower()
        if not any(fnmatch.fnmatchcase(host, wzor) for wzor in witryny):
            raise _blad(f"{miejsce}.witryna", f"({host}) nie występuje na liście odwiedziny.witryny")
        wynik.append((host, wpis["od"].strip(), wpis["opis"].strip(), bool(wpis.get("bez_zasobow", False))))
    return tuple(wynik)


def _aliasy(dane: dict[str, Any], domyslne: dict[str, str]) -> dict[str, str]:
    """Aliasy host → cel bez przekierowania na siebie i bez cykli (cykl uniemożliwiłby doliczenie aliasu do hosta docelowego)."""
    aliasy = _slownik_hostow(dane, "aliasy", domyslne)
    for alias, cel in aliasy.items():
        if alias == cel:
            raise _blad("odwiedziny.aliasy", f"zawiera alias {alias} prowadzący na samego siebie")
        odwiedzone = {alias}
        while cel in aliasy:
            if cel in odwiedzone:
                raise _blad("odwiedziny.aliasy", f"zawiera cykl przekierowań z udziałem {alias}")
            odwiedzone.add(cel)
            cel = aliasy[cel]
    return aliasy


def _adresy_sieci(dane: dict[str, Any], pole: str, domyslna: tuple[str, ...]) -> tuple[str, ...]:
    wartosci = _lista_tekstow(dane, pole, domyslna)
    for wartosc in wartosci:
        try:
            ipaddress.ip_network(wartosc, strict=False)
        except ValueError:
            raise _blad(f"odwiedziny.{pole}", f"zawiera niepoprawny adres albo sieć: {wartosc}") from None
    return wartosci


def _search_console(dane: Any) -> SearchConsole | None:
    if dane is None:
        return None
    if not isinstance(dane, dict) or set(dane) - SEARCH_CONSOLE_POLA:
        raise _blad("odwiedziny.search_console", "musi być obiektem z polami klucz, wlasciwosci, uzupelnienie_dni, opoznienie_dni")
    return SearchConsole(
        klucz=_sciezka(dane, "klucz"),
        wlasciwosci=_lista_tekstow(dane, "wlasciwosci", ()),
        uzupelnienie_dni=_calkowita(dane, "uzupelnienie_dni", 486, 1, 487),
        opoznienie_dni=_calkowita(dane, "opoznienie_dni", 3, 0, 30),
    )


def _odwiedziny(dane: Any) -> Odwiedziny:
    if dane is None:
        return Odwiedziny()
    if not isinstance(dane, dict) or set(dane) - ODWIEDZINY_POLA:
        nieznane = ", ".join(sorted(set(dane) - ODWIEDZINY_POLA)) if isinstance(dane, dict) else ""
        raise _blad("odwiedziny", "musi być obiektem ze znanymi polami" + (f" (nieznane: {nieznane})" if nieznane else ""))
    domyslne = Odwiedziny()
    witryny = _lista_tekstow(dane, "witryny", domyslne.witryny, "odwiedziny.witryny")
    return Odwiedziny(
        wlaczone=_przelacznik(dane, "wlaczone", domyslne.wlaczone, "odwiedziny.wlaczone"),
        katalog_danych=_sciezka_lub_nic(dane, "katalog_danych", None),
        katalogi_dziennikow=_sciezki(dane, "katalogi_dziennikow", domyslne.katalogi_dziennikow, "odwiedziny"),
        konfiguracje_caddy=_sciezki(dane, "konfiguracje_caddy", domyslne.konfiguracje_caddy, "odwiedziny"),
        witryny=witryny,
        aliasy=_aliasy(dane, domyslne.aliasy),
        uslugi=_slownik_hostow(dane, "uslugi", domyslne.uslugi),
        techniczne=_lista_tekstow(dane, "techniczne", domyslne.techniczne, "odwiedziny.techniczne"),
        zaparkowane=_lista_tekstow(dane, "zaparkowane", domyslne.zaparkowane, "odwiedziny.zaparkowane"),
        zmiany_zrodla=_zmiany_zrodla(dane.get("zmiany_zrodla"), domyslne.zmiany_zrodla, witryny),
        testowe=_lista_tekstow(dane, "testowe", domyslne.testowe, "odwiedziny.testowe"),
        etapy_testowe=_lista_tekstow(dane, "etapy_testowe", domyslne.etapy_testowe, "odwiedziny.etapy_testowe"),
        przerwa_wizyty_min=_calkowita(dane, "przerwa_wizyty_min", domyslne.przerwa_wizyty_min, 1, 240),
        retencja_dni=_calkowita(dane, "retencja_dni", domyslne.retencja_dni, 1, 3650),
        co_ile_s=_calkowita(dane, "co_ile_s", domyslne.co_ile_s, 10, 86400),
        geolokalizacja=_przelacznik(dane, "geolokalizacja", domyslne.geolokalizacja, "odwiedziny.geolokalizacja"),
        search_console=_search_console(dane.get("search_console")),
        adresy_wewnetrzne=_adresy_sieci(dane, "adresy_wewnetrzne", domyslne.adresy_wewnetrzne),
        pomijaj_adresy_logowania=_przelacznik(dane, "pomijaj_adresy_logowania", domyslne.pomijaj_adresy_logowania, "odwiedziny.pomijaj_adresy_logowania"),
    )
