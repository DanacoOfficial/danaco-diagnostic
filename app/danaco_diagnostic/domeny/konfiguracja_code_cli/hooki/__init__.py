"""Hooki Code CLI (podpakiet domeny Danaco Config): edytor reguł hooków z próbami i wyłącznikiem awaryjnym, adapter programu reguł `hook_rules.py`,
akcje stanu wykonania oraz przegląd zainstalowanych hooków i ich wywołań."""

from http import HTTPStatus

# Kody odmów tej domeny (`kod` wyjątków) → status HTTP; przepisane z `serwer.STATUSY_BLEDOW` (w fali 2 składa je `http/bledy.py`).
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "blad-wykonania": HTTPStatus.INTERNAL_SERVER_ERROR,
    "cel-zmienil-sie": HTTPStatus.CONFLICT,
    "walidacja-nieudana": HTTPStatus.UNPROCESSABLE_ENTITY,
    "walidator-niedostepny": HTTPStatus.SERVICE_UNAVAILABLE,
    "zle-zadanie": HTTPStatus.BAD_REQUEST,
}
__all__ = ["adapter", "akcje", "reguly", "zainstalowane"]
