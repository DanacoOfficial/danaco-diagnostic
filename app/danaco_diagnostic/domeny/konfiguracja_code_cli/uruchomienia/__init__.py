"""Uruchomienia Code CLI (podpakiet domeny Danaco Config): wychwytywanie i rozpoznawanie uruchomień Claude, dziennik uruchomień, zgodność z konfiguracją
miejsca, przeszukiwanie kodu projektów, raport miejsc jednego serwera i wersje Code CLI."""

from http import HTTPStatus

# Kody odmów akcji wersji Code CLI (`kod` wyjątków) → status HTTP; przepisane z `serwer.STATUSY_BLEDOW` (w fali 2 składa je `http/bledy.py`).
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "blad-wykonania": HTTPStatus.INTERNAL_SERVER_ERROR,
    "cel-niedozwolony": HTTPStatus.CONFLICT,
    "cel-zmienil-sie": HTTPStatus.CONFLICT,
    "zle-zadanie": HTTPStatus.BAD_REQUEST,
}
__all__ = ["dziennik_uruchomien", "kod", "przechwytywanie", "raport", "rozpoznanie", "wersje", "zgodnosc"]
