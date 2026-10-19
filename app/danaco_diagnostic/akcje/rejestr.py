"""Rejestr modułów akcji domen: jedno miejsce, które zna wszystkie akcje strony i składa z nich listy używane przez `Akcje`.

Moduł akcji (plik w `domeny/<domena>/`) spełnia protokół `ModulAkcji`: ma krotkę `AKCJE` z nazwami akcji, `waliduj_cel(akcja, cel)`,
`przygotuj(k, ustawienia, akcja, cel) -> OpisAkcji` i `wykonaj(k, ustawienia, akcja, cel) -> dict`. Może też ogłosić (wszystko opcjonalne):
`ODCZYTU` (akcje bez okna potwierdzenia i bez wpisu w dzienniku), `POJEDYNCZO` (jedna naraz), `LOKALNE` (hasło sprawdza tylko serwer strony,
więc akcja nie idzie kanałem podpisanym do innego serwera) i `wymaga_hasla(ustawienia, akcja, cel)` (ponowne hasło także w zalogowanej sesji).
Listy `AKCJE`, `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `WALIDATORY_CELU`, `SEKRETY` i `TYLKO_LOKALNIE` powstają z modułów w `REJESTR`;
pełną listę nazw akcji i przynależność do list specjalnych zamraża `testy/kontraktowe/kontrakt/akcje.json`.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, Protocol, runtime_checkable

from ..domeny.alarmy import wyciszenia_akcje
from ..domeny.aktualizacje import akcje as akcje_aktualizacji
from ..domeny.aktualizacje import wstrzymanie_pakietow
from ..domeny.dostepy import akcje as akcje_dostepow
from ..domeny.konfiguracja_code_cli import akcje as akcje_konfiguracji
from ..domeny.konfiguracja_code_cli import synchronizacja
from ..domeny.konfiguracja_code_cli.hooki import akcje as akcje_hookow
from ..domeny.konfiguracja_code_cli.uruchomienia import wersje as wersje_code_cli
from ..domeny.konta_modelu import akcje as akcje_kont_modelu
from ..domeny.serwery import polaczenia
from ..domeny.serwery.sasiedzi import Sasiedzi
from ..domeny.wydania import akcje as akcje_wydan
from ..domeny.zarzadzanie import (
    dostep_akcje, dyski_szczegoly, fail2ban, kontenery_akcje, konta_bezpieczenstwo, konta_serwera, maszyny_akcje, procesy_akcje, serwer_akcje,
    sesje_code_cli, uslugi_akcje, witryny_caddy, zadania_akcje, zapora,
)
from ..domeny.zarzadzanie.dostep import Dostep
from ..domeny.zlecenia import akcje as akcje_zlecen
from ..rdzen.kontekst import Kontekst
from ..rdzen.opis_akcji import OpisAkcji
from ..ustawienia import Ustawienia
from ..zbieracze.maszyny import StartyMaszyn
from .cele import cel_pusty


@runtime_checkable
class ModulAkcji(Protocol):
    """Moduł akcji domeny (protokół strukturalny: spełnia go moduł, nie klasa); sprawdza go `testy/test_rejestr_akcji.py`."""

    AKCJE: tuple[str, ...]

    def waliduj_cel(self, akcja: str, cel: Any) -> dict[str, Any]: ...

    def przygotuj(self, k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji: ...

    def wykonaj(self, k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]: ...


@dataclass
class Wspolpracownicy:
    """To, czego moduły akcji domen potrzebują od `Akcje` poza kontekstem: współdzielone obiekty i blokady jednej instancji `Akcje` oraz jej ustawienia
    (B.1 reguła 2: warstwa wyżej wstrzykuje zależność, domena jej nie importuje). Nowy komplet powstaje przy każdym kontekście akcji, więc zmiana
    `Akcje.dostep`, `Akcje.spij` czy `Akcje.sondy_polaczen` (testy robią to po utworzeniu) działa od następnej akcji."""

    dostep: Dostep
    sasiedzi: Sasiedzi
    starty_maszyn: StartyMaszyn
    sondy_polaczen: Callable[[], polaczenia.Sondy]
    spij: Callable[[float], None]
    sciezka_zrzutu_pamieci: str
    blokada_aktualizacji: threading.Lock
    w_toku: dict[str, threading.Lock]
    blokada_uslug: threading.Lock
    uslugi_w_toku: set[str]
    zapisz: Callable[..., None]
    nowy_kontekst: Callable[[], Kontekst]
    restartuj_usluge: Callable[[Kontekst, str], str]
    przywroc_klucze_zdalnie: Callable[[str], str]


@dataclass
class KontekstAkcji(Kontekst):
    """Zwykły `Kontekst` z kompletem `Wspolpracownicy`; moduły akcji czytają go jako `k.wspolpracownicy`."""

    wspolpracownicy: Wspolpracownicy | None = None


# Kolejność modułów wyznacza kolejność nazw w `AKCJE`.
REJESTR: tuple[ModulAkcji, ...] = (
    procesy_akcje, maszyny_akcje, serwer_akcje, dostep_akcje, akcje_aktualizacji, polaczenia, uslugi_akcje, zadania_akcje, konta_serwera, zapora,
    kontenery_akcje, witryny_caddy, sesje_code_cli, wstrzymanie_pakietow, dyski_szczegoly, wyciszenia_akcje, fail2ban, konta_bezpieczenstwo,
    akcje_konfiguracji, wersje_code_cli, akcje_wydan, akcje_zlecen, akcje_hookow, akcje_kont_modelu, synchronizacja, akcje_dostepow,
)
# Akcja, którą wykonuje sama `Akcje` (serwer do serwera po zmianie kosza na sąsiedzie), więc nie ma modułu w rejestrze.
AKCJE_WEWNETRZNE = ("odswiez-stan-kosza",)
# Akcje modułów, które nie ogłaszają jeszcze `POJEDYNCZO`/`SEKRETY` (moduły innych pakietów prac); właściciele dopiszą je u siebie, a ten wiersz zniknie.
POJEDYNCZO_BEZ_OGLOSZENIA = (witryny_caddy.PRZELADUJ,)
SEKRETY_BEZ_OGLOSZENIA: dict[str, Callable[[dict[str, Any], Any], str]] = {
    konta_bezpieczenstwo.USTAW_HASLO: konta_bezpieczenstwo.waliduj_sekret,
    akcje_kont_modelu.USTAW: akcje_kont_modelu.waliduj_sekret,
    akcje_kont_modelu.OAUTH_KONIEC: akcje_kont_modelu.waliduj_kod_logowania,
}


def _zbierz(rejestr: tuple[ModulAkcji, ...], atrybut: str) -> tuple[str, ...]:
    """Nazwy akcji z opcjonalnej krotki `atrybut` modułów rejestru, w kolejności modułów."""
    return tuple(akcja for modul in rejestr for akcja in getattr(modul, atrybut, ()))


def _po_akcjach(rejestr: tuple[ModulAkcji, ...]) -> dict[str, ModulAkcji]:
    wynik: dict[str, ModulAkcji] = {}
    for modul in rejestr:
        for akcja in modul.AKCJE:
            if akcja in wynik:
                raise RuntimeError(f"Akcja {akcja} jest w dwóch modułach rejestru: {wynik[akcja].__name__} i {modul.__name__}.")
            wynik[akcja] = modul
    return wynik


MODULY: dict[str, ModulAkcji] = _po_akcjach(REJESTR)
AKCJE = (*MODULY, *AKCJE_WEWNETRZNE)
AKCJE_ODCZYTU = (*_zbierz(REJESTR, "ODCZYTU"), *AKCJE_WEWNETRZNE)
AKCJE_JEDNOCZESNE_POJEDYNCZO = (*_zbierz(REJESTR, "POJEDYNCZO"), *POJEDYNCZO_BEZ_OGLOSZENIA)
SEKRETY: dict[str, Callable[[dict[str, Any], Any], str]] = dict(SEKRETY_BEZ_OGLOSZENIA)
# Akcje, których hasło sprawdza tylko serwer strony: nie przechodzą kanałem podpisanym do innego serwera Danaco (tam hasła nikt by nie sprawdził).
TYLKO_LOKALNIE = frozenset(_zbierz(REJESTR, "LOKALNE"))
WALIDATORY_CELU: dict[str, Callable[[Any], dict[str, Any]]] = {
    **{akcja: partial(modul.waliduj_cel, akcja) for akcja, modul in MODULY.items()}, **dict.fromkeys(AKCJE_WEWNETRZNE, cel_pusty),
}
WALIDATORY = WALIDATORY_CELU  # dawna nazwa z `akcje_zarzadzania.py`; czytają ją testy innych pakietów (do fali 3)


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    """Czy wykonanie akcji z tym celem wymaga ponownego hasła w zalogowanej sesji (moduł akcji może udostępniać `wymaga_hasla`; domyślnie nie)."""
    funkcja = getattr(MODULY.get(akcja), "wymaga_hasla", None)
    return bool(funkcja and funkcja(ustawienia, akcja, cel))


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    return MODULY[akcja].przygotuj(k, ustawienia, akcja, cel)


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    return MODULY[akcja].wykonaj(k, ustawienia, akcja, cel)
