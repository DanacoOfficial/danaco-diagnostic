"""Domena kosztów: zużycie kont modelu per sesja, agent, projekt, konto i dzień, limity z `limits.json` i alarmy 80 % / 100 % oraz edytor limitów
zbudowany ze schematu części A."""

from http import HTTPStatus

# Kody odmów tej domeny (`kod` wyjątków) → status HTTP; przepisane z `serwer.STATUSY_BLEDOW` (w fali 2 składa je `http/bledy.py`).
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "cel-niedozwolony": HTTPStatus.CONFLICT,
    "cel-zmienil-sie": HTTPStatus.CONFLICT,
    "zle-zadanie": HTTPStatus.BAD_REQUEST,
}
__all__ = ["koszty", "limity"]
