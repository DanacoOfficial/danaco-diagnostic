"""Domena dostępów (ekran „Dostępy”): model z danaco-config, skutki zmiany w plikach konfiguracji, klucze SSH na serwerach źródłowych,
akcje zapisu, wdrożenia i zastosowania oraz kontrola dostępu do komputera właściciela."""

from http import HTTPStatus

# Kody odmów tej domeny (`BladAkcji.kod`) → status HTTP; dziś przepisane z `serwer.STATUSY_BLEDOW`, w fali 2 składa je `http/bledy.py`.
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "dostepy-niedostepne": HTTPStatus.SERVICE_UNAVAILABLE,
}
__all__ = ["akcje", "klucze", "model", "skutki"]
