"""Trasy eksploratora plików (`/api/pliki/*`): lista, odczyt i zapis tekstu, kontrola składni, katalogi, zmiana nazwy, usuwanie, właściwości,
przenoszenie, kopiowanie, pakowanie, szukanie, historia ścieżki, pobieranie i wysyłanie plików. Zmiany trafiają do dziennika akcji
(`pomocnicze.zmiana_pliku`). Kosz, punkty kopii, uprawnienia i repozytorium konfiguracji mają własne moduły tras."""

from functools import partial

from ...domeny.pliki import historia_sciezki
from ...domeny.pliki.serwerow import LIMIT_OPERACJI_S
from ...rdzen.dziennik import dziennik
from ...wspolne import kontrola_skladni
from ..bledy import BladAkcji
from ..limity import (
    LIMIT_KOPIOWANIA_PLIKOW_S, LIMIT_PAKOWANIA_PLIKOW_S, LIMIT_ROZMIARU_KATALOGU_S, LIMIT_SUMY_PLIKU_S, LIMIT_SZUKANIA_S, LIMIT_WYSYLANIA_S, MAKS_TRESC_B,
    MAKS_TRESC_ZAPISU_B,
)
from ..rejestr_tras import Sesja, Tresc, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json
from .pomocnicze import przeslij_pobranie, serwer_z_tresci, zmiana_pliku

# Eksplorator: ważna sesja bez wyjątku dla narzędzi lokalnych, kontrola źródła strony, treść JSON do 16 KiB (zapis tekstu: do 11 MB).
ZWYKLA = {"sesja": Sesja.WYMAGANA, "zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_B, "zdarzenie": "pliki"}
ZAPIS = {**ZWYKLA, "maks_tresci_b": MAKS_TRESC_ZAPISU_B}
# Operacje na pojedynczym wpisie: (ścieżka, operacja na serwerze, limit czasu usługi, czy zmienia pliki i trafia do dziennika akcji).
OPERACJE_NA_WPISIE = (
    ("/api/pliki/wlasciwosci", "wlasciwosci-odczyt", LIMIT_OPERACJI_S, False),
    ("/api/pliki/wlasciwosci/rozmiar", "wlasciwosci-rozmiar", LIMIT_ROZMIARU_KATALOGU_S, False),
    ("/api/pliki/wlasciwosci/suma", "wlasciwosci-suma", LIMIT_SUMY_PLIKU_S, False),
    ("/api/pliki/przenies", "przenies", LIMIT_KOPIOWANIA_PLIKOW_S, True),
    ("/api/pliki/kopiuj", "kopiuj", LIMIT_KOPIOWANIA_PLIKOW_S, True),
    ("/api/pliki/spakuj", "spakuj", LIMIT_PAKOWANIA_PLIKOW_S, True),
)


def _sciezka_bezwzgledna(zadanie: dict) -> str:
    sciezka = zadanie.get("sciezka")
    if not isinstance(sciezka, str) or not sciezka.startswith("/"):
        raise BladAkcji("sciezka-niepoprawna", "Niepoprawna ścieżka.")
    return sciezka


@trasa("POST", "/api/pliki/lista", **ZWYKLA)
def _pliki_lista(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, **z.usluga.pliki.json(serwer_z_tresci(z), "lista", {"sciezka": z.json().get("sciezka")})})


@trasa("POST", "/api/pliki/tekst", **ZWYKLA)
def _pliki_tekst(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, **z.usluga.pliki.json(serwer_z_tresci(z), "tekst", {"sciezka": z.json().get("sciezka")})})


@trasa("POST", "/api/pliki/zapisz", **ZAPIS)
def _pliki_zapisz(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    tresc = zadanie.get("tresc")
    if not isinstance(tresc, str):
        raise BladAkcji("dane-niepoprawne", "Brak treści pliku.")
    parametry = {"sciezka": zadanie.get("sciezka"), "zmieniono_ns": zadanie.get("zmieniono_ns")}
    return odpowiedz_json({"ok": True, **zmiana_pliku(z, "zapisz", parametry, serwer, tresc.encode("utf-8"))})


@trasa("POST", "/api/pliki/sprawdz", **ZAPIS)
def _pliki_sprawdz(z: Zadanie) -> Odpowiedz:
    """Kontrola składni treści przed zapisem w edytorze plików (JSON, YAML, TOML, Python, bash, sh): sama analiza tekstu, bez zapisu i bez
    wykonania, więc liczy się tu, także dla pliku innego serwera (wynik zależy tylko od nazwy i treści)."""
    serwer_z_tresci(z)
    tresc, sciezka = z.json().get("tresc"), z.json().get("sciezka")
    if not isinstance(tresc, str) or not isinstance(sciezka, str):
        raise BladAkcji("dane-niepoprawne", "Brak ścieżki albo treści pliku.")
    return odpowiedz_json({"ok": True, "kontrola": kontrola_skladni.sprawdz(sciezka, tresc.encode("utf-8"))})


@trasa("POST", "/api/pliki/katalog", **ZWYKLA)
def _pliki_katalog(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, **zmiana_pliku(z, "katalog", {"sciezka": z.json().get("sciezka")}, serwer_z_tresci(z))})


