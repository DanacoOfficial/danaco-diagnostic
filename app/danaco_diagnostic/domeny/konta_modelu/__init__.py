"""Domena kont modelu: konta Danaco Official, maski ich kluczy dostępu i reguły przełączania, akcje odsłonięcia, zapisu i pomiaru oraz logowanie OAuth
po nowy klucz; zapis i rozesłanie wykonuje pomocnik roota."""

from http import HTTPStatus

# Kody odmów tej domeny (`kod` wyjątków) → status HTTP; przepisane z `serwer.STATUSY_BLEDOW` (w fali 2 składa je `http/bledy.py`).
# Kody spoza tabeli serwera (dziś dostają status 500; zadłużenie do rozstrzygnięcia w fali 2): przebieg-wygasl, zbyt-wiele.
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "blad-wykonania": HTTPStatus.INTERNAL_SERVER_ERROR,
    "cel-niedozwolony": HTTPStatus.CONFLICT,
    "cel-zmienil-sie": HTTPStatus.CONFLICT,
    "zle-zadanie": HTTPStatus.BAD_REQUEST,
}
__all__ = ["akcje", "konta", "oauth"]
