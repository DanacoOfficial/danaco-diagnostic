# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zarządzanie pocztą po stronie serwera naprawczego: zleca operacje (moduł zarzadzanie_poczta) serwerowi z programem Stalwart
i obsługuje przekazywanie w Cloudflare.

Stalwart nasłuchuje na pętli zwrotnej serwera pocztowego, więc API zarządzania nigdy nie wychodzi poza ten serwer: serwer
naprawczy uruchamia tam `danaco-diagnostic poczta …` tym samym mechanizmem co eksplorator plików (lokalnie przez `systemd-run`,
na drugim serwerze przez SSH i `sudo -n`). Żaden nowy port nie jest otwarty. Cloudflare odpytuje sam serwer naprawczy.
"""

from typing import Any

from .cloudflare_mail import CloudflarePoczta
from .cloudflare_mail import Transport as TransportCloudflare
from .cloudflare_mail import transport_http as transport_cloudflare_http
from .server_files import PlikiSerwerow
from .authentication import BladAkcji

OPERACJE_ODCZYTU = frozenset({"przeglad", "domena-dns", "foldery", "wiadomosci", "wiadomosc"})
LIMIT_ODCZYTU_S = 60
LIMIT_ZMIANY_S = 60


class PocztaSerwerow(PlikiSerwerow):
    grupa = "poczta"
    operacje_do_odczytu = OPERACJE_ODCZYTU

    def __init__(self, *argumenty: Any, transport_cloudflare: TransportCloudflare = transport_cloudflare_http, **nazwane: Any) -> None:
        super().__init__(*argumenty, **nazwane)
        self.transport_cloudflare = transport_cloudflare

    def serwer_poczty(self) -> str:
        poczta = self._ustawienia().zarzadzanie_poczta
        if poczta is None:
            raise BladAkcji("poczta-nieskonfigurowana", "Zarządzanie pocztą nie jest skonfigurowane w ustawieniach tego serwera.")
        return poczta.serwer

    def wykonaj(self, operacja: str, parametry: dict[str, Any]) -> dict[str, Any]:
        return self.json(self.serwer_poczty(), operacja, parametry, czas_s=LIMIT_ODCZYTU_S if operacja in OPERACJE_ODCZYTU else LIMIT_ZMIANY_S)

    def token_zalacznika(self, zrodlo: str, konto: str, blob: str, nazwa: str, typ: str) -> str:
        serwer = self.serwer_poczty()
        self.polecenie(serwer, "zalacznik")  # nieznany serwer pocztowy: odmowa od razu
        return self.token_pobrania(serwer, f"{konto}/{blob}", zrodlo, operacja="zalacznik", parametry={"konto": konto, "blob": blob, "nazwa": nazwa, "typ": typ})

    def cloudflare(self) -> CloudflarePoczta:
        poczta = self._ustawienia().zarzadzanie_poczta
        if poczta is None:
            raise BladAkcji("poczta-nieskonfigurowana", "Zarządzanie pocztą nie jest skonfigurowane w ustawieniach tego serwera.")
        return CloudflarePoczta(poczta.plik_tokenu_cloudflare, self.transport_cloudflare)

    def przeglad_cloudflare(self) -> dict[str, Any]:
        """Strefy i reguły; brak tokenu to stan do pokazania na stronie, a nie błąd całej funkcji."""
        try:
            return {"dostepny": True, **self.cloudflare().przeglad()}
        except BladAkcji as blad:
            if blad.kod in ("cloudflare-brak-tokenu", "cloudflare-odmowa"):
                return {"dostepny": False, "kod": blad.kod, "powod": blad.komunikat, "strefy": [], "adresy": []}
            raise
