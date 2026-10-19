"""Trasy podstawowe: zdrowie usługi, stan zbiorczy i lokalny, szczegóły stron, strona główna, pliki aplikacji instalowanej, pakiety edytora
i terminala oraz pakiety widoków ładowane na żądanie."""

from collections.abc import Callable
from functools import partial
from http import HTTPStatus

from ... import WERSJA_KONTRAKTU, wersja_programu
from ...interfejs import skladanie
from ...interfejs.aplikacja import (
    ADRES_EDYTORA, ADRES_LICENCJI_EDYTORA, ADRES_LICENCJI_TERMINALA, ADRES_TERMINALA, TYP_EDYTORA, TYP_LICENCJI_EDYTORA,
)
from ...interfejs.aplikacja import PLIKI as PLIKI_APLIKACJI
from ...interfejs.strona import NAZWA_SZABLONU, polityka_strony
from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import MAKS_DLUGOSC_ID_CELU
from ..rejestr_tras import Sesja, trasa
from ..zadanie import ZASOB_DLA_STRONY_Z_DYSKU, Odpowiedz, Zadanie, odpowiedz_blad, odpowiedz_json

# Dyrektywa działa tylko w nagłówku (w `<meta>` jest ignorowana): strony nie wolno osadzać w ramce.
BEZ_RAMEK = "frame-ancestors 'none'"


@trasa("GET", "/api/zdrowie", dowody=True)
def _zdrowie(z: Zadanie) -> Odpowiedz:
    mozliwe, powod = z.usluga.akcje_dostepne()
    return odpowiedz_json({
        "ok": True, "serwer": z.usluga.ustawienia.serwer, "wersja_programu": wersja_programu(),
        "wersja_kontraktu": WERSJA_KONTRAKTU, "akcje_mozliwe": mozliwe, "akcje_powod": powod,
    })


def _stan(z: Zadanie, lokalny: bool) -> Odpowiedz:
    tresc = z.usluga.stan_lokalny_json() if lokalny else z.usluga.stan_zbiorczy_json()
    if tresc is None:
        return odpowiedz_blad("stan-niegotowy", "Usługa dopiero zbiera pierwszy stan. Spróbuj za kilka sekund.")
    return Odpowiedz(HTTPStatus.OK, tresc)


trasa("GET", "/api/stan", sesja=Sesja.ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA, dowody=True)(partial(_stan, lokalny=False))
trasa("GET", "/api/stan/lokalny", tylko_z_sasiada=True, odmowa_sasiada="Stan tego serwera odczytują tylko pozostałe serwery Danaco.")(
    partial(_stan, lokalny=True))


def _id_celu_stron(z: Zadanie) -> str:
    id_celu = z.parametr("cel")
    if not id_celu or len(id_celu) > MAKS_DLUGOSC_ID_CELU:
        raise BladAkcji("zle-zadanie", "Brakuje identyfikatora strony albo usługi.")
    return id_celu


@trasa("GET", "/api/strony/szczegoly", sesja=Sesja.ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA, dowody=True)
def _strony_szczegoly(z: Zadanie) -> Odpowiedz:
    id_celu = _id_celu_stron(z)
    szczegoly = {z.usluga.ustawienia.serwer: z.usluga.monitor_stron.szczegoly(id_celu)}
    szczegoly.update(z.usluga.sasiedzi.szczegoly_stron(id_celu))
    return odpowiedz_json({"ok": True, "szczegoly": szczegoly})


@trasa("GET", "/api/strony/szczegoly/lokalne", tylko_z_sasiada=True,
       odmowa_sasiada="Szczegóły stron tego serwera odczytują tylko pozostałe serwery Danaco.")
def _strony_szczegoly_lokalne(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, "serwer": z.usluga.ustawienia.serwer, "szczegoly": z.usluga.monitor_stron.szczegoly(_id_celu_stron(z))}, cors=False)


@trasa("GET", "/", dowody=True)
def _strona(z: Zadanie) -> Odpowiedz:
    """Strona z osadzonym stanem; jej polityka treści (skróty skryptu i stylu, adresy usługi) idzie też w nagłówku HTTP — ta sama,
    którą strona ma w `<meta>`, plus zakaz osadzania w ramce, który działa tylko w nagłówku."""
    tresc = z.usluga.strona_html()
    if tresc is None:
        return odpowiedz_blad("stan-niegotowy", "Strona nie jest jeszcze gotowa. Spróbuj za kilka sekund.")
    polityka = polityka_strony(tresc)
    naglowek = f"{polityka}; {BEZ_RAMEK}" if polityka else BEZ_RAMEK
    return Odpowiedz(HTTPStatus.OK, tresc, "text/html; charset=utf-8", [("Content-Security-Policy", naglowek)], cors=False)


