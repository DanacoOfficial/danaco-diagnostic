"""Domena asystenta: rozmowa z Code CLI na koncie asystenta (usługa `Asystent`: cykl rozmowy, konta modelu, jednostka systemd, strumień zdarzeń
dla strony), miejsce Code CLI, ustawienia właściciela i instrukcja, zapamiętane rozmowy, załączniki, klasyfikacja poleceń, proces na koncie
miejsca oraz mowa (Google Cloud, lokalnie w jednostkach systemd albo na sąsiedzie przez SSH).

Moduły domeny nie są tu importowane (cykle importów); `KODY_BLEDOW` to kody odmów tej domeny ze statusami HTTP, scalane przez warstwę HTTP.
"""

from http import HTTPStatus

__all__ = ["KODY_BLEDOW", "miejsce", "mowa", "mowa_google", "mowa_rozpoznawanie", "mowa_zdalna", "polecenia", "proces", "rozmowy", "usluga", "ustawienia", "zalaczniki"]

# Kody zgłaszane przez `usluga`, `mowa`, `ustawienia` i `zalaczniki`. Kody zdarzeń strumienia odpowiedzi (`asystent-nie-wystartowal`, `blad-asystenta`,
# `konfiguracja-asystenta`, `limit-czasu`, `brak-kont`, `nowa-sesja`) idą w treści zdarzeń, nie jako status HTTP.
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "asystent-niedostepny": HTTPStatus.SERVICE_UNAVAILABLE,
    "asystent-zajety": HTTPStatus.CONFLICT,
    "rozmowa-trwa": HTTPStatus.CONFLICT,
    "rozmowa-nieznana": HTTPStatus.NOT_FOUND,
    "instrukcja-niepoprawna": HTTPStatus.UNPROCESSABLE_ENTITY,
    "instrukcja-zmieniona": HTTPStatus.CONFLICT,
    "wersja-nieznana": HTTPStatus.NOT_FOUND,
    "brak-kont": HTTPStatus.SERVICE_UNAVAILABLE,
    "mowa-wylaczona": HTTPStatus.SERVICE_UNAVAILABLE,
    "mowa-zajeta": HTTPStatus.CONFLICT,
    "mowa-blad": HTTPStatus.BAD_GATEWAY,
    "zalacznik-niedozwolony": HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
    "zalacznik-za-duzy": HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
    "zalacznik-limit": HTTPStatus.TOO_MANY_REQUESTS,
}
