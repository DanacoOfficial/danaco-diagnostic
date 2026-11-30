# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Logowanie OAuth nowego tokenu konta modelu (jak setup-token klienta Code CLI) bez wychodzenia z panelu poza stronę logowania Anthropic.

Panel zaczyna przebieg: generuje PKCE (code_verifier, code_challenge S256), state i adres autoryzacji; weryfikator zostaje wyłącznie w pamięci
panelu (przebieg ma krótki czas życia i jedno użycie), do strony trafia sam adres. Właściciel loguje się na wskazanym koncie, kopiuje kod ze strony
zwrotnej (postać `kod#state`) i wkleja go w oknie panelu; kod jest sekretem żądania akcji `model-account-oauth-finish`, a wymianę kodu na token,
kontrolę API, zapis i rozesłanie do wszystkich kopii robi pomocnik roota (`oauth-finish N`) — token nie wraca do panelu.

Stałe adresów i identyfikatora klienta są zgodne z klientem Code CLI 2.1.296 (`CLAUDE_AI_AUTHORIZE_URL`, `MANUAL_REDIRECT_URL`, `CLIENT_ID`, zakres `user:inference`).
"""

from __future__ import annotations

import base64
import hashlib
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlencode, urlsplit

from .authentication import BladAkcji

ADRES_AUTORYZACJI = "https://claude.com/cai/oauth/authorize"
ADRES_ZWROTNY = "https://platform.claude.com/oauth/code/callback"
IDENTYFIKATOR_KLIENTA = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
ZAKRES = "user:inference"
CZAS_PRZEBIEGU_S = 900
MAKS_PRZEBIEGOW = 8
WZOR_PRZEBIEGU = re.compile(r"^[A-Za-z0-9_-]{8,64}\Z")
WZOR_KODU = re.compile(r"^[A-Za-z0-9_~.-]{10,512}(?:#[A-Za-z0-9_-]{16,128})?\Z")


@dataclass
class Przebieg:
    identyfikator: str
    konto: str
    weryfikator: str = field(repr=False)
    stan: str = field(repr=False)
    utworzono: float


_PRZEBIEGI: dict[str, Przebieg] = {}
_BLOKADA = threading.Lock()
#: Zegar podmieniany w testach.
TERAZ = time.time


def _skrot_s256(weryfikator: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(weryfikator.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def adres_autoryzacji(wyzwanie: str, stan: str) -> str:
    zapytanie = urlencode({"code": "true", "client_id": IDENTYFIKATOR_KLIENTA, "response_type": "code", "redirect_uri": ADRES_ZWROTNY, "scope": ZAKRES,
                           "code_challenge": wyzwanie, "code_challenge_method": "S256", "state": stan})
    return f"{ADRES_AUTORYZACJI}?{zapytanie}"


def _wygas_stare(teraz: float) -> None:
    for klucz in [k for k, p in _PRZEBIEGI.items() if teraz - p.utworzono > CZAS_PRZEBIEGU_S]:
        del _PRZEBIEGI[klucz]


def rozpocznij_przebieg(konto: str) -> dict[str, object]:
    """Nowy przebieg logowania dla konta: (identyfikator, adres do otwarcia, czas życia). Poprzedni niedokończony przebieg tego konta jest zastępowany."""
    weryfikator = secrets.token_urlsafe(48)
    stan = secrets.token_urlsafe(32)
    przebieg = Przebieg(secrets.token_urlsafe(12), konto, weryfikator, stan, TERAZ())
    with _BLOKADA:
        _wygas_stare(przebieg.utworzono)
        for klucz in [k for k, p in _PRZEBIEGI.items() if p.konto == konto]:
            del _PRZEBIEGI[klucz]
        if len(_PRZEBIEGI) >= MAKS_PRZEBIEGOW:
            raise BladAkcji("zbyt-wiele", "Trwa za dużo niedokończonych logowań. Dokończ je albo poczekaj kilkanaście minut.")
        _PRZEBIEGI[przebieg.identyfikator] = przebieg
    return {"przebieg": przebieg.identyfikator, "adres": adres_autoryzacji(_skrot_s256(weryfikator), stan), "wygasa_s": CZAS_PRZEBIEGU_S}


def sprawdz_przebieg(identyfikator: str, konto: str) -> None:
    """Czy przebieg istnieje, nie wygasł i dotyczy tego konta (bez zużywania)."""
    with _BLOKADA:
        _wygas_stare(TERAZ())
        przebieg = _PRZEBIEGI.get(identyfikator)
    if przebieg is None:
        raise BladAkcji("przebieg-wygasl", "To logowanie wygasło albo nie istnieje. Rozpocznij logowanie od nowa.")
    if przebieg.konto != konto:
        raise BladAkcji("zle-zadanie", "Logowanie dotyczy innego konta modelu.")


def zuzyj_przebieg(identyfikator: str, konto: str) -> Przebieg:
    """Przebieg jest jednorazowy: kod autoryzacji też, więc po próbie wymiany logowanie trzeba zacząć od nowa."""
    sprawdz_przebieg(identyfikator, konto)
    with _BLOKADA:
        przebieg = _PRZEBIEGI.pop(identyfikator, None)
    if przebieg is None:
        raise BladAkcji("przebieg-wygasl", "To logowanie zostało już użyte. Rozpocznij logowanie od nowa.")
    return przebieg


def waliduj_identyfikator(wartosc: object) -> str:
    if not isinstance(wartosc, str) or not WZOR_PRZEBIEGU.match(wartosc):
        raise BladAkcji("zle-zadanie", "Żądanie musi wskazać przebieg logowania.")
    return wartosc


def waliduj_kod(sekret: object) -> str:
    """Kod wklejony ze strony zwrotnej (`kod#state`; dopuszczalny też cały adres zwrotny z parametrami). Komunikat nigdy nie powtarza wartości."""
    if not isinstance(sekret, str):
        raise BladAkcji("zle-zadanie", "Brakuje kodu ze strony logowania.")
    tekst = sekret.strip()
    if tekst.lower().startswith("http"):
        parametry = parse_qs(urlsplit(tekst).query)
        kod, stan = (parametry.get("code") or [""])[0], (parametry.get("state") or [""])[0]
        tekst = kod + ("#" + stan if stan else "")
    if not WZOR_KODU.match(tekst):
        raise BladAkcji("zle-zadanie", "To nie wygląda na kod ze strony logowania (oczekiwano ciągu „kod#state” skopiowanego po zalogowaniu).")
    return tekst


def dane_do_pomocnika(identyfikator: str, konto: str, kod: str) -> dict[str, str]:
    """Zużywa przebieg i zwraca treść dla `oauth-finish` (kod, state oczekiwany, weryfikator)."""
    przebieg = zuzyj_przebieg(identyfikator, konto)
    return {"code": kod, "state": przebieg.stan, "verifier": przebieg.weryfikator}
