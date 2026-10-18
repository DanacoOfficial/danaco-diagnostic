"""Domena Danaco Too: stan rdzenia i usług, wydania klientów, kolejka kont modelu, urządzenia, dziennik i akcje przez API rdzenia; funkcja `trasy()`
zostaje tu do czasu przeniesienia tras do warstwy HTTP."""

from http import HTTPStatus

# Kody odmów tej domeny (`kod` wyjątków) → status HTTP; przepisane z `serwer.STATUSY_BLEDOW` (w fali 2 składa je `http/bledy.py`).
# Kody spoza tabeli serwera (dziś dostają status 500; zadłużenie do rozstrzygnięcia w fali 2): kod-niepoprawny, niepolaczony, pomiar-nieudany, pusta-wiadomosc, rdzen-niedostepny, za-dluga-wiadomosc.
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "akcja-nieznana": HTTPStatus.BAD_REQUEST,
}
__all__ = ["danaco_too"]
