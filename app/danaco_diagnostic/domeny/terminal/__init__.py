"""Domena terminala: terminal w przeglądarce na PTY, konsole z modelu dostępów, wznawianie po utracie połączenia, sprzątanie jednostek."""

from http import HTTPStatus

# Kody błędów tej domeny ze statusami HTTP (wartości jak w tabeli statusów serwera HTTP; scalenie tabel domen i kontrola sumy w fali 2).
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "terminal-limit": HTTPStatus.TOO_MANY_REQUESTS,
    "terminal-nieznany": HTTPStatus.NOT_FOUND,
    "terminal-zamkniety": HTTPStatus.GONE,
    "terminal-zajety": HTTPStatus.CONFLICT,
    "terminal-niedostepny": HTTPStatus.SERVICE_UNAVAILABLE,
}

# Moduły domeny (bez importów tutaj — klienci importują moduł wprost).
__all__ = ["KODY_BLEDOW", "terminal"]
