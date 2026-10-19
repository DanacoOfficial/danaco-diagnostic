"""Trasy repozytorium konfiguracji serwera (`/api/konfiguracja/*`, repozytorium `/<serwer>/danaco-config`): podgląd, historia, różnice, kontrola, zapis,
usunięcie, cofnięcie, wdrożenie i testy. Zmiany trafiają do dziennika akcji jako zapis pliku (`rodzaj` w celu: zapis, usuniecie, cofniecie, wdrozenie, testy)."""

from functools import partial
from typing import Any

from ...domeny.repozytorium_konfiguracji import wdrozenie
from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import LIMIT_DODATKOWY_KONFIGURACJI_S, LIMIT_KONFIGURACJI_S, MAKS_NAZW_W_DZIENNIKU, MAKS_TRESC_B, MAKS_TRESC_ZAPISU_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json
from .pomocnicze import serwer_z_tresci

# Odczyty: operacja na serwerze (`konfig-<operacja>`) i pola żądania, które do niej trafiają.
POLA_ODCZYTU = {
    "stan": (), "pliki": ("rewizja", "prefiks"), "plik": ("sciezka", "rewizja"), "historia": ("sciezka", "limit", "pomin"), "zmiana": ("rewizja",),
    "roznica": ("sciezka", "od", "do", "od_sciezka", "do_sciezka", "kontekst"),
}
POLA_ZAPISU = ("sciezka", "komunikat", "zmieniono_ns", "testy", "wdroz", "potwierdzam", "pomin_kontrole")
POLA_USUNIECIA = ("sciezka", "komunikat", "zmieniono_ns", "potwierdzam")
POLA_COFNIECIA = ("rewizja", "komunikat", "testy", "wdroz", "potwierdzam")
POLA_WDROZENIA = ("katalog", "tryb", "obszary")
# Jak eksplorator plików: ważna sesja bez wyjątku dla narzędzi lokalnych, kontrola źródła strony, treść JSON do 16 KiB (kontrola i zapis: do 11 MB).
ZWYKLA = {"sesja": Sesja.WYMAGANA, "zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_B, "zdarzenie": "pliki"}
ZAPIS = {**ZWYKLA, "maks_tresci_b": MAKS_TRESC_ZAPISU_B}


def _konfiguracja_odczyt(z: Zadanie, operacja: str) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {k: zadanie[k] for k in POLA_ODCZYTU[operacja] if k in zadanie}
    return odpowiedz_json({"ok": True, **z.usluga.pliki.json(serwer, "konfig-" + operacja, parametry, czas_s=LIMIT_KONFIGURACJI_S)})


for _operacja in POLA_ODCZYTU:
    trasa("POST", "/api/konfiguracja/" + _operacja, **ZWYKLA)(partial(_konfiguracja_odczyt, operacja=_operacja))


@trasa("POST", "/api/konfiguracja/sprawdz", **ZAPIS)
def _konfiguracja_sprawdz(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    tresc = zadanie.get("tresc")
    if not isinstance(tresc, str):
        raise BladAkcji("dane-niepoprawne", "Brak treści pliku.")
    wynik = z.usluga.pliki.json(serwer, "konfig-sprawdz", {"sciezka": zadanie.get("sciezka")}, tresc.encode("utf-8"), czas_s=LIMIT_KONFIGURACJI_S)
    return odpowiedz_json({"ok": True, **wynik})


def _konfiguracja_czas(zadanie: dict[str, Any], z_wdrozeniem: bool = False) -> float:
    czas = LIMIT_KONFIGURACJI_S
    if zadanie.get("testy"):
        czas += wdrozenie.LIMIT_TESTOW_S + LIMIT_DODATKOWY_KONFIGURACJI_S
    if zadanie.get("wdroz") is True or z_wdrozeniem:
        czas += wdrozenie.LIMIT_WDROZENIA_S + LIMIT_DODATKOWY_KONFIGURACJI_S
    return czas


def _konfiguracja_zmiana(z: Zadanie, operacja: str, rodzaj: str, cel: dict[str, Any], parametry: dict[str, Any], serwer: str, czas_s: float,
                         wejscie: bytes | None = None) -> dict[str, Any]:
    """Zmiana w repozytorium konfiguracji: wynik albo odmowa trafia do dziennika akcji jako zapis pliku (`rodzaj` w celu: zapis,
    cofniecie, wdrozenie). Wynik wymagający decyzji (`wymaga-potwierdzenia`) niczego nie zmienia, więc nie jest zapisywany."""
    cel = {**cel, "repozytorium": "danaco-config", "rodzaj": rodzaj}
    try:
        wynik = z.usluga.pliki.json(serwer, "konfig-" + operacja, parametry, wejscie, czas_s=czas_s)
    except BladAkcji as blad:
        dziennik.akcja("ostrzezenie", akcja="pliki-zapisz", serwer=serwer, cel=cel, zrodlo=z.zrodlo(), wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
        raise
    status = wynik.get("status")
    if status == "wymaga-potwierdzenia":
        return wynik
    wdrozone = [{"katalog": w.get("katalog"), "kod": w.get("kod"), "ok": w.get("ok")} for w in wynik.get("wdrozenie") or [] if isinstance(w, dict)]
    if operacja == "wdroz":
        wdrozone = [{"katalog": wynik.get("katalog"), "kod": wynik.get("kod"), "ok": wynik.get("ok")}]
        cel["tryb"] = wynik.get("tryb")
    for pole in ("rewizja", "cofnieta"):
        if isinstance(wynik.get(pole), str):
            cel[pole] = wynik[pole]
    if isinstance(wynik.get("sciezka_bezwzgledna"), str):
        cel["sciezka"] = wynik["sciezka_bezwzgledna"]
    if wdrozone:
        cel["wdrozenie"] = wdrozone
    if operacja == "testy" and isinstance(wynik.get("nazwy"), list):
        cel["testy"] = wynik["nazwy"][:MAKS_NAZW_W_DZIENNIKU]
    udane = wynik.get("zapisano") is True or (operacja in ("wdroz", "testy") and wynik.get("ok") is True)
    if operacja == "usun":
        cel["w_koszu"] = wynik.get("w_koszu") is True
    if udane and all(w.get("ok") is not False for w in wdrozone):
        dziennik.akcja("info", akcja="pliki-zapisz", serwer=serwer, cel=cel, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="wykonanie")
    else:
        powod = status if isinstance(status, str) and status != "zapisano" else "testy-nieudane" if operacja == "testy" else "wdrozenie-nieudane"
        dziennik.akcja("ostrzezenie", akcja="pliki-zapisz", serwer=serwer, cel=cel, zrodlo=z.zrodlo(), wynik="blad:" + powod, zdarzenie="wykonanie")
    return wynik


@trasa("POST", "/api/konfiguracja/zapisz", **ZAPIS)
def _konfiguracja_zapisz(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    tresc = zadanie.get("tresc")
    if not isinstance(tresc, str):
        raise BladAkcji("dane-niepoprawne", "Brak treści pliku.")
    parametry = {k: zadanie[k] for k in POLA_ZAPISU if k in zadanie}
    cel = {"sciezka": parametry.get("sciezka"), "komunikat": str(parametry.get("komunikat"))[:200]}
    wynik = _konfiguracja_zmiana(z, "zapisz", "zapis", cel, parametry, serwer, _konfiguracja_czas(zadanie), tresc.encode("utf-8"))
    return odpowiedz_json({"ok": True, **wynik})


@trasa("POST", "/api/konfiguracja/usun", **ZWYKLA)
def _konfiguracja_usun(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {k: zadanie[k] for k in POLA_USUNIECIA if k in zadanie}
    cel = {"sciezka": parametry.get("sciezka"), "komunikat": str(parametry.get("komunikat"))[:200]}
    return odpowiedz_json({"ok": True, **_konfiguracja_zmiana(z, "usun", "usuniecie", cel, parametry, serwer, LIMIT_KONFIGURACJI_S)})


@trasa("POST", "/api/konfiguracja/cofnij", **ZWYKLA)
def _konfiguracja_cofnij(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {k: zadanie[k] for k in POLA_COFNIECIA if k in zadanie}
    cel = {"cofnieta": parametry.get("rewizja")}
    return odpowiedz_json({"ok": True, **_konfiguracja_zmiana(z, "cofnij", "cofniecie", cel, parametry, serwer, _konfiguracja_czas(zadanie))})


@trasa("POST", "/api/konfiguracja/wdroz", **ZWYKLA)
def _konfiguracja_wdroz(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {k: zadanie[k] for k in POLA_WDROZENIA if k in zadanie}
    if parametry.get("tryb") == "sprawdz":
        return odpowiedz_json({"ok": True, **z.usluga.pliki.json(serwer, "konfig-wdroz", parametry, czas_s=_konfiguracja_czas(zadanie, True))})
    wynik = _konfiguracja_zmiana(z, "wdroz", "wdrozenie", {"sciezka": parametry.get("katalog")}, parametry, serwer, _konfiguracja_czas(zadanie, True))
    return odpowiedz_json({"ok": True, **wynik})


@trasa("POST", "/api/konfiguracja/testy", **ZWYKLA)
def _konfiguracja_testy(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {"katalog": zadanie.get("katalog"), **({"nazwy": zadanie["nazwy"]} if "nazwy" in zadanie else {})}
    czas = wdrozenie.LIMIT_TESTOW_S + LIMIT_KONFIGURACJI_S
    return odpowiedz_json({"ok": True, **_konfiguracja_zmiana(z, "testy", "testy", {"sciezka": parametry["katalog"]}, parametry, serwer, czas)})
