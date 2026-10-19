"""Kody błędów API i ich statusy HTTP: tablica `KODY_BLEDOW` składa się z tabel domen (`KODY_BLEDOW` w ich `__init__.py`), kodów warstwy HTTP
(`KODY_HTTP`) i kilku kodów, których żadna domena jeszcze nie zadeklarowała (`KODY_BEZ_DOMENY`). Zamrożony odpis tablicy to
`testy/kontraktowe/kontrakt/kody-bledow.json`; kod spoza tablicy dostaje status 500.

Ten moduł (obok `http/trasy/*`) jest jedynym miejscem warstwy HTTP, które zna domeny. `BladAkcji` jest tu reeksportowany, żeby reszta
warstwy (`zadanie.py`, `obsluga.py`) nie importowała domen: po przeniesieniu klasy do `rdzen/bledy.py` zmienia się tylko ten import."""

import json
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from ..domeny import (
    aktualizacje, alarmy, asystent, danaco_too, dostepy, konta_modelu, koszty, odwiedziny, pliki, poczta, repozytorium_konfiguracji, serwery, strony, terminal,
    wlasciciel, wydania, zarzadzanie, zlecenia,
)
from ..domeny.konfiguracja_code_cli import hooki, serwis, uruchomienia
from ..domeny.wlasciciel.uwierzytelnianie import BladAkcji

__all__ = ["KODY_BEZ_DOMENY", "KODY_BLEDOW", "KODY_DOMEN", "KODY_HTTP", "STATUSY_BLEDOW", "BladAkcji", "blad_json", "scal"]

# Kody, które zgłasza sama warstwa HTTP (nieznana trasa, zła metoda, brak sesji, odmowa źródła, niegotowy stan, nieoczekiwany błąd).
KODY_HTTP: dict[str, HTTPStatus] = {
    "zle-zadanie": HTTPStatus.BAD_REQUEST,
    "nie-ma": HTTPStatus.NOT_FOUND,
    "zla-metoda": HTTPStatus.METHOD_NOT_ALLOWED,
    "zrodlo-niedozwolone": HTTPStatus.FORBIDDEN,
    "sesja-wygasla": HTTPStatus.UNAUTHORIZED,
    "stan-niegotowy": HTTPStatus.SERVICE_UNAVAILABLE,
    "blad-wykonania": HTTPStatus.INTERNAL_SERVER_ERROR,
}

# Kody z zamrożonej tablicy, których żadna domena jeszcze nie deklaruje w `KODY_BLEDOW` (status jak w kontrakcie). Każdy powinna przejąć domena,
# która go zgłasza; wspólne kody kilku domen trafią do tabeli rdzenia albo do każdej z nich. Po przejęciu kod znika stąd (test kontraktowy
# pilnuje, żeby suma tabel dalej równała się kontraktowi).
KODY_BEZ_DOMENY: dict[str, HTTPStatus] = {
    # zgłaszają `uwierzytelnianie.py` i `logowanie.py` (domena `wlasciciel`) oraz akcje: powinna przejąć domena `wlasciciel`
    "akcje-niedostepne": HTTPStatus.SERVICE_UNAVAILABLE,
    # wspólny kod domen `pliki`, `odwiedziny`, `poczta`, `repozytorium_konfiguracji`, `serwery` i tras HTTP: tabela rdzenia albo każda z domen
    "dane-niepoprawne": HTTPStatus.BAD_REQUEST,
    # zgłaszają `dodawanie_serwerow.py` (domena `serwery`), domena `poczta` i `wspolne/sciezki.py`
    "nazwa-niepoprawna": HTTPStatus.BAD_REQUEST,
    # zgłasza lista procesów (`zbieracze/procesy.py`): powinna przejąć domena `zarzadzanie` razem z akcjami na procesach
    "numer-przejety": HTTPStatus.CONFLICT,
    # wspólne kody wszystkich domen, które wołają inny serwer Danaco (`serwery`, `pliki`, `zarzadzanie`, `dostepy`, `odwiedziny`, `terminal`):
    # powinna przejąć domena `serwery`, bo to ona ustala, czy serwer jest znany i osiągalny
    "serwer-niedostepny": HTTPStatus.BAD_GATEWAY,
    "serwer-nieznany": HTTPStatus.NOT_FOUND,
    # zgłasza terminal (`domeny/terminal/terminal.py`): powinna przejąć domena `terminal`
    "serwer-wylaczony": HTTPStatus.CONFLICT,
    # zgłasza `zadania_szczegoly.py`: powinna przejąć domena `zarzadzanie`
    "zadanie-nieznane": HTTPStatus.NOT_FOUND,
}

