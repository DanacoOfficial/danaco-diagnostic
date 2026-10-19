"""Łańcuch wykonawców operacji eksploratora plików: to, co składa podpolecenie `danaco-diagnostic pliki <operacja> -` (warstwa 4, domena plików).

Każdy moduł domeny obsługuje swoje operacje, a pozostałe przekazuje wykonawcy z poprzedniego kroku: najgłębiej operacje kosza, potem uprawnienia, właściwości
(wraz z przenoszeniem, kopiowaniem i pakowaniem), punkty przywracania i katalog startowy terminala; na wierzchu operacje innych domen, które polecenie dokłada jako
opakowania (np. repozytorium konfiguracji — domena plików nie importuje innych domen, więc dostaje je z góry). Łańcuch nie zna ani HTTP, ani usługi."""

from collections.abc import Callable, Sequence
from functools import partial
from typing import Any

from ...ustawienia import Ustawienia
from ...wspolne.zasady_kosza import ZasadyKosza
from . import eksplorator, katalog_terminala, kosz_operacje, kosz_wpisy, punkty_kopii, uprawnienia, wlasciwosci

Wykonawca = Callable[..., dict[str, Any] | None]
# Funkcja opakowująca wykonawcę z poprzedniego kroku (jak `uprawnienia.wykonawca` z już wybranymi zasadami).
Opakowanie = Callable[[Wykonawca], Wykonawca]

# Operacje obsługiwane przez ten łańcuch, w kolejności z pomocy podpolecenia `pliki`; operacje opakowań dokładane z góry dopisuje polecenie.
OPERACJE = (
    "lista", "tekst", "zapisz", "katalog", "nazwa", "usun", "pobierz", "wyslij", "szukaj", "kosz-lista", "kosz-rozmiar", "kosz-przywroc", "kosz-usun",
    "kosz-oproznij", *uprawnienia.OPERACJE, *wlasciwosci.OPERACJE, *punkty_kopii.OPERACJE, katalog_terminala.OPERACJA,
)


def zbuduj(ustawienia: Ustawienia, opakowania: Sequence[Opakowanie] = ()) -> tuple[ZasadyKosza, Wykonawca]:
    """Zasady kosza tego serwera i wykonawca operacji: łańcuch domeny, a na nim po kolei podane `opakowania`.

    Tożsamości koszy (`zasady`) potrzebne są każdej operacji, która może usunąć wpis (także zamianie przy przenoszeniu, kopiowaniu, pakowaniu i przywracaniu):
    bez nich usunięcie przez próbkę nie sprawdzi, że wpis trafił do kosza."""
    zasady = kosz_wpisy.zasady_serwera(ustawienia.rm_kosz, ustawienia.kosz)
    wykonawca: Wykonawca = partial(kosz_operacje.wykonaj, glowny_kosz=ustawienia.kosz)
    wykonawca = uprawnienia.wykonawca(wykonawca, uprawnienia.Zasady.z_ustawien(ustawienia))
    wykonawca = wlasciwosci.wykonawca(wykonawca, ustawienia.kosz)
    wykonawca = punkty_kopii.wykonawca(wykonawca, ustawienia)
    wykonawca = katalog_terminala.wykonawca(wykonawca, ustawienia.kosz)
    for opakowanie in opakowania:
        wykonawca = opakowanie(wykonawca)
    return zasady, wykonawca


def wykonaj(ustawienia: Ustawienia, operacja: str, parametry_json: str, opakowania: Sequence[Opakowanie] = ()) -> int:
    """Jedna operacja eksploratora z parametrami JSON (`parametry_json`) i danymi na standardowym wejściu; zwraca kod wyjścia polecenia."""
    zasady, wykonawca = zbuduj(ustawienia, opakowania)
    return eksplorator.main(operacja, parametry_json, zasady, wykonawca)
