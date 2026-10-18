"""Domena repozytorium konfiguracji serwera (`/<serwer>/danaco-config`): podgląd, historia, zapis, usuwanie i cofanie plików z zatwierdzeniem
w git oraz wdrożenie i testy katalogów narzędziami tych katalogów. Operacje `konfig-*` wykonuje `danaco-diagnostic pliki konfig-<operacja> -`
na serwerze, na którym leży repozytorium; funkcje gita są w `git_repozytorium` (warstwa wspólna).

Moduły domeny nie są tu importowane (cykle importów); `KODY_BLEDOW` to kody odmów tej domeny ze statusami HTTP, scalane przez warstwę HTTP.
"""

from http import HTTPStatus

__all__ = ["KODY_BLEDOW", "operacje", "wdrozenie"]

# Kody zgłaszane przez operacje `konfig-*`: z `operacje` i `wdrozenie` oraz te, które `git_repozytorium` zgłasza wyłącznie w tych operacjach
# (`brak-zmian` zgłaszają też uprawnienia plików — ten sam status).
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "konfiguracja-niedostepna": HTTPStatus.SERVICE_UNAVAILABLE,
    "narzedzie-niedostepne": HTTPStatus.SERVICE_UNAVAILABLE,
    "operacja-git-w-toku": HTTPStatus.CONFLICT,
    "brak-zmian": HTTPStatus.BAD_REQUEST,
    "rewizja-niepoprawna": HTTPStatus.BAD_REQUEST,
    "rewizja-nieznana": HTTPStatus.NOT_FOUND,
    "git-blad": HTTPStatus.INTERNAL_SERVER_ERROR,
    "galaz-odlaczona": HTTPStatus.CONFLICT,
    "robocze-zmiany": HTTPStatus.CONFLICT,
    "konflikt-cofniecia": HTTPStatus.CONFLICT,
    "cofniecie-niemozliwe": HTTPStatus.CONFLICT,
    "przywrocenie-nieudane": HTTPStatus.INTERNAL_SERVER_ERROR,
}
