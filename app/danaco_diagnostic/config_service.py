# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Zakładka Danaco Config po stronie usługi: wątki przechwytywania i przeszukiwania kodu oraz punkty wejścia dla tras API.

Jedna instancja żyje w `Usluga`. Raport składa dane obu serwerów: ten serwer czyta lokalnie, drugi przez ten sam odczyt `config-raport`
co inne odczyty zarządzania (SSH, polecenie `zarzadzanie-odczyt`). Odczyty konfiguracji miejsc (katalog, miejsce, historia, podgląd zmiany)
dotyczą repozytorium `danaco-config` tego serwera, czyli serwera naprawczego, na którym zmiany się zapisuje.
"""

import contextlib
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import config_history as config_historia, config_installed_hooks as config_hooki_zainstalowane, config_hooks, config_layer_blocks, config_system_prompts as config_instrukcje, config_directory as config_katalog, config_limits, config_mcp, config_new_profile as config_nowe_miejsce, config_subagents as config_podagenci, config_policy as config_polityka, config_report as config_raport, config_write as config_zapis, config_resources as config_zasoby, config_danaco_variables as config_zmienne_danaco
from .config_code import SkanerKodu
from .config_capture import Przechwytywanie
from .config_registry import wczytaj_wyjatki
from .config_launches import RejestrUruchomien
from .context import BladZrodla, Kontekst, iso
from .management_reads import OdczytySerwerow
from .settings import Ustawienia
from .authentication import BladAkcji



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
        return config_zapis.szczegoly_miejsca(self._ustawienia(), identyfikator)

    def historia(self, parametry: dict[str, Any]) -> dict[str, Any]:
        return config_historia.historia(self._ustawienia(), parametry)

    def zmiana(self, commit: Any) -> dict[str, Any]:
        return config_historia.zmiana(self._ustawienia(), commit)

    def podglad(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        u = self._ustawienia()
        if not u.serwer_wydaje_polecenia:
            raise BladAkcji("zrodlo-niedozwolone", f"Konfigurację zmienia się przez serwer {u.serwer_akcji}.")
        return config_zapis.przygotuj_propozycje(self._kontekst(), u, zadanie)

    # --- edytory spoza katalogu miejsca: instrukcje i bloki, narzędzia MCP, polityka serwera, nowe miejsce, historia i publikacja ---

    def instrukcja(self, identyfikator: Any) -> dict[str, Any]:
        return config_instrukcje.odczytaj_instrukcje(self._ustawienia(), identyfikator)

    def bloki(self) -> dict[str, Any]:
        return config_instrukcje.lista_blokow(self._ustawienia())

    def blok(self, nazwa: Any) -> dict[str, Any]:
        return config_instrukcje.odczytaj_blok(self._ustawienia(), nazwa)

    def layers(self) -> dict[str, Any]:
        return config_layer_blocks.list_layers(self._ustawienia())

    def layer_blocks(self, identifier: Any) -> dict[str, Any]:
        return config_layer_blocks.odczytaj_bloki_warstwy(self._ustawienia(), identifier)

    def mcp(self, identyfikator: Any) -> dict[str, Any]:
        return config_mcp.odczytaj_mcp(self._kontekst(), self._ustawienia(), identyfikator)

    def programy(self) -> dict[str, Any]:
        """Dziedziny i programy katalogu programów: lokalnie tam, gdzie leży katalog (danaco-nexus), inaczej przez odczyt zarządzania z tego serwera."""
        u = self._ustawienia()
        try:
            return config_mcp.odczytaj_programy(self._kontekst())
        except BladZrodla as blad:
            sasiad = next((s for s in u.sasiedzi if s.ssh and not s.wylaczony and s.serwer == "danaco-nexus"), None)
            if sasiad is None:
                raise BladAkcji("blad-wykonania", str(blad)) from blad
            return self._odczyty.odczytaj(sasiad.serwer, "config-programy", None)

    def polityka(self, serwer: Any) -> dict[str, Any]:
        return config_polityka.odczytaj_polityke(self._ustawienia(), serwer)

    def podagenci(self) -> dict[str, Any]:
        return config_podagenci.odczytaj_podagentow(self._ustawienia())

    def zmienne_danaco(self) -> dict[str, Any]:
        return config_zmienne_danaco.odczytaj(self._ustawienia())

    def odczyt_limitow(self) -> dict[str, Any]:
        """Limity ze schematu limitów pracy z danaco-config do formularza i wskaźników zużycia; brak schematu albo nieczytelny plik to opis błędu zamiast wyjątku (ekran Koszty działa dalej)."""
        try:
            return config_limits.odczytaj_limity(self._ustawienia())
        except BladAkcji as blad:
            return {"blad": blad.komunikat, "pola": [], "wartosci": {}}

    # --- edytor hooków: odczyty stanu i reguł, walidacja i próby przez CLI silnika ---

    def hooki(self) -> dict[str, Any]:
        return config_hooks.read_hooks(self._ustawienia())

    def hooki_zasieg(self) -> dict[str, Any]:
        return config_hooks.scope(self._ustawienia())

    def hooki_dziennik(self, regula: str | None, od: str | None) -> dict[str, Any]:
        return config_hooks.journal(self._ustawienia(), regula, od)

    def hooki_zainstalowane(self) -> dict[str, Any]:
        """Hooki polityki i miejsc obu serwerów oraz wywołania z 24 godzin: na tym serwerze z transkryptów, na pozostałych odczytem zarządzania."""
        u = self._ustawienia()
        wynik = config_hooki_zainstalowane.zainstalowane(u)
        statystyki: dict[str, Any] = {}
        try:
            statystyki[u.serwer] = config_hooki_zainstalowane.statystyki(self._kontekst())
        except Exception as blad:  # noqa: BLE001 - brak statystyk nie może zablokować wykazu hooków
            statystyki[u.serwer] = {"blad": str(blad)[:300]}
        for sasiad in u.sasiedzi:
            if sasiad.ssh and not sasiad.wylaczony and sasiad.serwer not in statystyki:
                try:
                    statystyki[sasiad.serwer] = self._odczyty.odczytaj(sasiad.serwer, "config-hooki-statystyki", None)
                except (BladAkcji, BladZrodla) as blad:
                    statystyki[sasiad.serwer] = {"blad": str(blad)[:300]}
        return {**wynik, "statystyki": statystyki, "serwer": u.serwer}

    def hooki_powiadomienia(self, od: str | None) -> dict[str, Any]:
        return config_hooks.notifications(self._ustawienia(), od)

    def hooki_proba_24h_wynik(self, identyfikator: Any) -> dict[str, Any]:
        return config_hooks.trial_24h_result(self._kontekst(), self._ustawienia(), identyfikator)

    def hooki_walidacja(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        return config_hooks.validate(self._kontekst(), self._ustawienia(), zadanie)

    def hooki_proba(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        return config_hooks.trial(self._kontekst(), self._ustawienia(), zadanie)

    def hooki_proba_24h(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        return config_hooks.trial_24h(self._kontekst(), self._ustawienia(), zadanie)

    def szablony(self) -> dict[str, Any]:
        return config_nowe_miejsce.lista_szablonow(self._ustawienia())

    def historia_zasobow(self, parametry: dict[str, Any]) -> dict[str, Any]:
        return config_zasoby.historia(self._ustawienia(), parametry)

    def zmiana_zasobu(self, commit: Any) -> dict[str, Any]:
        return config_zasoby.zmiana(self._ustawienia(), commit)

    def publikacja(self) -> dict[str, Any]:
        """Stan publikacji zmian na obu serwerach; serwer, który nie odpowiedział, jest w polu `niedostepne` z powodem."""
        wynik: dict[str, Any] = {}
        niedostepne: dict[str, str] = {}
        for serwer in self._serwery():
            try:
                wynik[serwer] = (config_zasoby.stan_publikacji(self._ustawienia()) if serwer == self._ustawienia().serwer
                                 else self._odczyty.odczytaj(serwer, "config-publikacja", None))
            except BladAkcji as blad:
                niedostepne[serwer] = blad.komunikat
        return {"serwery": wynik, "niedostepne": niedostepne}

    def podglad_zasobu(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        u = self._ustawienia()
        if not u.serwer_wydaje_polecenia:
            raise BladAkcji("zrodlo-niedozwolone", f"Konfigurację zmienia się przez serwer {u.serwer_akcji}.")
        programy = None
        if zadanie.get("rodzaj") == "mcp" and isinstance(zadanie.get("programy"), dict):
            with contextlib.suppress(BladAkcji):
                programy = self.programy()
        return config_zasoby.przygotuj_propozycje(self._kontekst(), u, zadanie, programy)

    def wersje(self) -> dict[str, Any]:
        """Dane aktualizacji Code CLI wszystkich serwerów (z raportów serwerów)."""
        raport = self.raport()
        return {"wersje": raport["wersje"], "niedostepne": raport["niedostepne"]}
