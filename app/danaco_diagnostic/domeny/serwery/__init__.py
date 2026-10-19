"""Domena serwerów Danaco: sąsiedzi (stan przez sieć prywatną i SSH, polecenia podpisane), dodawanie i usuwanie serwerów ze strony,
test i naprawa połączeń, tunel WireGuard, wykonawca zdalny (polecenia programu na tym serwerze albo przez SSH na innym)."""

from http import HTTPStatus

# Kody odmów tej domeny (`BladAkcji.kod`) → status HTTP; dziś przepisane z `serwer.STATUSY_BLEDOW`, w fali 2 składa je `http/bledy.py`.
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "dodawanie-trwa": HTTPStatus.CONFLICT,
    "dodawanie-wylaczone": HTTPStatus.CONFLICT,
    "nazwa-zajeta": HTTPStatus.CONFLICT,
    "odinstalowanie-nieudane": HTTPStatus.BAD_GATEWAY,
    "konto-niepoprawne": HTTPStatus.BAD_REQUEST,
    "adres-niepoprawny": HTTPStatus.BAD_REQUEST,
}
__all__ = ["dodawanie_serwerow", "dostep_tunel", "polaczenia", "sasiedzi", "zdalne"]
