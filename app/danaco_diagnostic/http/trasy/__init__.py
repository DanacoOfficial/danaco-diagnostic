"""Trasy API po domenach: import tego pakietu rejestruje wszystkie trasy w `rejestr_tras.TRASY`. To jedyne miejsce, które zna wszystkie moduły tras;
nowa domena dopisuje tu jeden moduł. Moduły tras piszą wyłącznie funkcje `(Zadanie) -> Odpowiedz` z deklaracją `@trasa(...)`."""

from ..rejestr_tras import TRASY, sciezka_istnieje, trasa_dla_dowodow, znajdz
from . import (
    akcje, asystent, danaco_too, dostepy, konfiguracja, konfiguracja_code_cli, kopie, kosz, maszyny, narzedzia, odwiedziny, pliki, podstawowe, poczta, profil,
    serwery, sesja, terminal, uprawnienia, zarzadzanie,
)

# Moduły tras w kolejności rejestracji (kolejność nie ma znaczenia dla działania; tablica `TRASY` w kontrakcie jest sortowana po ścieżce).
MODULY = (
    podstawowe, sesja, profil, akcje, serwery, zarzadzanie, maszyny, pliki, kosz, kopie, uprawnienia, terminal, konfiguracja, poczta, odwiedziny, asystent,
    konfiguracja_code_cli, narzedzia, dostepy, danaco_too,
)

__all__ = ["MODULY", "TRASY", "sciezka_istnieje", "trasa_dla_dowodow", "znajdz"]
