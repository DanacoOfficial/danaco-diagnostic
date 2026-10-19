"""Trasy wyników maszyn wirtualnych uruchomionych z tej strony: zebranie wyników do archiwum i pobranie go linkiem jednorazowym (`/api/maszyny/wyniki*`)."""

from functools import partial
from http import HTTPStatus

from ...rdzen.dziennik import dziennik
from ...zbieracze import maszyny
from ..bledy import BladAkcji
from ..limity import MAKS_NAZW_W_DZIENNIKU, MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Strumien, Zadanie, odpowiedz_json
from .pomocnicze import KAWALEK_POBRANIA_B, serwer_z_tresci


@trasa("POST", "/api/maszyny/wyniki", sesja=Sesja.WYMAGANA, zrodlo_strony=True, maks_tresci_b=MAKS_TRESC_B, zdarzenie="maszyny")
def _maszyny_wyniki_przygotuj(z: Zadanie) -> Odpowiedz:
    """Zbiera wyniki z maszyny uruchomionej z tej strony do archiwum i wydaje link do jego pobrania (sesja jest wymagana)."""
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    strefa, gniazdo = zadanie.get("strefa"), zadanie.get("gniazdo")
    cel = {
        "strefa": strefa if isinstance(strefa, str) and maszyny.WZOR_STREFY.fullmatch(strefa) else None,
        "gniazdo": gniazdo if isinstance(gniazdo, int) and not isinstance(gniazdo, bool) and 1 <= gniazdo <= maszyny.MAKS_NUMER_GNIAZDA else None,
    }
    try:
        if serwer != z.usluga.ustawienia.serwer:
            raise BladAkcji("serwer-nieznany", f"Maszyny wirtualne ma tylko serwer {z.usluga.ustawienia.serwer}.")
        if cel["strefa"] is None or cel["gniazdo"] is None:
            raise BladAkcji("zle-zadanie", "Maszynę trzeba wskazać strefą i numerem gniazda.")
        wynik = z.usluga.wyniki_maszyn.przygotuj(cel["strefa"], cel["gniazdo"], zadanie.get("sciezki"), z.zrodlo())
    except BladAkcji as blad:
        dziennik.akcja("ostrzezenie", akcja="pobierz-wyniki-maszyny", serwer=serwer, cel=cel, zrodlo=z.zrodlo(), wynik="blad:" + blad.kod,
                       zdarzenie="wykonanie", komunikat=blad.komunikat)
        raise
    dziennik.akcja("info", akcja="pobierz-wyniki-maszyny", serwer=serwer, cel={**cel, "sciezki": zadanie["sciezki"][:MAKS_NAZW_W_DZIENNIKU], "bajtow": wynik["rozmiar"]},
                   zrodlo=z.zrodlo(), wynik="ok", zdarzenie="wykonanie")
    return odpowiedz_json({"ok": True, **wynik})


@trasa("GET", "/api/maszyny/wyniki/plik")
def _maszyny_wyniki_plik(z: Zadanie) -> Odpowiedz:
    """Pobranie archiwum wyników jednorazowym linkiem (przeglądarka otwiera go bez nagłówka Authorization); plik znika po wysłaniu."""
    wynik = z.usluga.wyniki_maszyn.odbierz(z.parametr("t"), z.zrodlo())
    try:
        plik = wynik.plik.open("rb")
    except OSError:
        wynik.plik.unlink(missing_ok=True)
        raise

    def zakoncz() -> None:
        plik.close()
        wynik.plik.unlink(missing_ok=True)

    naglowki = [("Content-Disposition", f"attachment; filename=\"{wynik.nazwa}\"")]
    return Odpowiedz(HTTPStatus.OK, Strumien(iter(partial(plik.read, KAWALEK_POBRANIA_B), b""), zakoncz, wynik.rozmiar), "application/gzip", naglowki)
