"""Domena zleceń: Centrum zleceń agentów (odczyt stanu programu zespołu agentów, kolejka zleceń z panelu), akcje sterowania agentami i nadzór
z alarmami budżetu i braku postępu."""

from http import HTTPStatus

# Kody odmów tej domeny (`kod` wyjątków) → status HTTP; przepisane z `serwer.STATUSY_BLEDOW` (w fali 2 składa je `http/bledy.py`).
# Kody spoza tabeli serwera (dziś dostają status 500; zadłużenie do rozstrzygnięcia w fali 2): nie-znaleziono, niedostepne.
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "blad-wykonania": HTTPStatus.INTERNAL_SERVER_ERROR,
    "cel-niedozwolony": HTTPStatus.CONFLICT,
    "cel-zmienil-sie": HTTPStatus.CONFLICT,
    "zle-zadanie": HTTPStatus.BAD_REQUEST,
}
__all__ = ["akcje", "nadzor", "zlecenia"]
