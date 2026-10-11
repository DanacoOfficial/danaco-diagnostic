"""Akcje na konfiguracji Code CLI w zakładce Danaco Config: zapis zmiany miejsca, cofnięcie zmiany, publikacja i wdrożenie na drugim serwerze.

Zapis, cofnięcie i publikacja działają wyłącznie na serwerze naprawczym (jedno miejsce zapisu historii konfiguracji); drugi serwer dostaje
zmianę akcją `wdroz-konfiguracje-miejsca` po publikacji. Każda akcja przechodzi okno potwierdzenia (opis, ryzyko, możliwość cofnięcia) i wpis w
dzienniku napraw. Treść zmiany nie jest częścią akcji: akcja wskazuje propozycję przygotowaną wcześniej podglądem (`config_zapis`).
"""

from typing import Any

from . import config_zapis
from .config_git import blokada_zapisu
from .kontekst import Kontekst
from .opis_akcji import OpisAkcji
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

ZAPISZ = "zapisz-konfiguracje-miejsca"
COFNIJ = "cofnij-zmiane-konfiguracji"
OPUBLIKUJ = "opublikuj-konfiguracje"
WDROZ = "wdroz-konfiguracje-miejsca"
AKCJE = (ZAPISZ, COFNIJ, OPUBLIKUJ, WDROZ)
AKCJE_SERWERA_ZAPISU = (ZAPISZ, COFNIJ, OPUBLIKUJ)
MAKS_ZMIAN_W_OKNIE = 12
MAKS_DLUGOSC_WARTOSCI = 80


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == OPUBLIKUJ:
        if cel not in ({}, None):
            raise BladAkcji("zle-zadanie", "Ta akcja nie przyjmuje parametrów.")
        return {}
    if akcja == COFNIJ:
        if not isinstance(cel, dict) or set(cel) != {"commit"}:
            raise BladAkcji("zle-zadanie", "Zmianę do cofnięcia trzeba wskazać skrótem zatwierdzenia (commit).")
        return {"commit": cel["commit"] if isinstance(cel["commit"], str) else ""}
    wymagane = {"miejsce", "propozycja"} if akcja == ZAPISZ else {"miejsce"}
    if not isinstance(cel, dict) or set(cel) != wymagane:
        raise BladAkcji("zle-zadanie", "Żądanie musi wskazać miejsce" + (" i przygotowaną propozycję zmiany." if akcja == ZAPISZ else "."))
    config_zapis.rozbierz_miejsce(cel["miejsce"])
    if akcja == ZAPISZ:
        config_zapis.sprawdz_identyfikator_propozycji(cel["propozycja"])
    return dict(cel)


def _pokaz(wartosc: Any) -> str:
    if wartosc is None:
        return "(brak)"
    if isinstance(wartosc, bool):
        return "tak" if wartosc else "nie"
    tekst = ", ".join(str(w) for w in wartosc) if isinstance(wartosc, list) else str(wartosc)
    if not tekst:
        return "(pusto)"
    return tekst if len(tekst) <= MAKS_DLUGOSC_WARTOSCI else tekst[: MAKS_DLUGOSC_WARTOSCI - 1] + "…"


def _tylko_serwer_zapisu(ustawienia: Ustawienia, akcja: str) -> None:
    if not ustawienia.serwer_wydaje_polecenia:
        raise BladAkcji("cel-niedozwolony", f"Konfigurację zmienia się tylko na serwerze {ustawienia.serwer_akcji}, który prowadzi jej historię; drugi serwer pobiera zmiany akcją „wdroż”.")


