"""Domena wydań: stan i kontrola przed wydaniem, podgląd i postęp zadań narzędzia wydań oraz akcje `release-prepare`, `release-run`, `release-rollback`
i `push-main` uruchamiane w osobnej jednostce systemd."""

from http import HTTPStatus

# Kody odmów tej domeny (`kod` wyjątków) → status HTTP; przepisane z `serwer.STATUSY_BLEDOW` (w fali 2 składa je `http/bledy.py`).
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "blad-wykonania": HTTPStatus.INTERNAL_SERVER_ERROR,
    "cel-niedozwolony": HTTPStatus.CONFLICT,
    "cel-zmienil-sie": HTTPStatus.CONFLICT,
    "zle-zadanie": HTTPStatus.BAD_REQUEST,
}
__all__ = ["akcje", "wydania"]
