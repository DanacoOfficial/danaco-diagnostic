"""Domena zarządzania serwerem: konta, zapora, Fail2ban, kontenery, witryny Caddy, dziennik systemowy, dyski, procesy, usługi, zadania, klucze SSH, dostęp, sesje Code CLI, tokeny GitHub."""

from http import HTTPStatus

# Kody `BladAkcji` rzucane przez moduły tej domeny (poza ogólnymi `zle-zadanie` i `blad-wykonania`, które zostają w warstwie HTTP),
# z wartościami przepisanymi z `serwer.STATUSY_BLEDOW`; od fali 2 scala je `http/bledy.py`. Bez importów modułów domeny (cykle).
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "cel-niedozwolony": HTTPStatus.CONFLICT,
    "cel-zmienil-sie": HTTPStatus.CONFLICT,
    "proces-zakonczony": HTTPStatus.CONFLICT,
    "token-niewazny": HTTPStatus.FORBIDDEN,
    "nie-ma": HTTPStatus.NOT_FOUND,
    "nie-katalog": HTTPStatus.CONFLICT,
    "sciezka-niepoprawna": HTTPStatus.BAD_REQUEST,
}

__all__ = [
    "KODY_BLEDOW",
    "dostep",
    "dostep_akcje",
    "dostep_wzorzec",
    "dyski_szczegoly",
    "dziennik_systemowy",
    "fail2ban",
    "klucze_ssh",
    "konta_bezpieczenstwo",
    "konta_serwera",
    "kontenery_akcje",
    "maszyny_akcje",
    "ochrona_adresow",
    "porty_dockera",
    "procesy_akcje",
    "procesy_lista",
    "serwer_akcje",
    "sesje_code_cli",
    "sesje_code_cli_przebieg",
    "tokeny_github",
    "uslugi_akcje",
    "witryny_caddy",
    "wyniki_maszyn",
    "zadania_akcje",
    "zadania_szczegoly",
    "zakonczenie_grup",
    "zapora",
]
