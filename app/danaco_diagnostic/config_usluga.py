"""Zakładka Danaco Config po stronie usługi: wątki przechwytywania i przeszukiwania kodu oraz punkty wejścia dla tras API.

Jedna instancja żyje w `Usluga`. Raport składa dane obu serwerów: ten serwer czyta lokalnie, drugi przez ten sam odczyt `config-raport`
co inne odczyty zarządzania (SSH, polecenie `zarzadzanie-odczyt`). Odczyty konfiguracji miejsc (katalog, miejsce, historia, podgląd zmiany)
dotyczą repozytorium `danaco-config` tego serwera, czyli serwera naprawczego, na którym zmiany się zapisuje.
"""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import config_historia, config_katalog, config_raport, config_zapis
from .config_kod import SkanerKodu
from .config_przechwytywanie import Przechwytywanie
from .config_rejestr import wczytaj_wyjatki
from .config_uruchomienia import RejestrUruchomien
from .kontekst import Kontekst, iso
from .odczyty_zarzadzania import OdczytySerwerow
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji



class DanacoConfigUslugi:
    def __init__(self, ustawienia: Callable[[], Ustawienia], odczyty: OdczytySerwerow, konta_claude: Callable[[], list[dict[str, Any]]]) -> None:
        self._ustawienia = ustawienia
        self._odczyty = odczyty
        self._konta_claude = konta_claude
        self.rejestr_uruchomien = RejestrUruchomien(lambda: ustawienia().katalog_danych_config, lambda: ustawienia().danaco_config.retencja_dni)
        self.przechwytywanie = Przechwytywanie(ustawienia, self.rejestr_uruchomien)
        self.skaner = SkanerKodu(ustawienia, lambda: wczytaj_wyjatki(ustawienia()))

    def uruchom(self) -> None:
        self.przechwytywanie.uruchom()
        self.skaner.uruchom()

    def zatrzymaj(self) -> None:
        self.przechwytywanie.zatrzymaj()
        self.skaner.zatrzymaj()

    def _kontekst(self) -> Kontekst:
        return Kontekst(self._ustawienia())

    def _serwery(self) -> list[str]:
        u = self._ustawienia()
        return [u.serwer, *(s.serwer for s in u.sasiedzi if s.ssh and not s.wylaczony)]

    def raport(self) -> dict[str, Any]:
        """Raport wszystkich miejsc z obu serwerów; serwer, który nie odpowiedział, jest w polu `niedostepne` z powodem, a reszta raportu zostaje."""
        u = self._ustawienia()

        def pobierz(serwer: str) -> tuple[str, dict[str, Any] | None, str | None]:
            try:
                return serwer, self._odczyty.odczytaj(serwer, "config-raport", None), None
            except BladAkcji as blad:
                return serwer, None, blad.komunikat

        serwery = self._serwery()
        with ThreadPoolExecutor(max_workers=max(1, len(serwery))) as pula:
            wyniki = list(pula.map(pobierz, serwery))
        raporty = {serwer: raport for serwer, raport, _ in wyniki}
        bledy = {serwer: blad for serwer, _, blad in wyniki if blad}
        wynik = config_raport.polacz(raporty, bledy)
        wynik.update(wygenerowano=iso(time.time()), serwer_zapisu=u.serwer_akcji, konta_claude=self._konta_claude())
        return wynik

    def katalog(self) -> dict[str, Any]:
        return config_katalog.zbuduj(self._ustawienia())

    def miejsce(self, identyfikator: Any) -> dict[str, Any]:
        return config_zapis.szczegoly_miejsca(self._kontekst(), self._ustawienia(), identyfikator)

    def historia(self, parametry: dict[str, Any]) -> dict[str, Any]:
        return config_historia.historia(self._kontekst(), self._ustawienia(), parametry)

    def zmiana(self, commit: Any) -> dict[str, Any]:
        return config_historia.zmiana(self._kontekst(), self._ustawienia(), commit)

    def podglad(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        u = self._ustawienia()
        if not u.serwer_wydaje_polecenia:
            raise BladAkcji("zrodlo-niedozwolone", f"Konfigurację zmienia się przez serwer {u.serwer_akcji}.")
        return config_zapis.przygotuj_propozycje(self._kontekst(), u, zadanie)

    def wersje(self) -> dict[str, Any]:
        """Dane aktualizacji Code CLI wszystkich serwerów (z raportów serwerów)."""
        raport = self.raport()
        return {"wersje": raport["wersje"], "niedostepne": raport["niedostepne"]}
