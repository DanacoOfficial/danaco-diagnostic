"""Trasy punktów przywracania kopii (`/api/kopie/punkt/*`): stan, montowanie i odmontowanie punktu, podgląd i wykonanie przywrócenia plików,
porównanie. Montowanie i odmontowanie oraz przywrócenie trafiają do dziennika akcji."""

from functools import partial

from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import LIMIT_KOPIOWANIA_PLIKOW_S, LIMIT_MONTOWANIA_PUNKTU_S, LIMIT_ODCZYTU_PUNKTU_S, MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json
from .pomocnicze import serwer_z_tresci, zmiana_pliku

ZWYKLA = {"sesja": Sesja.WYMAGANA, "zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_B, "zdarzenie": "kopie"}
# Odczyty: (ścieżka, operacja na serwerze).
ODCZYTY = (
    ("/api/kopie/punkt/stan", "punkt-stan"),
    ("/api/kopie/punkt/przywroc/podglad", "punkt-przywroc-podglad"),
    ("/api/kopie/punkt/porownaj", "punkt-porownaj"),
)
# Zmiany punktu: (ścieżka, operacja na serwerze, limit czasu usługi).
ZMIANY = (
    ("/api/kopie/punkt/montuj", "punkt-montuj", LIMIT_MONTOWANIA_PUNKTU_S),
    ("/api/kopie/punkt/odmontuj", "punkt-odmontuj", LIMIT_ODCZYTU_PUNKTU_S),
)


def _punkt_odczyt(z: Zadanie, operacja: str) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {k: zadanie[k] for k in ("sciezka", "katalog", "nazwa", "cel") if k in zadanie}
    return odpowiedz_json({"ok": True, **z.usluga.pliki.json(serwer, operacja, parametry, czas_s=LIMIT_ODCZYTU_PUNKTU_S)})


def _punkt_zmiana(z: Zadanie, operacja: str, czas_s: float) -> Odpowiedz:
    """Montowanie i odmontowanie punktu kopii: wynik albo odmowa trafia do dziennika akcji."""
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {k: zadanie[k] for k in ("id",) if k in zadanie}
    akcja = "kopie-" + operacja
    try:
        wynik = z.usluga.pliki.json(serwer, operacja, parametry, czas_s=czas_s)
    except BladAkcji as blad:
        dziennik.akcja("ostrzezenie", akcja=akcja, serwer=serwer, cel={"punkt": parametry.get("id")}, zrodlo=z.zrodlo(), wynik="blad:" + blad.kod,
                       zdarzenie="wykonanie", komunikat=blad.komunikat)
        raise
    punkt = wynik.get("zamontowany") or {}
    dziennik.akcja("info", akcja=akcja, serwer=serwer, cel={"punkt": parametry.get("id") or wynik.get("punkt"), "utworzono": punkt.get("utworzono") or wynik.get("utworzono"),
                                                              "czas_s": wynik.get("czas_montowania_s")}, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="wykonanie")
    return odpowiedz_json({"ok": True, **wynik})


for _sciezka, _operacja in ODCZYTY:
    trasa("POST", _sciezka, **ZWYKLA)(partial(_punkt_odczyt, operacja=_operacja))
for _sciezka, _operacja, _czas_s in ZMIANY:
    trasa("POST", _sciezka, **ZWYKLA)(partial(_punkt_zmiana, operacja=_operacja, czas_s=_czas_s))


@trasa("POST", "/api/kopie/punkt/przywroc", **ZWYKLA)
def _punkt_przywroc(z: Zadanie) -> Odpowiedz:
    zadanie, serwer = z.json(), serwer_z_tresci(z)
    parametry = {k: zadanie[k] for k in ("sciezka", "katalog", "nazwa", "konflikt") if k in zadanie}
    return odpowiedz_json({"ok": True, **zmiana_pliku(z, "punkt-przywroc", parametry, serwer, czas_s=LIMIT_KOPIOWANIA_PLIKOW_S)})