def _zmiana_pola(roznica: dict[str, Any]) -> str:
    """Wiersz okna potwierdzenia „było → będzie”; zmiana poziomu pozycji (miejsce, polityka) jest w nim wymieniona, bo sama wartość może się nie zmieniać."""
    poziom_bylo, poziom_jest = roznica.get("poziom_bylo"), roznica.get("poziom_jest")
    ze_zmiana_poziomu = poziom_bylo is not None and poziom_jest is not None and poziom_bylo != poziom_jest
    return f"{_pokaz(roznica['bylo'])}{f' (poziom: {poziom_bylo})' if ze_zmiana_poziomu else ''} → {_pokaz(roznica['jest'])}{f' (poziom: {poziom_jest})' if ze_zmiana_poziomu else ''}"


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    serwer = ustawienia.serwer
    if akcja in AKCJE_SERWERA_ZAPISU:
        _tylko_serwer_zapisu(ustawienia, akcja)
    if akcja == ZAPISZ:
        propozycja = config_zapis.wczytaj_propozycje(ustawienia, cel["propozycja"])
        projekt, miejsce = config_zapis.rozbierz_miejsce(propozycja["miejsce"])
        if propozycja["miejsce"] != cel["miejsce"]:
            raise BladAkcji("zle-zadanie", "Propozycja dotyczy innego miejsca niż w żądaniu.")
        if config_zapis.wersja_miejsca(ustawienia, projekt, miejsce) != propozycja["baza"]:
            raise BladAkcji("cel-zmienil-sie", "Konfiguracja miejsca zmieniła się od przygotowania podglądu. Przygotuj podgląd ponownie.")
        zmiany = [(r["etykieta"], _zmiana_pola(r)) for r in propozycja["roznice_pol"][:MAKS_ZMIAN_W_OKNIE]]
        zmiany += [(f"Treść: {r['etykieta']}", f"{r['znaki_bylo']} → {r['znaki_jest']} znaków") for r in propozycja["roznice_tresci"]]
        ryzyko = config_zapis.ryzyko_zmiany(propozycja["roznice_pol"])
        return OpisAkcji(
            f"Zapisać zmianę konfiguracji miejsca {cel['miejsce']}?",
            ["Zmiana zostanie zatwierdzona w repozytorium konfiguracji (z autorem zmiany) i od razu złożona z próbą Code CLI; działa od następnego uruchomienia miejsca.",
             "Jeśli próba Code CLI się nie powiedzie, zmiana zostanie cofnięta, a poprzednia działająca konfiguracja zostaje.",
             "Drugi serwer dostaje zmianę po publikacji, osobnym krokiem „wdroż”."],
            ryzyko["poziom"], ryzyko["powod"], "tak", "Zakładka Danaco Config › Historia zmian: przycisk „Cofnij” przy tej zmianie.",
            [("Miejsce", cel["miejsce"]), ("Autor zmiany", config_zapis.ETYKIETY_AUTOROW[propozycja["autor"]]), *zmiany],
        )
    if akcja == COFNIJ:
        opis = config_zapis.opis_cofniecia(ustawienia, cel["commit"])
        usuwane = ", ".join(opis["usunie_pliki"])
        return OpisAkcji(
            f"Cofnąć zmianę {opis['commit']} w miejscu {opis['miejsce']}?",
            ["Pliki miejsca wrócą do stanu sprzed tej zmiany (późniejsze zmiany innych pól zostają), a konfiguracja zostanie złożona z próbą Code CLI.",
             *([f"Ta zmiana utworzyła plik {usuwane}, więc cofnięcie go usunie; jego treść zostaje w historii zmian."] if usuwane else []),
             "Cofnięcie jest nowym zatwierdzeniem w historii; samej zmiany nie usuwa z historii."],
            "srednie", "cofnięcie zmienia działanie miejsca od następnego uruchomienia.", "tak", "Zapisz konfigurację ponownie z żądanymi wartościami.",
            [("Miejsce", opis["miejsce"]), ("Cofana zmiana", f"{opis['commit']}: {opis['temat']}"), ("Pliki", ", ".join(p.rsplit("/", 1)[-1] for p in opis["pliki"])),
             *([("Plik do usunięcia", usuwane)] if usuwane else [])],
        )
    if akcja == OPUBLIKUJ:
        return OpisAkcji(
            f"Wypchnąć konfigurację z serwera {serwer} do repozytorium zdalnego?",
            ["Zatwierdzenia konfiguracji, które jeszcze nie trafiły do repozytorium zdalnego, zostaną wypchnięte; drugi serwer pobierze je akcją „wdroż”."],
            "niskie", "wypchnięcie tylko dodaje zatwierdzenia do repozytorium zdalnego (bez nadpisywania historii).", "nie",
            "Zatwierdzenia wypchniętego do repozytorium zdalnego nie da się wycofać z niego bez ingerencji; cofa się je nową zmianą.", [("Serwer", serwer)],
        )
    return OpisAkcji(
        f"Pobrać konfigurację i złożyć miejsce {cel['miejsce']} na serwerze {serwer}?",
        ["Serwer pobierze zatwierdzenia konfiguracji z repozytorium zdalnego (tylko dopisywanie, bez scalania) i złoży miejsce z próbą Code CLI.",
         "Jeśli złożenie się nie powiedzie, poprzednia działająca konfiguracja złożona zostaje."],
        "niskie", "pobranie dopisuje zatwierdzenia, a poprzednia konfiguracja złożona wraca przy błędzie próby.", "tak",
        "Cofnięcie zmiany w historii konfiguracji i ponowne wdrożenie.", [("Serwer", serwer), ("Miejsce", cel["miejsce"])],
    )


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    if akcja in AKCJE_SERWERA_ZAPISU:
        _tylko_serwer_zapisu(ustawienia, akcja)
    if akcja == ZAPISZ:
        return config_zapis.zapisz(k, ustawienia, cel)
    if akcja == COFNIJ:
        return config_zapis.cofnij(k, ustawienia, cel)
    if akcja == OPUBLIKUJ:
        with blokada_zapisu(ustawienia):
            return config_zapis.opublikuj_akcja(ustawienia)
    return config_zapis.wdroz(k, ustawienia, cel)
