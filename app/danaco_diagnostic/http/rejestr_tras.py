"""Rejestr tras API: jedna tablica `TRASY` zamiast rozproszonych wywołań w treści metod. Trasa deklaruje, czego wymaga (sesja, kontrola
źródła strony, rodzaj i limit treści, dostęp konta próbnego, adresy sąsiadów), a `Obsluga` stosuje te deklaracje przed wywołaniem funkcji
trasy; opisu wymagań nie ma więc w jej treści.

Funkcje tras rejestrują się przy imporcie modułów z `http/trasy/` dekoratorem `trasa(...)`; pełną tablicę daje import pakietu `http.trasy`
(on jedyny zna wszystkie moduły tras). Druga rejestracja tej samej pary (metoda, ścieżka) to błąd importu. Zamrożony odpis tablicy to
`testy/kontraktowe/kontrakt/trasy-api.json` (`narzedzia/kontrakt/trasy_api.py` generuje go z tego rejestru)."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from functools import partial
from typing import Any

from .zadanie import Odpowiedz, Zadanie

FunkcjaTrasy = Callable[[Zadanie], Odpowiedz]
METODY = ("GET", "POST")


class Sesja(StrEnum):
    """Wymaganie wobec sesji logowania; nazwy są kontraktem (`trasy-api.json`)."""

    BRAK = "BRAK"  # sesji nie sprawdza się (logowanie, pliki jawne, linki jednorazowe, trasy między serwerami)
    WYMAGANA = "WYMAGANA"  # ważna sesja; żądanie przedłuża jej ważność
    WYMAGANA_BEZ_PRZEDLUZENIA = "WYMAGANA_BEZ_PRZEDLUZENIA"  # ważna sesja; sam odczyt, ważności nie przedłuża
    ZALOGOWANY_OPCJONALNIE = "ZALOGOWANY_OPCJONALNIE"  # ważna sesja albo narzędzie lokalne (127.0.0.1 bez Origin i sesji); przedłuża
    ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA = "ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA"  # j.w., ale nie przedłuża

    @property
    def sprawdza(self) -> bool:
        return self is not Sesja.BRAK

    @property
    def przedluza(self) -> bool:
        return self in (Sesja.WYMAGANA, Sesja.ZALOGOWANY_OPCJONALNIE)

    @property
    def opcjonalna(self) -> bool:
        return self in (Sesja.ZALOGOWANY_OPCJONALNIE, Sesja.ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA)


class Tresc(StrEnum):
    """Rodzaj treści żądania; nazwy są kontraktem (`trasy-api.json`)."""

    BRAK = "brak"  # treść nie jest czytana
    JSON = "json"  # `Obsluga` czyta i parsuje obiekt JSON przed wywołaniem trasy (limit `maks_tresci_b`)
    SUROWA = "surowa"  # bajty czyta sama trasa, w granicach `maks_tresci_b`
    STRUMIEN = "strumien"  # treść płynie dalej bez buforowania w usłudze (bez limitu)


@dataclass(frozen=True)
class Trasa:
    metoda: str
    sciezka: str
    obsluga: FunkcjaTrasy
    sesja: Sesja = Sesja.BRAK
    zrodlo_strony: bool = False  # POST ze strony przechodzi kontrolę nagłówka Origin
    tresc: Tresc = Tresc.BRAK
    maks_tresci_b: int | None = None
    dowody: bool = False  # konto próbne (rola „dowody”) może wywołać trasę
    tylko_z_sasiada: bool = False  # tylko z adresów sąsiadów (innych serwerów Danaco), nigdy przez Caddy
    odmowa_sasiada: str = ""  # komunikat odmowy dla trasy tylko dla sąsiadów
    zdarzenie: str | None = None  # nazwa zdarzenia w dzienniku akcji dla odmów źródła i treści; None — odmowy nie są zapisywane

    @property
    def nazwa_obslugi(self) -> str:
        """Nazwa funkcji trasy (dla tras zarejestrowanych przez `partial` — funkcji bazowej)."""
        funkcja: Any = self.obsluga
        while isinstance(funkcja, partial):
            funkcja = funkcja.func
        return str(funkcja.__name__)


TRASY: list[Trasa] = []
_INDEKS: dict[tuple[str, str], Trasa] = {}
_SCIEZKI: set[str] = set()


def trasa(metoda: str, sciezka: str, *, sesja: Sesja = Sesja.BRAK, zrodlo_strony: bool = False, tresc: Tresc | None = None,
          maks_tresci_b: int | None = None, dowody: bool = False, tylko_z_sasiada: bool = False, odmowa_sasiada: str = "",
          zdarzenie: str | None = None) -> Callable[[FunkcjaTrasy], FunkcjaTrasy]:
    """Dekorator rejestrujący funkcję trasy (także `partial` ze stałymi argumentami) przy imporcie modułu.

    Rodzaj treści wynika z `maks_tresci_b`, gdy nie podano go jawnie: z limitem trasa czyta obiekt JSON, bez limitu treść nie jest czytana."""
    rodzaj = tresc if tresc is not None else (Tresc.JSON if maks_tresci_b is not None else Tresc.BRAK)
    if metoda not in METODY or not sciezka.startswith("/"):
        raise ValueError(f"Niepoprawna trasa: {metoda} {sciezka}")
    if (rodzaj in (Tresc.JSON, Tresc.SUROWA)) != (maks_tresci_b is not None):
        raise ValueError(f"Trasa {metoda} {sciezka}: limit treści ma tylko treść JSON albo surowa")
    if tylko_z_sasiada != bool(odmowa_sasiada):
        raise ValueError(f"Trasa {metoda} {sciezka}: trasa tylko dla sąsiadów wymaga komunikatu odmowy (i odwrotnie)")

    def rejestruj(funkcja: FunkcjaTrasy) -> FunkcjaTrasy:
        if (metoda, sciezka) in _INDEKS:
            raise ValueError(f"Trasa {metoda} {sciezka} jest już zarejestrowana")
        wpis = Trasa(metoda, sciezka, funkcja, sesja, zrodlo_strony, rodzaj, maks_tresci_b, dowody, tylko_z_sasiada, odmowa_sasiada, zdarzenie)
        TRASY.append(wpis)
        _INDEKS[(metoda, sciezka)] = wpis
        _SCIEZKI.add(sciezka)
        return funkcja

    return rejestruj


def znajdz(metoda: str, sciezka: str) -> Trasa | None:
    return _INDEKS.get((metoda, sciezka))


def sciezka_istnieje(sciezka: str) -> bool:
    """Czy jakakolwiek metoda obsługuje tę ścieżkę (odróżnia „zła metoda” od „nie ma takiej strony”)."""
    return sciezka in _SCIEZKI


def trasa_dla_dowodow(metoda: str, sciezka: str) -> bool:
    """Czy konto próbne (rola „dowody”) może wywołać trasę; trasa spoza rejestru jest dla niego zamknięta."""
    wpis = _INDEKS.get((metoda, sciezka))
    return wpis is not None and wpis.dowody