@trasa("POST", "/api/pliki/nazwa", **ZWYKLA)
def _pliki_nazwa(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    return odpowiedz_json({"ok": True, **zmiana_pliku(z, "nazwa", {"sciezka": zadanie.get("sciezka"), "nowa": zadanie.get("nowa")}, serwer)})


@trasa("POST", "/api/pliki/usun", **ZWYKLA)
def _pliki_usun(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {"sciezka": zadanie.get("sciezka"), **({"trwale": True} if zadanie.get("trwale") is True else {})}
    return odpowiedz_json({"ok": True, **zmiana_pliku(z, "usun", parametry, serwer)})


def _pliki_wpis(z: Zadanie, operacja: str, czas_s: float, zmiana: bool = False) -> Odpowiedz:
    """Właściwości wpisu i operacje na nim: `sciezka` oraz (dla przeniesienia, kopiowania i pakowania) `katalog`, `nazwa`, `konflikt`;
    pakowanie przyjmuje też `nazwy` (kilka wpisów katalogu `sciezka` w jednym archiwum)."""
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {k: zadanie[k] for k in ("sciezka", "katalog", "nazwa", "konflikt", *(("nazwy",) if operacja == "spakuj" else ())) if k in zadanie}
    if zmiana:
        return odpowiedz_json({"ok": True, **zmiana_pliku(z, operacja, parametry, serwer, czas_s=czas_s)})
    return odpowiedz_json({"ok": True, **z.usluga.pliki.json(serwer, operacja, {"sciezka": zadanie.get("sciezka")}, czas_s=czas_s)})


for _sciezka, _operacja, _czas_s, _zmiana in OPERACJE_NA_WPISIE:
    trasa("POST", _sciezka, **ZWYKLA)(partial(_pliki_wpis, operacja=_operacja, czas_s=_czas_s, zmiana=_zmiana))


@trasa("POST", "/api/pliki/historia", **ZWYKLA)
def _pliki_historia(z: Zadanie) -> Odpowiedz:
    serwer, sciezka = serwer_z_tresci(z), _sciezka_bezwzgledna(z.json())
    akcje = dziennik.ostatnie_akcje(historia_sciezki.MAKS_PRZEGLADANYCH_WPISOW)
    return odpowiedz_json({"ok": True, "wpisy": historia_sciezki.wpisy_dla_sciezki(akcje, serwer, sciezka)})


@trasa("POST", "/api/pliki/pobierz", **ZWYKLA)
def _pliki_pobierz(z: Zadanie) -> Odpowiedz:
    serwer, sciezka = serwer_z_tresci(z), _sciezka_bezwzgledna(z.json())
    z.usluga.pliki.polecenie(serwer, "pobierz")  # nieznany serwer: odmowa od razu
    podglad = z.json().get("podglad") is True
    return odpowiedz_json({"ok": True, "token": z.usluga.pliki.token_pobrania(serwer, sciezka, z.zrodlo(), podglad)})


@trasa("POST", "/api/pliki/szukaj", **ZWYKLA)
def _pliki_szukaj(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    wynik = z.usluga.pliki.json(serwer, "szukaj", {"sciezka": zadanie.get("sciezka"), "wzor": zadanie.get("wzor")}, czas_s=LIMIT_SZUKANIA_S)
    return odpowiedz_json({"ok": True, **wynik})


@trasa("GET", "/api/pliki/plik")
def _pliki_plik(z: Zadanie) -> Odpowiedz:
    return przeslij_pobranie(z, z.usluga.pliki, "pliki-pobierz")


@trasa("POST", "/api/pliki/wyslij", sesja=Sesja.WYMAGANA, zrodlo_strony=True, tresc=Tresc.STRUMIEN)
def _pliki_wyslij(z: Zadanie) -> Odpowiedz:
    """Wysłanie pliku: surowa treść żądania, parametry w adresie (`serwer`, `katalog`, `nazwa`, `nadpisz`)."""
    dlugosc = z.dlugosc_tresci()
    if dlugosc is None:
        raise BladAkcji("zle-zadanie", "Brak długości przesyłanego pliku.")
    serwer, katalog, nazwa = z.parametr("serwer"), z.parametr("katalog"), z.parametr("nazwa")
    parametry = {"katalog": katalog, "nazwa": nazwa}
    try:
        # Treść płynie prosto do operacji na serwerze docelowym, bez buforowania w usłudze.
        wynik = z.usluga.pliki.wyslij(serwer, katalog, nazwa, dlugosc, z.parametr("nadpisz") == "1", z.strumien_tresci(), LIMIT_WYSYLANIA_S)
    except BladAkcji as blad:
        dziennik.akcja("ostrzezenie", akcja="pliki-wyslij", serwer=serwer, cel=parametry, zrodlo=z.zrodlo(),
                       wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
        raise
    dziennik.akcja("info", akcja="pliki-wyslij", serwer=serwer, cel=parametry, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="wykonanie")
    return odpowiedz_json({"ok": True, **wynik})