# Tabele kodów domen według nazw domen (podpakiety Danaco Config mają własne tabele w serwisie, hookach i uruchomieniach).
KODY_DOMEN: dict[str, Mapping[str, HTTPStatus]] = {
    "aktualizacje": aktualizacje.KODY_BLEDOW,
    "alarmy": alarmy.KODY_BLEDOW,
    "asystent": asystent.KODY_BLEDOW,
    "danaco_too": danaco_too.KODY_BLEDOW,
    "dostepy": dostepy.KODY_BLEDOW,
    "konfiguracja_code_cli.hooki": hooki.KODY_BLEDOW,
    "konfiguracja_code_cli.serwis": serwis.KODY_BLEDOW,
    "konfiguracja_code_cli.uruchomienia": uruchomienia.KODY_BLEDOW,
    "konta_modelu": konta_modelu.KODY_BLEDOW,
    "koszty": koszty.KODY_BLEDOW,
    "odwiedziny": odwiedziny.KODY_BLEDOW,
    "pliki": pliki.KODY_BLEDOW,
    "poczta": poczta.KODY_BLEDOW,
    "repozytorium_konfiguracji": repozytorium_konfiguracji.KODY_BLEDOW,
    "serwery": serwery.KODY_BLEDOW,
    "strony": strony.KODY_BLEDOW,
    "terminal": terminal.KODY_BLEDOW,
    "wlasciciel": wlasciciel.KODY_BLEDOW,
    "wydania": wydania.KODY_BLEDOW,
    "zarzadzanie": zarzadzanie.KODY_BLEDOW,
    "zlecenia": zlecenia.KODY_BLEDOW,
}


def scal(*tabele: Mapping[str, HTTPStatus]) -> dict[str, HTTPStatus]:
    """Suma tabel kodów posortowana po kodzie; ten sam kod w kilku tabelach jest dozwolony tylko z tym samym statusem (inaczej `ValueError`)."""
    wynik: dict[str, HTTPStatus] = {}
    for tabela in tabele:
        for kod, status in tabela.items():
            if wynik.setdefault(kod, status) != status:
                raise ValueError(f"Kod błędu „{kod}” ma dwa różne statusy: {wynik[kod].name} i {status.name}.")
    return dict(sorted(wynik.items()))


KODY_BLEDOW: dict[str, HTTPStatus] = scal(*KODY_DOMEN.values(), KODY_HTTP, KODY_BEZ_DOMENY)
# Dawna nazwa tablicy (z `serwer.py`); importują ją testy domen.
STATUSY_BLEDOW = KODY_BLEDOW


def blad_json(kod: str, komunikat: str, **dodatkowe: Any) -> tuple[HTTPStatus, bytes]:
    """Status HTTP i treść JSON odpowiedzi błędu `{"ok": false, "kod": …, "komunikat": …}` (kod spoza tablicy daje 500)."""
    tresc = {"ok": False, "kod": kod, "komunikat": komunikat, **dodatkowe}
    return KODY_BLEDOW.get(kod, HTTPStatus.INTERNAL_SERVER_ERROR), json.dumps(tresc, ensure_ascii=False).encode("utf-8")