def _plik_aplikacji(z: Zadanie, sciezka: str) -> Odpowiedz:
    """Manifest, service worker i ikony: jawne pliki aplikacji instalowanej, bez sesji."""
    try:
        tresc, typ = z.usluga.aplikacja.odczytaj(sciezka)
    except OSError as blad:
        dziennik.blad_zrodla("aplikacja", blad)
        return odpowiedz_blad("stan-niegotowy", "Plik aplikacji nie jest dostępny. Spróbuj za kilka sekund.", cors=False)
    return Odpowiedz(HTTPStatus.OK, tresc, typ, [ZASOB_DLA_STRONY_Z_DYSKU], cors=False)


for _sciezka in PLIKI_APLIKACJI:
    trasa("GET", _sciezka, dowody=True)(partial(_plik_aplikacji, sciezka=_sciezka))


def _pakiet_strony(z: Zadanie, odczyt: Callable[[bool], tuple[bytes, str]], nazwa: str, tytul: str, licencje: bool = False) -> Odpowiedz:
    """Pakiet skryptu strony (edytor kodu, terminal): jawny; polityka treści strony zna jego skrót, więc przeglądarka zawsze pyta
    o ETag (no-cache), a nieaktualnej kopii nie użyje."""
    try:
        tresc, skrot = odczyt(licencje)
    except OSError as blad:
        dziennik.blad_zrodla(nazwa, blad)
        return odpowiedz_blad("stan-niegotowy", f"{tytul} nie jest dostępny. Spróbuj za kilka sekund.")
    typ = TYP_LICENCJI_EDYTORA if licencje else TYP_EDYTORA
    etag = f'"{skrot[:32]}"'
    naglowki = [("Cache-Control", "no-cache"), ("ETag", etag), ZASOB_DLA_STRONY_Z_DYSKU]
    if z.naglowek("If-None-Match") == etag:
        return Odpowiedz(HTTPStatus.NOT_MODIFIED, b"", typ, naglowki)
    return Odpowiedz(HTTPStatus.OK, tresc, typ, naglowki)


@trasa("GET", ADRES_EDYTORA)
def _edytor(z: Zadanie) -> Odpowiedz:
    return _pakiet_strony(z, z.usluga.aplikacja.edytor, "edytor", "Edytor")


@trasa("GET", ADRES_LICENCJI_EDYTORA)
def _edytor_licencje(z: Zadanie) -> Odpowiedz:
    return _pakiet_strony(z, z.usluga.aplikacja.edytor, "edytor", "Edytor", licencje=True)


@trasa("GET", ADRES_TERMINALA)
def _terminal_pakiet(z: Zadanie) -> Odpowiedz:
    return _pakiet_strony(z, z.usluga.aplikacja.terminal, "terminal", "Terminal")


@trasa("GET", ADRES_LICENCJI_TERMINALA)
def _terminal_licencje(z: Zadanie) -> Odpowiedz:
    return _pakiet_strony(z, z.usluga.aplikacja.terminal, "terminal", "Terminal", licencje=True)


@trasa("GET", "/api/pakiet", sesja=Sesja.WYMAGANA_BEZ_PRZEDLUZENIA, dowody=True)
def _pakiet_na_zadanie(z: Zadanie) -> Odpowiedz:
    """Pakiet widoków poza stroną główną (budżet bajtów strony): kod funkcji składany z modułów interfejsu; wymaga sesji, ale jej nie przedłuża."""
    nazwa = z.parametry().get("nazwa", "")
    if nazwa not in skladanie.PAKIETY_NA_ZADANIE:
        raise BladAkcji("zle-zadanie", "Nie znam takiego pakietu widoków.")
    kod = skladanie.zloz_pakiet(z.usluga.ustawienia.katalog_aplikacji / NAZWA_SZABLONU, nazwa)
    return odpowiedz_json({"ok": True, "nazwa": nazwa, "wersja": wersja_programu(), "kod": kod})
