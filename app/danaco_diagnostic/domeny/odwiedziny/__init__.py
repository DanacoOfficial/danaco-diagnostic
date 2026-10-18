"""Domena odwiedzin: zbieranie z dzienników Caddy, baza SQLite, klasyfikacja ruchu, geolokalizacja, Search Console i zapytania
(`/api/odwiedziny/*`, podpolecenie `odwiedziny`, katalog `data/odwiedziny/`)."""

from http import HTTPStatus

# Kody błędów tej domeny i ich statusy HTTP (odpis z `serwer.STATUSY_BLEDOW`). Moduły domeny zgłaszają wyłącznie kody wspólne programu
# (`nie-ma`, `dane-niepoprawne`, `zle-zadanie`, `serwer-nieznany`, `serwer-niedostepny`), więc własnych kodów nie ma.
KODY_BLEDOW: dict[str, HTTPStatus] = {}

__all__ = [
    "agenci", "baza", "dzienniki_caddy", "geolokalizacja", "hierarchia_domen", "klasyfikacja", "kraje", "mmdb", "search_console",
    "sieci_centrow_danych", "usluga", "weryfikacja_robotow", "zapytania", "zbieranie", "zrodla_ruchu",
]
