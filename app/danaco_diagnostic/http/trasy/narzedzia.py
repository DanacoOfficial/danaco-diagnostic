"""Trasy narzędzi w zakładce Danaco Config i ekranach narzędzi: wydania (`/api/releases/*`), Centrum zleceń (`/api/orders/*`), koszty (`/api/costs/*`)
i konta modelu (`/api/model-accounts`). Wszystkie odczyty wymagają sesji i jej nie przedłużają; kontrola przed wydaniem to jedyne żądanie POST."""

import base64
from functools import partial

from ...domeny.konta_modelu import konta
from ...domeny.koszty import koszty
from ...domeny.wydania import wydania
from ...domeny.zlecenia import zlecenia
from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json

# Funkcje odczytów mają nazwy od angielskich ścieżek API (`/api/releases/*`, `/api/orders/*`, `/api/costs/*`): `trasy-api.json` (kontrakt)
# wskazuje funkcję obsługi po nazwie, a ścieżki zostają bez zmian do czasu decyzji o polskich adresach API (D-04).
ODCZYT = {"sesja": Sesja.WYMAGANA_BEZ_PRZEDLUZENIA}
ODCZYTY_WYDAN = ("state", "preview", "screenshot", "progress")
ODCZYTY_ZLECEN = ("list", "details", "agents", "decisions", "trace")
ODCZYTY_KOSZTOW = ("accounts", "usage", "limits")


def _releases_odczyt(z: Zadanie, odczyt: str) -> Odpowiedz:
    """Odczyty ekranu Wydania (stan, podgląd, zrzut ekranu z testu, postęp zadania): wymagają sesji, ale jej nie przedłużają; projekt leży tylko na danaco-server."""
    parametry = z.parametry()
    korzen = wydania.projekt()
    try:
        if odczyt == "state":
            wynik = wydania.stan(korzen, z.usluga.ustawienia.katalog_danych)
        elif odczyt == "preview":
            wynik = wydania.podglad(korzen, parametry.get("version"))
        elif odczyt == "progress":
            wynik = wydania.postep(korzen, parametry.get("id", ""))
        else:
            nazwa = parametry.get("name", "")
            obraz = wydania.zrzut(korzen, parametry.get("version", ""), nazwa)
            wynik = {"nazwa": nazwa, "typ": "image/png", "dane": base64.b64encode(obraz).decode("ascii")}
    except wydania.BladWydania as blad:
        raise BladAkcji(blad.kod, blad.komunikat) from blad
    return odpowiedz_json({"ok": True, **wynik})


@trasa("POST", "/api/releases/check", sesja=Sesja.WYMAGANA, zrodlo_strony=True, maks_tresci_b=MAKS_TRESC_B, zdarzenie="releases-check", dowody=True)
def _releases_kontrola(z: Zadanie) -> Odpowiedz:
    """Kontrola przed wydaniem (nic nie zmienia poza zapisem jej wyniku w katalogu danych usługi)."""
    try:
        wynik = wydania.kontrola(wydania.projekt(), z.usluga.ustawienia.katalog_danych)
    except wydania.BladWydania as blad:
        dziennik.akcja("ostrzezenie", akcja="releases-check", zrodlo=z.zrodlo(), wynik="odmowa:" + blad.kod, zdarzenie="przygotuj", komunikat=blad.komunikat)
        raise BladAkcji(blad.kod, blad.komunikat) from blad
    dziennik.akcja("info", akcja="releases-check", zrodlo=z.zrodlo(), wynik="ok" if wynik["ok"] else "uwaga", zdarzenie="przygotuj")
    return odpowiedz_json({"ok": True, **wynik})


def _orders_odczyt(z: Zadanie, odczyt: str) -> Odpowiedz:
    """Odczyty Centrum zleceń (zespoły, agenci, sprawy, szczegóły zlecenia, ogon przebiegu): wymagają sesji, ale jej nie przedłużają; stan agentów jest lokalny dla serwera strony."""
    parametry = z.parametry()
    pamiec_podreczna = zlecenia.CACHE
    try:
        if odczyt == "list":
            wynik = zlecenia.lista(pamiec_podreczna, z.usluga.ustawienia.katalog_danych)
        elif odczyt == "agents":
            wynik = {"serwer": zlecenia.SERWER, "agenci": zlecenia.agenci(pamiec_podreczna)}
        elif odczyt == "decisions":
            wynik = {"serwer": zlecenia.SERWER, "sprawy": zlecenia.sprawy(pamiec_podreczna)}
        elif odczyt == "details":
            wynik = zlecenia.szczegoly(pamiec_podreczna, parametry.get("id", ""))
        else:
            wynik = zlecenia.slad(pamiec_podreczna, parametry.get("id", ""), parametry.get("nr"), parametry.get("since"))
    except zlecenia.BladZlecen as blad:
        raise BladAkcji(blad.kod, blad.komunikat) from blad
    wynik.setdefault("serwer", zlecenia.SERWER)
    return odpowiedz_json({"ok": True, **wynik})


def _costs_odczyt(z: Zadanie, odczyt: str) -> Odpowiedz:
    """Odczyty ekranu Koszty (konta modelu, zużycie, limity): wymagają sesji; agregacja kosztów leży w pliku wyniku procesu `danaco-diagnostic-costs`."""
    parametry = z.parametry()
    katalog_danych = z.usluga.ustawienia.katalog_danych
    try:
        if odczyt == "accounts":
            wynik = koszty.konta(katalog_danych)
        elif odczyt == "usage":
            wynik = koszty.zuzycie(katalog_danych, parametry.get("group", "session"), parametry.get("from"), parametry.get("to"))
        else:
            wynik = koszty.limity(katalog_danych, z.usluga.config.odczyt_limitow())
    except koszty.BladKosztow as blad:
        raise BladAkcji(blad.kod, blad.komunikat) from blad
    return odpowiedz_json({"ok": True, **wynik})


for _odczyt in ODCZYTY_WYDAN:
    trasa("GET", "/api/releases/" + _odczyt, dowody=True, **ODCZYT)(partial(_releases_odczyt, odczyt=_odczyt))
for _odczyt in ODCZYTY_ZLECEN:
    trasa("GET", "/api/orders/" + _odczyt, dowody=True, **ODCZYT)(partial(_orders_odczyt, odczyt=_odczyt))
for _odczyt in ODCZYTY_KOSZTOW:
    trasa("GET", "/api/costs/" + _odczyt, dowody=True, **ODCZYT)(partial(_costs_odczyt, odczyt=_odczyt))


@trasa("GET", "/api/model-accounts", **ODCZYT)
def _konta_modelu_odczyt(z: Zadanie) -> Odpowiedz:
    """Widok „Konta modelu”: stan, organizacje, maski kluczy dostępu (bez kluczy — pełny klucz daje tylko akcja z hasłem) i reguły przełączania kont."""
    return odpowiedz_json({"ok": True, **konta.wczytaj_konta(z.usluga.ustawienia)})
