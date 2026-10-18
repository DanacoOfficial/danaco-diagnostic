"""Domena stron: sprawdzanie stron i usług firmy z zewnątrz (cele z Caddy i MX, sondy HTTPS i poczty, historia dostępności, alarmy,
„Sprawdź teraz”); trasy `/api/strony/szczegoly*`, odczyt `strona-sprawdzenie`, katalog `data/strony/`."""

from http import HTTPStatus

# Kody błędów tej domeny i ich statusy HTTP (odpis z `serwer.STATUSY_BLEDOW`). Moduły domeny zgłaszają wyłącznie kody wspólne programu
# (`blad-wykonania`, `cel-niedozwolony`, `zle-zadanie`, `nie-ma`), więc własnych kodów nie ma.
KODY_BLEDOW: dict[str, HTTPStatus] = {}

__all__ = ["cele", "historia", "monitor", "na_zadanie", "sondy"]
